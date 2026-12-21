// Phase-related clocks. Supply at least one fast edge between slow edges.
// When hold is high, keep running fast until hold clears before advancing
// clk. Both directions require setup and hold margin. The FIFO contains
// waiting rows in addition to the one in service.
module walk_reconsider_processor #(
    parameter integer D=7, DEPTH=8, CAP=64,
    parameter integer M=9*D*D+10*D-4, K=12*(D*D-1)
)(
    input wire clk, fast, rst, din,
    input wire [M-1:0] bits,
    output wire valid,
    output wire [5:0] active,
    output wire [7:0] step,
    output wire hold, busy, fault, done, frame_done, dout
);
    localparam integer W=7*(2*D+2), Q=DEPTH>0 ? DEPTH : 1;
    wire dispatch, bus_valid, bus_bit, commit, need_s, accept;
    wire [5:0] code, measured, retired;
    wire [7:0] measured_step;
    wire [13:0] raw, signs;
    wire [4:0] frame_x, frame_z;
    wire [3:0] checks;
    wire [K-1:0] events;
    wire [15:0] event_count;
    wire event_valid, control_fault, reply;
    logic correction_valid;
    logic [13:0] correction;
    walk_frame_trace #(.D(D), .SLACK(1)) controller(
        .fault(control_fault), .dout(reply), .*
    );

    logic request, seen, overrun, sent, received, overflow;
    wire decoding, ready, failed;
    wire [13:0] decoded;
    wire launch = valid || (retired==19 && step<D);
    wire arrival = request!=seen;
    logic [$clog2(Q+1)-1:0] count, head, tail;
    logic [K+19:0] fifo [0:Q-1];
    wire [K+19:0] incoming = {event_valid ? measured : 6'd63,code,measured_step,events};
    wire [K+19:0] work = count==0 ? incoming : fifo[head];
    wire start = !decoding && (count!=0 || arrival);
    wire pop = start && count!=0;
    wire push = arrival && (count!=0 || decoding);
    assign busy = arrival || decoding || count!=0;
    wire response = (sent ^ ready)!=received;
    wire due = step==W/2-8 && retired!=63 && !frame_done;
    wire packet_wait = due && !(correction_valid || response);
    wire queue_wait = launch && decoding && count==DEPTH;
    assign hold = arrival || packet_wait || queue_wait;
    assign fault = overrun || control_fault || failed || overflow;
    assign dout = !fault && reply;
    walk_reconsider #(.CAP(CAP)) decoder(
        .fast(fast), .rst(rst), .start(start),
        .op(work[K+19-:6]), .following(work[K+13-:6]), .row(work[K+7-:8]), .hits(work[K-1:0]),
        .busy(decoding), .valid(ready), .failed(failed), .correction(decoded)
    );

    // Fall through on an empty queue. Capture the issued successor
    // with its row, even when service lags behind the master.
    always_ff @(posedge fast) begin
        if (rst) begin
            seen<=0; sent<=0; count<=0; head<=0; tail<=0; overflow<=0;
        end else begin
            seen<=request;
            if(ready) sent<=~sent;
            if(push) begin
                if(count==DEPTH && !pop) overflow<=1;
                fifo[tail]<=incoming;
                tail<=tail==Q-1 ? 0 : tail+1'b1;
            end
            if(pop) head<=head==Q-1 ? 0 : head+1'b1;
            if(push!=pop) count<=push ? count+1'b1 : count-1'b1;
        end
    end

    always_ff @(posedge clk) begin
        if(rst) begin
            request<=0; received<=0; correction<=0; correction_valid<=0; overrun<=0;
        end else begin
            if(hold) overrun<=1;
            if(launch) request<=~request;
            if(commit) correction_valid<=0;
            if(response) begin
                if(correction_valid) overrun<=1;
                received<=~received;
                correction<=decoded;
                correction_valid<=1;
            end
        end
    end
endmodule
