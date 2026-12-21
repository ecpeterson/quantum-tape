// Stallable resident master, finite order FIFO and frame tracker.
// One synchronous reset and DIN=1 on rising edge zero start a single job.
// Connect a rolling W+d acquisition buffer and CAPACITY closed-window slots
// to push/write_slot. They must sustain one physical round per clock, even
// during backpressure. This module stores the two command tags per slot.
// It neither stores detector records nor decodes them.
//
// On start sample first/second and carry at read_slot (bypass the acquisition
// record if simultaneously pushed into an empty queue). The tags remain
// stable during service. Return finish one or more clocks later with the
// corrected 14-bit walk_frame packet and new_carry in incoming detector
// order. Zero-fill unused carry bits. The next start waits for that register.
// Full queue plus simultaneous finish reuses the vacated slot.
//
// At W/2-6 issue the NEXT opcode. Broadcast WAIT after T. When a T result
// is ready an S or DUMP broadcast also enables the CURRENT station's last
// pitch, changing WAIT to WAIT+Y. No other gate or meter tap changes before
// that pitch. CHECK waits keep just D0 live. A high-water stall holds the
// program counter but still issues, measures and queues a physical WAIT.
//
// Transfer an accepted patch with pending frame to a continuing receiver
// at the end of ACCEPT. Its first d rounds provide the final lookahead.
// DOUT emits 1, accepted, X0 and Z0 on the four edges after final commit.
// Any sticky fault invalidates the job. Reset before restarting.
module walk_pressure #(
    parameter integer D = 5,
    parameter integer CAPACITY = 8, HIGH_WATER = 3, MAX_LAPS = 512,
    parameter integer PTR = CAPACITY < 2 ? 1 : $clog2(CAPACITY),
    parameter integer PORTS = 6*(D*D-1)
) (
    input wire clk, rst, din,
    input wire finish,
    input wire [13:0] signs,
    input wire [PORTS-1:0] new_carry,
    output logic [PORTS-1:0] carry,
    output logic [PTR-1:0] write_slot, read_slot,
    output logic [$clog2(CAPACITY+1)-1:0] occupancy,
    output wire push, start,
    output wire [5:0] first, second,
    output logic [7:0] position,
    output logic [5:0] active, code,
    output logic dispatch, fault, done, dout,
    output wire bus_valid, bus_bit,
    output logic [4:0] frame_x, frame_z,
    output logic [3:0] checks
);
    localparam integer W=7*(2*D+2), ISSUE=W/2-6;
    localparam [5:0] HOLD=0, CX0=1, XC1=6, SWAP1=10, SWAP2=11, SWAP3=12,
                     RT=13, INIT=14, CHECK=15, S=16, DUMP=17, ACCEPT=18,
                     REJECT=19, WAIT_OUT=20, SOURCE=21, PARK=23, EMPTY=63;
    typedef enum logic [1:0] {FETCH, AFTER_T, AFTER_CHECK, DRAIN} phase_t;
    phase_t phase;
    logic [5:0] previous, action, op;
    logic [2:0] step, tx_left;
    logic [3:0] orbit, reply;
    logic [5:0] tx;
    logic [$clog2(MAX_LAPS+1)-1:0] issued;
    logic boot, busy, t_ready, need_s, checked, y_sign;
    logic [11:0] queue [0:CAPACITY-1];
    wire [3:0] advance = {orbit[0]^orbit[1],orbit[3:1]};
    wire request = (position == ISSUE && phase != DRAIN);
    wire arrival = (position == D && previous != EMPTY && previous != PARK);
    wire overfull = arrival && occupancy == CAPACITY && !finish;
    wire bad = (boot && !din) || (finish && !busy) || overfull ||
               (request && issued == MAX_LAPS);
    assign push = !rst && !bad && !fault && arrival;
    assign start = !rst && !bad && !fault && !busy && (occupancy != 0 || arrival);
    assign {first,second} = occupancy == 0 ? {previous,active} : queue[read_slot];
    assign bus_valid = tx_left != 0;
    assign bus_bit = tx[5];

    always @* begin
        case (step)
            0: op = INIT;
            1: op = CX0;
            2: op = XC1;
            3: op = SWAP1;
            4: op = SWAP2;
            5: op = SWAP3;
            6: op = RT;
            default: op = CHECK;
        endcase
        case (phase)
            FETCH: action = occupancy >= HIGH_WATER ? HOLD : op;
            AFTER_T: action = t_ready ? (need_s ? S : DUMP) : HOLD;
            AFTER_CHECK: action = checked ? (checks == 0 ? ACCEPT : REJECT) : WAIT_OUT;
            default: action = EMPTY;
        endcase
    end

    // Folded meter packets already include the pair and surgery byproducts
    // in bits 0..9. The extra terms also allow walk_frame's unfolded format.
    wire [1:0] left = first[1:0] - 2'd1;
    wire [2:0] right = {1'b0,left} + 3'd1;
    wire branch = signs[10] ^ frame_x[4];
    logic [4:0] nx, nz;
    always @* begin
        nx = frame_x ^ signs[4:0];
        nz = frame_z ^ signs[9:5];
        if (first >= 1 && first <= 12) begin
            if (first <= 4) begin
                nx[right] = nx[right] ^ frame_x[left];
                nz[left] = nz[left] ^ frame_z[right];
            end else if (first <= 8) begin
                nx[left] = nx[left] ^ frame_x[right];
                nz[right] = nz[right] ^ frame_z[left];
            end else begin
                nx[left+:2] = nx[left+:2] ^ {2{frame_x[left]^frame_x[right]}};
                nz[left+:2] = nz[left+:2] ^ {2{frame_z[left]^frame_z[right]}};
            end
            nx[left+:2] = nx[left+:2] ^ signs[11:10];
            nz[left+:2] = nz[left+:2] ^ signs[13:12];
        end else if (first == RT || first == S) begin
            nx[4] = nx[4] ^ signs[12];
            nz[4] = nz[4] ^ signs[11] ^ (first == S ? branch ^ y_sign : 1'b0);
        end else if (first == INIT) begin
            nx = 0;
        end else if (first == CHECK) begin
            nx = {4'b0,~nx[0]};
            nz = {4'b0,nz[0]};
        end else if (first == REJECT) begin
            nx = 0;
            nz = 0;
        end
    end

    always_ff @(posedge clk) begin
        if (rst) begin
            position <= 0;
            previous <= EMPTY;
            active <= EMPTY;
            code <= EMPTY;
            phase <= FETCH;
            orbit <= 1;
            step <= 0;
            issued <= 0;
            boot <= 1;
            tx <= 0;
            tx_left <= 0;
            dispatch <= 0;
            read_slot <= 0;
            write_slot <= 0;
            occupancy <= 0;
            busy <= 0;
            carry <= 0;
            frame_x <= 0;
            frame_z <= 0;
            need_s <= 0;
            t_ready <= 0;
            checked <= 0;
            checks <= 0;
            y_sign <= 0;
            done <= 0;
            fault <= 0;
            reply <= 0;
            dout <= 0;
        end else if (fault || bad) begin
            fault <= 1;
            dispatch <= 0;
            tx_left <= 0;
            dout <= 0;
        end else begin
            boot <= 0;
            dispatch <= 0;
            dout <= reply[3];
            reply <= {reply[2:0],1'b0};
            if (tx_left != 0) begin
                tx <= {tx[4:0],1'b0};
                tx_left <= tx_left - 1'b1;
            end
            if (position == W-1) begin
                position <= 0;
                previous <= active;
                if (active == ACCEPT) active <= PARK;
                else if (active == REJECT || (active == EMPTY && phase == DRAIN)) active <= EMPTY;
                else active <= code;
            end else begin
                position <= position + 1'b1;
                if (active == PARK && position == D) active <= EMPTY;
            end
            if (request) begin
                code <= action;
                tx <= action;
                tx_left <= 6;
                dispatch <= 1;
                issued <= issued + 1'b1;
                case (phase)
                    FETCH: if (action != HOLD) begin
                        if (step == 6) begin
                            orbit <= advance;
                            step <= (advance == 1) ? 7 : 1;
                        end else if (step != 7) step <= step + 1'b1;
                        if (action == RT) phase <= AFTER_T;
                        if (action == CHECK) phase <= AFTER_CHECK;
                    end
                    AFTER_T: if (t_ready) begin
                        active <= SOURCE;
                        t_ready <= 0;
                        phase <= FETCH;
                    end
                    AFTER_CHECK: if (checked) phase <= DRAIN;
                    default: ;
                endcase
            end

            if (push) begin
                queue[write_slot] <= {previous,active};
                write_slot <= (write_slot == CAPACITY-1) ? 0 : write_slot + 1'b1;
            end
            if (push && !finish) occupancy <= occupancy + 1'b1;
            if (finish && !push) occupancy <= occupancy - 1'b1;
            if (start) busy <= 1;
            if (finish) begin
                busy <= 0;
                read_slot <= (read_slot == CAPACITY-1) ? 0 : read_slot + 1'b1;
                carry <= new_carry;
                frame_x <= nx;
                frame_z <= nz;
                case (first)
                    RT: begin t_ready <= 1; need_s <= branch; end
                    SOURCE: y_sign <= signs[13];
                    S, DUMP: y_sign <= 0;
                    CHECK: begin
                        checks <= signs[13:10] ^ frame_z[4:1] ^ signs[9:6];
                        checked <= 1;
                    end
                    ACCEPT, REJECT: begin
                        done <= 1;
                        reply <= {1'b1,first == ACCEPT,nx[0],nz[0]};
                    end
                    default: ;
                endcase
            end
        end
    end
endmodule

// A physical-slice circular buffer for walk_pressure and walk_meter.
// Connect the controller's active, position, carry, second and finish and
// the meter's registered detectors, count and packet. Read window_data,
// window_sizes and raw on controller start. They remain stable through the
// matching finish edge. Empty slots are unspecified. The controller's
// overflow and timeout flags invalidate all outputs until reset.
//
// At offset d each new eligible window consists of one complete lap plus
// the first d rounds of the next. Store these overlapping records only once.
// At maximum occupancy CAPACITY closed laps can still be in use while a
// further lap has ended and a new one is supplying d rounds of lookahead.
// CAPACITY+2 banks avoid aliasing even on a simultaneous enqueue/retire.
// A local bypass supplies the just-measured last lookahead row on a start
// with no outstanding queue. The first d rounds of WAIT and WAIT+Y match.
//
// Detector index 0 is at the LSB. Row j begins at j*K. Consume only its
// first window_sizes[j*C+:C] bits. The raw inter-lap stabilizer signs
// cancel on writing the next lap's first row. Apply the predicted correction
// to row 0 at service time, once the previous window has actually retired.
// No correction enters the lookahead, which duplicates the next window's
// leading d measurements before that correction is known.
//
// This is a functional, spatially unrolled memory design: one bank selector
// per row, local detector outputs in parallel, shared phase strobes and bank
// pointers. A demultiplexed or time-shared physical implementation must budget
// the corresponding propagation, tap widths and service delays explicitly.
module walk_pressure_buffer #(
    parameter integer D=5, CAPACITY=8,
    parameter integer K=12*(D*D-1), PORTS=6*(D*D-1),
    parameter integer W=7*(2*D+2), C=$clog2(K+1)
) (
    input wire clk, rst, finish,
    input wire [5:0] active, second,
    input wire [7:0] position,
    input wire [PORTS-1:0] carry,
    input wire [K-1:0] detectors,
    input wire [15:0] count,
    input wire [13:0] packet,
    output wire [(W+D)*K-1:0] window_data,
    output wire [(W+D)*C-1:0] window_sizes,
    output wire [13:0] raw
);
    localparam integer BANKS=CAPACITY+2, B=$clog2(BANKS);
    localparam [5:0] CHECK=15, ACCEPT=18, REJECT=19, WAIT_OUT=20, SOURCE=21,
                     PARK=23, EMPTY=63;
    logic [B-1:0] head, tail;
    wire [B-1:0] after_head = (head == BANKS-1) ? 0 : head + 1'b1;
    logic [13:0] packets [0:BANKS-1];
    logic [PORTS-1:0] outgoing;
    logic [5:0] measured;
    logic [7:0] step;
    wire sampled = measured != EMPTY && (measured != PARK || step < D);
    wire last = step == W-1;
    wire [15:0] ports = (D*D-1) *
        ((measured == REJECT) ? 0 :
         (measured == ACCEPT || measured == WAIT_OUT || measured == CHECK) ? 1 :
         (measured == SOURCE) ? 6 : 5);
    wire [C-1:0] width = last ? count - ports : count;
    wire [K-1:0] row_bits = (step == 0) ? (detectors ^ outgoing) :
         last ? (detectors & ({K{1'b1}} >> (K-width))) : detectors;
    assign raw = packets[head];

    always_ff @(posedge clk) begin
        if (rst) begin
            measured <= EMPTY;
            step <= 0;
            head <= 0;
            tail <= 0;
            outgoing <= 0;
        end else begin
            measured <= active;
            step <= position;
            if (sampled && last) begin
                packets[tail] <= packet;
                outgoing <= detectors >> width;
                tail <= (tail == BANKS-1) ? 0 : tail + 1'b1;
            end
            if (finish) head <= after_head;
        end
    end

    for (genvar t=0; t<W; t=t+1) begin : ring
        logic [C+K-1:0] bank [0:BANKS-1];
        wire capture = sampled && step == t;
        always_ff @(posedge clk)
            if (!rst && capture) bank[tail] <= {width,row_bits};
        wire [C+K-1:0] this_row = bank[head];
        assign window_sizes[t*C+:C] = this_row[K+:C];
        if (t == 0)
            assign window_data[t*K+:K] = this_row[K-1:0] ^ carry;
        else
            assign window_data[t*K+:K] = this_row[K-1:0];
        if (t < D) begin : prefix
            wire forward = t == D-1 && capture && tail == after_head;
            wire [C+K-1:0] next_row = forward ? {width,row_bits} : bank[after_head];
            assign {window_sizes[(W+t)*C+:C],window_data[(W+t)*K+:K]} =
                second == EMPTY ? 0 : next_row;
        end
    end
endmodule
