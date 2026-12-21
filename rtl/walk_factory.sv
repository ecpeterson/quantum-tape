// One-job master for the seven-column walking factory. The surrounding
// chip exposes clk, synchronous rst and one command pin din. need_s and
// accept are INTERNAL connections from the on-chip decoder. The latter
// two need only be stable at their respective FIX and EXIT dispatch edges.
//
// Rising edge 0 is the first with rst low. DIN=1 there runs the built-in
// loop, optionally with a compiled route. DIN=0 selects four-bit serial instructions, MSB first,
// at offsets 1..4 of each FETCH lap. A valid job runs INIT through CHECK.
// Internal wait and branch laps consume no instructions.
//
// A dispatch at edge t issues an action for the *next* lap. code holds
// that action until the next dispatch. The local broadcast wire bus_bit
// carries bits 5..0 during periods [t,t+1) through [t+5,t+6). The unused
// sixth bit is transmitted as zero. done rises at the first edge after
// the final action lap. Reset before another job.
module walk_factory #(
    parameter integer D = 3,      // odd, at least 3
    parameter integer SLACK = 1,   // nonnegative, whole laps
    parameter integer ROUTING = 0, // 0 original, 1 seven windows, 2 five windows
    parameter bit OVERLAP = 1      // share a FIX lap with the following route
) (
    input  logic       clk,
    input  logic       rst,
    input  logic       din,
    input  logic       need_s,
    input  logic       accept,
    output logic       dispatch,
    output logic [5:0] code,
    output wire        bus_valid,
    output wire        bus_bit,
    output logic       done,
    output logic       protocol_error
);
    localparam integer W = 7*(2*D + 2);
    localparam integer ISSUE = W/2 - 6;
    localparam integer NDELAY = SLACK > 0 ? $clog2(SLACK+1) : 1;

    // Codes 0..15 are the serial ISA. 1..4 = CX, 5..8 = XC, 9..12 = SWAP.
    localparam logic [5:0] WAIT_OP = 0, CX0 = 1, XC1 = 6, SWAP1 = 10,
                           SWAP2 = 11, SWAP3 = 12, RT = 13, INIT = 14,
                           CHECK = 15, S = 16, DUMP = 17, ACCEPT = 18,
                           REJECT = 19, WAIT_OUT = 20, WAIT_SOURCE = 21,
                           T_SOURCE = 22;
    typedef enum logic [2:0] {
        FETCH, WAIT_T, WAIT_CHECK, FIX, EXIT_JOB, ARMED, FINAL_LAP, HALT
    } state_t;
    state_t state;
    logic [$clog2(W)-1:0] position;
    logic [NDELAY-1:0] remaining;
    logic boot, resident, first_word;
    logic [3:0] serial_word;
    logic [2:0] step;
    logic [3:0] lfsr;
    wire [3:0] advance = {lfsr[0] ^ lfsr[1], lfsr[3:1]};
    logic [5:0] op, action;
    logic [2:0] tx_left;
    logic [5:0] tx;
    assign bus_valid = tx_left != 0;
    assign bus_bit = tx[5];

    // Route word 011 D J V. D loads/retires the dock, J joins D4 to it,
    // V selects seven windows. A final FIX has no successor route.
    localparam bit SEVEN = ROUTING == 1;
    wire share_fix = resident && ROUTING != 0 && OVERLAP && step == 1;

    // The resident program has a three-bit phase and a four-bit orbit.
    // Both are held while waiting or consuming a decision.
    always @* begin
        case (step)
            0: op = INIT;
            1: op = ROUTING == 0 ? CX0 : {3'b011, 2'b00, SEVEN};
            2: op = XC1;
            3: op = SWAP1;
            4: op = SWAP2;
            5: op = SWAP3;
            6: op = RT;
            default: op = CHECK;
        endcase
        if (!resident) op = {2'b00, serial_word};
        case (state)
            FETCH:      action = (op == RT && SLACK == 0) ? T_SOURCE : op;
            WAIT_T:     action = (remaining == 1) ? WAIT_SOURCE : WAIT_OP;
            WAIT_CHECK: action = WAIT_OUT;
            FIX:        action = share_fix ? {3'b011, 1'b1, need_s, SEVEN}
                                           : (need_s ? S : DUMP);
            EXIT_JOB:   action = accept ? ACCEPT : REJECT;
            default:    action = WAIT_OP;
        endcase
    end

    always_ff @(posedge clk) begin
        if (rst) begin
            state <= FETCH;
            position <= 0;
            remaining <= 0;
            boot <= 1;
            resident <= 0;
            first_word <= 1;
            serial_word <= 0;
            lfsr <= 1;
            step <= 0;
            tx_left <= 0;
            tx <= 0;
            dispatch <= 0;
            code <= 0;
            done <= 0;
            protocol_error <= 0;
        end else begin
            dispatch <= 0;
            if (tx_left != 0) begin
                tx <= {tx[4:0], 1'b0};
                tx_left <= tx_left - 1'b1;
            end

            if (position == W-1) position <= 0;
            else position <= position + 1'b1;
            if (boot) begin
                boot <= 0;
                resident <= din;
            end else if (state == FETCH && !resident && position >= 1 && position <= 4)
                serial_word <= {serial_word[2:0], din};

            if (position == 0 && state == ARMED)
                state <= FINAL_LAP;
            if (position == 0 && state == FINAL_LAP) begin
                done <= 1;
                state <= HALT;
            end

            if (position == ISSUE && state != ARMED && state != FINAL_LAP && state != HALT) begin
                if (state == FETCH && ((op == INIT) != first_word)) begin
                    // Reject a missing or repeated INIT before broadcasting it.
                    protocol_error <= 1;
                    state <= HALT;
                end else begin
                    code <= action;
                    dispatch <= 1;
                    tx <= action;
                    tx_left <= 6;
                    case (state)
                        FETCH: begin
                            first_word <= 0;
                            if (resident) begin
                                if (step == 6) begin
                                    lfsr <= advance;
                                    step <= (advance == 1) ? 7 : 1;
                                end else if (ROUTING != 0 && step == 1)
                                    step <= 6;
                                else if (step != 7)
                                    step <= step + 1'b1;
                            end
                            if (op == RT || op == CHECK) begin
                                remaining <= SLACK;
                                if (SLACK == 0) begin
                                    if (op == RT) state <= FIX;
                                    else state <= EXIT_JOB;
                                end else begin
                                    if (op == RT) state <= WAIT_T;
                                    else state <= WAIT_CHECK;
                                end
                            end
                        end
                        WAIT_T, WAIT_CHECK: begin
                            remaining <= remaining - 1'b1;
                            if (remaining == 1) begin
                                if (state == WAIT_T) state <= FIX;
                                else state <= EXIT_JOB;
                            end
                        end
                        FIX: begin
                            if (share_fix) step <= 6;
                            state <= FETCH;
                        end
                        EXIT_JOB: state <= ARMED;
                        default: state <= HALT;
                    endcase
                end
            end
        end
    end
endmodule
