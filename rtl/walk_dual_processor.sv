// Complete distance-five resident controller. The two clocks have a known
// phase relationship. After each rising clk edge, allow the measured row
// and request toggle to settle before the first rising fast edge. Complete
// the service with setup time before the next clk edge. This interface
// does not synchronize independent clocks. Reset on both clocks before use.
//
// The decoder holds its response until the next row starts. Sample it on
// clk and retain that packet for the commit point in the following lap.
// Any overrun, missing correction or decoder fault invalidates the job.
module walk_dual_processor(
    input wire clk, fast, rst, din,
    input wire [270:0] bits,
    output wire valid,
    output wire [5:0] active,
    output wire [7:0] step,
    output wire busy, fault, done, frame_done, dout
);
    wire dispatch, bus_valid, bus_bit, commit, need_s, accept;
    wire [5:0] code, measured, retired;
    wire [7:0] measured_step;
    wire [13:0] raw, signs;
    wire [4:0] frame_x, frame_z;
    wire [3:0] checks;
    wire [287:0] events;
    wire [15:0] event_count;
    wire event_valid, control_fault, reply;
    logic correction_valid;
    logic [13:0] correction;
    walk_frame_trace #(.D(5), .SLACK(1)) controller(
        .fault(control_fault), .dout(reply), .*
    );

    logic request, seen, sent, overrun;
    wire decoding, ready, failed;
    wire [13:0] decoded;
    wire start = request != seen;
    assign busy = start || decoding;
    assign fault = overrun || control_fault || failed;
    assign dout = !fault && reply;
    walk_dual decoder(
        .fast(fast), .rst(rst), .start(start),
        .op(event_valid ? measured : 6'd63), .row(measured_step), .hits(events),
        .busy(decoding), .valid(ready), .failed(failed), .correction(decoded)
    );

    always_ff @(posedge fast)
        if (rst) seen <= 0;
        else seen <= request;

    // A rejection is followed by five empty rows. On acceptance the
    // meter receives five real PARK rows from the stationary receiver.
    wire launch = valid || (retired == 19 && step < 5);
    always_ff @(posedge clk) begin
        if (rst) begin
            request <= 0;
            sent <= 0;
            overrun <= 0;
            correction <= 0;
            correction_valid <= 0;
        end else begin
            if (busy) overrun <= 1;
            sent <= launch;
            if (launch) request <= ~request;
            if (commit) correction_valid <= 0;
            if (sent && ready) begin
                if (correction_valid) overrun <= 1;
                correction <= decoded;
                correction_valid <= 1;
            end
        end
    end
endmodule
