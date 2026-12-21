// Resident d=7 site controller and signed decoder. Compile with WALK_SITE.
// clk runs the 16 phases of each comparison, ce high on phase zero only.
// fast and clk are phase related. Leave at least one fast rising edge between
// successive clk edges, with setup/hold margin in both directions. While
// hold is high, freeze clk and its inputs (including ce) and run fast.
// Reset both domains before the job. Tie the fault-injection ports low.
module walk_autonomous #(
    parameter integer DEPTH=8, SLOTS=8, EAGER=1
) (
    input wire clk, fast, ce, rst, din,
    input wire [1791:0] bits,
    input wire [2:0] flip_lane, flip_row, flip_early,
    input wire [97:0] flip,
    output wire hold, busy, commit, fault, done, frame_done, dout, dispatch,
    output wire [5:0] code, active, measured, retired,
    output wire valid, event_valid,
    output wire [7:0] step, measured_step,
    output wire [31:0] event_word,
    output wire [13:0] raw, signs,
    output wire [4:0] frame_x, frame_z,
    output wire [3:0] checks,
    output wire need_s, accept, disagree, start_j,
    output wire [2:0] source_j, lane_fault,
    output wire [97:0] tap_j, tap_valid, tx, tx_valid,
    output wire [97:0] site_use, site_join
);
    wire [41:0] correction;
    wire [2:0] correction_valid, t_correction, t_correction_valid;
    wire control_fault, reply;
    walk_early core (.fault(control_fault), .dout(reply), .*);

    // The voted 32-bit link is sampled on phases 1..13, least significant
    // word first. The metadata is stable until the next comparison edge.
    // ACCEPT has seven measured PARK rows. Only REJECT needs zero padding.
    logic [3:0] phase;
    logic [415:0] frame;
    logic request, seen;
    wire drain = !event_valid && retired==19 && measured_step<7;
    wire submit = phase==13 && (event_valid || drain);
    wire arrival = request != seen;
    wire [429:0] incoming = {measured, measured_step, drain ? 416'd0 : frame};
    always_ff @(posedge clk) begin
        if (rst) begin
            phase <= 0;
            request <= 0;
            frame <= 0;
        end else begin
            phase <= ce ? 4'd1 : phase + 1'b1;
            if (phase>=1 && phase<=13 && event_valid)
                frame <= {event_word, frame[415:32]};
            if (submit) request <= ~request;
        end
    end

    // DEPTH waiting rows in addition to the one in service. Bypass the
    // memory when idle. A full queue may pop and push on the same edge.
    localparam integer AW = DEPTH>1 ? $clog2(DEPTH) : 1;
    logic [AW-1:0] head, tail;
    logic [$clog2(DEPTH+1)-1:0] count;
    logic [429:0] fifo [0:DEPTH-1];
    wire [429:0] work = count==0 ? incoming : fifo[head];
    wire ready, decoder_done, failed, retire, early, decision;
    wire [13:0] decoded, partial;
    wire start = ready && (count!=0 || arrival);
    wire pop = start && count!=0;
    wire push = arrival && (count!=0 || !ready);
    assign busy = arrival || count!=0 || !ready || decoder_done;
    walk_signed_decoder #(.SLOTS(SLOTS)) decoder (
        .clk(fast), .rst(rst), .start(start), .op(work[429:424]),
        .row(work[423:416]), .frame(work[415:0]), .ready(ready),
        .done(decoder_done), .failed(failed), .correction(decoded),
        .retire(retire), .early(early), .decision(decision), .partial(partial)
    );

    // Each response has one consumer. The row-6 retirement must be taken
    // at +49 before the next lap can retire. Likewise +93 consumes the
    // settled T sign before another T can begin. Forward a response
    // directly if its done pulse spans the sampling edge.
    logic [13:0] packet;
    logic t_bit, packet_sent, early_sent, packet_taken, early_taken;
    wire new_packet = decoder_done && retire;
    wire new_early = decoder_done && (EAGER ? decision : early);
    wire packet_valid = (packet_sent ^ new_packet) != packet_taken;
    wire early_valid = (early_sent ^ new_early) != early_taken;
    assign correction = {3{new_packet ? decoded : packet}};
    assign correction_valid = {3{packet_valid}};
    assign t_correction = {3{new_early ? partial[10] : t_bit}} ^ flip_early;
    assign t_correction_valid = {3{early_valid}};

    logic decoder_fault, overrun;
    wire queue_wait = submit && count==DEPTH && !pop;
    wire commit_wait = ce && commit && !packet_valid;
    wire early_due = ce && active==22 && step==93;
    wire early_wait = early_due && !early_valid;
    assign fault = control_fault || overrun || decoder_fault || failed;
    assign hold = !fault && (queue_wait || commit_wait || early_wait);
    assign dout = reply && !fault;
    always_ff @(posedge clk) begin
        if (rst) begin
            packet_taken <= 0;
            early_taken <= 0;
            overrun <= 0;
        end else begin
            if (hold || arrival) overrun <= 1;
            if (ce && commit) packet_taken <= ~packet_taken;
            if (early_due) early_taken <= ~early_taken;
        end
    end
    always_ff @(posedge fast) begin
        if (rst) begin
            seen <= 0;
            count <= 0;
            head <= 0;
            tail <= 0;
            packet_sent <= 0;
            early_sent <= 0;
            packet <= 0;
            t_bit <= 0;
            decoder_fault <= 0;
        end else begin
            seen <= request;
            if (failed || (push && count==DEPTH && !pop)) decoder_fault <= 1;
            if (push) begin
                fifo[tail] <= incoming;
                tail <= tail==DEPTH-1 ? 0 : tail+1'b1;
            end
            if (pop) head <= head==DEPTH-1 ? 0 : head+1'b1;
            if (push!=pop) count <= push ? count+1'b1 : count-1'b1;
            if (new_packet) begin
                packet <= decoded;
                packet_sent <= ~packet_sent;
            end
            if (new_early) begin
                t_bit <= partial[10];
                early_sent <= ~early_sent;
            end
        end
    end
endmodule
