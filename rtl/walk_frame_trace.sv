// One-resident-job interface between the walking meter, the continuous
// decoder and the 15-to-1 controller. The internal decoder port produces
// one correction mask per lap. DIN carries the start pulse alone.
// The signed raw packet already folds XA/XB/ZA/ZB and the injection x,b
// into its ten frame slots. High bits are a, source, or the CHECK word.
// Detector rows are registered by walk_meter. No outgoing probe bits
// are exposed: the last row saves those signs for the next row's XOR.
// First non-reset edge is zero. Sample correction_valid and correction
// on each high commit edge. A miss invalidates the job until reset.
module walk_frame_trace #(
    parameter integer D=3, SLACK=1,
    parameter integer M=9*D*D+10*D-4, K=12*(D*D-1),
    parameter bit NARROW=0, OVERLAP=0
)(
    input wire clk, rst, din,
    input wire [M-1:0] bits,
    input wire [13:0] correction,
    input wire correction_valid,
    output wire commit, fault, done, frame_done, dout,
    output wire dispatch, bus_valid, bus_bit,
    output wire [5:0] code,
    output wire valid, event_valid,
    output logic [5:0] active, measured, retired,
    output logic [7:0] step, measured_step,
    output wire [K-1:0] events,
    output wire [15:0] event_count,
    output logic [13:0] raw,
    output wire [13:0] signs,
    output wire [4:0] frame_x, frame_z,
    output wire [3:0] checks,
    output wire need_s, accept
);
    localparam integer W=7*(2*D+2), PORTS=6*(D*D-1);
    localparam [5:0] NONE=63, PARK=23, ACCEPT=18, REJECT=19,
                     WAIT_SOURCE=21, WAIT_OUT=20, CHECK=15;
    wire protocol_error;
    wire [K-1:0] detectors;
    wire [13:0] packet;
    wire [15:0] count;
    logic [PORTS-1:0] outgoing;
    logic late;
    wire reply;

    walk_factory #(.D(D), .SLACK(SLACK), .ROUTING(NARROW), .OVERLAP(OVERLAP)) master (.*);
    walk_frame #(.D(D)) tracker (.dout(reply), .*);
    walk_meter meter (.code(active), .*);

    assign valid = active != NONE;
    assign event_valid = measured != NONE;
    assign fault = late || protocol_error;
    assign dout = !fault && reply;
    assign commit = step == W/2-7 && retired != NONE && !frame_done;
    assign signs = raw ^ correction;

    // The first slice has the same leading stabilizers as the preceding
    // cut. The final outgoing signs are appended to the trailing slice.
    wire last = measured_step == W-1;
    wire [15:0] ports = (D*D-1) *
        (measured == REJECT ? 0 :
         measured == WAIT_SOURCE ? 6 :
         measured == ACCEPT || measured == WAIT_OUT || measured == CHECK ? 1 : 5);
    assign event_count = !event_valid ? 0 : last ? count-ports : count;
    wire [K-1:0] carry = measured_step == 0 ? outgoing : 0;
    assign events = (detectors ^ carry) & ({K{1'b1}} >> (K-event_count));

    always_ff @(posedge clk) begin
        if (rst) begin
            step <= 0;
            measured_step <= 0;
            active <= NONE;
            measured <= NONE;
            retired <= NONE;
            outgoing <= 0;
            raw <= 0;
            late <= 0;
        end else begin
            measured <= active;
            measured_step <= step;
            if (step == W-1) begin
                step <= 0;
                retired <= active;
                active <= active == ACCEPT ? PARK :
                          active == REJECT || done ? NONE : code;
            end else begin
                step <= step + 1'b1;
                if (active == PARK && step == D-1) active <= NONE;
            end
            if (event_valid && last) begin
                raw <= packet;
                outgoing <= detectors >> event_count;
            end
            if (commit && !correction_valid) late <= 1;
        end
    end
endmodule
