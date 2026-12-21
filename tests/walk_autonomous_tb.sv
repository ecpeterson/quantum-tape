// WALK_SITE replay with the complete decoder in the feedback loop.
// Only "read" requests input. Every result line describes a completed
// decoder row, including the seven terminal rows on either EXIT branch.
module bench #(parameter integer DEPTH=8, SLOTS=8, EAGER=1);
    logic clk=0, fast=0, ce=0, rst=1, din=0;
    logic [1791:0] bits=0;
    logic [2:0] flip_row=0, flip_lane=0, flip_early=0;
    logic [97:0] flip=0;
    wire hold, busy, commit, fault, done, frame_done, dout, dispatch;
    wire [5:0] code, active, measured, retired;
    wire valid, event_valid;
    wire [7:0] step, measured_step;
    wire [31:0] event_word;
    wire [13:0] raw, signs;
    wire [4:0] frame_x, frame_z;
    wire [3:0] checks;
    wire need_s, accept, disagree, start_j;
    wire [2:0] source_j, lane_fault;
    wire [97:0] tap_j, tap_valid, tx, tx_valid, site_use, site_join;
    logic coded=0, upset=0, pin_clk=0, stress=0;
    wire start_vote, reply_vote;
    walk_serial_vote chip_rx (.clk(pin_clk), .rst(rst), .sample(din), .decoded(start_vote));
    walk_serial_vote host_rx (.clk(pin_clk), .rst(rst), .sample(dout ^ upset), .decoded(reply_vote));
    walk_autonomous #(.DEPTH(DEPTH), .SLOTS(SLOTS), .EAGER(EAGER)) dut(.din(coded ? start_vote : din), .*);

    localparam integer N=35*112+7;
    integer ratio, ticks=0, peak=0, queue_wait=0, commit_wait=0, early_wait=0;
    integer arrivals=0, starts=0, completed=0, born[0:N-1], started;
    logic [429:0] expected[0:N-1];
    logic [415:0] received;
    logic [5:0] op;
    logic [7:0] row;
    integer t, phase, tick=-1, transfers=0, launches=0, uses=0;
    logic latch;
    logic [97:0] sent, enabled;
    logic [3:0] answer=0;

    // Zero-based fast edge numbers. Arrival is the first fast edge after
    // phase 13. Service includes both the accepting edge and the edge
    // producing done. An idle interval still contributes to elapsed ticks.
    task automatic fast_edge;
        if (dut.arrival) begin
            if (arrivals>=N) $fatal(1,"extra decoder row");
            born[arrivals]=ticks;
            expected[arrivals]={measured, measured_step, event_valid ? received : 416'd0};
            if (dut.incoming!==expected[arrivals]) $fatal(1,"frame assembly %0d",arrivals);
            arrivals=arrivals+1;
        end
        if (dut.start) begin
            if (starts!=completed || starts>=arrivals || dut.work!==expected[starts])
                $fatal(1,"decoder order %0d",starts);
            {op,row}=dut.work[429:416];
            started=ticks;
            starts=starts+1;
        end
        #1 fast=1; #1;
        if (dut.failed!==0 || fault!==0)
            $fatal(1,"decoder failed row %0d op %0d step %0d fast %0d",completed,op,row,ticks);
        if (dut.count>peak) peak=dut.count;
        if (dut.decoder_done) begin
            if (completed>=starts || dut.retire!==(row==6 && completed>=112) ||
                dut.early!==(op==22 && row==92))
                $fatal(1,"response flags %0d op %0d step %0d",completed,op,row);
            $display("result %0d %0d %0d %0d %0d %0d %0d %0d %0d",
                     op,row,dut.partial,dut.new_early,dut.retire ? dut.decoded : 14'd0,
                     dut.retire,born[completed],started,ticks);
            completed=completed+1;
        end
        fast=0; #1;
        ticks=ticks+1;
    endtask

    task automatic stall;
        integer waited;
        waited=0;
        while (hold) begin
            if (dut.queue_wait) queue_wait=queue_wait+1;
            else if (dut.commit_wait) commit_wait=commit_wait+1;
            else if (dut.early_wait) early_wait=early_wait+1;
            if (!busy || waited>=1000000)
                $fatal(1,"missing decoder response comparison %0d phase %0d",t,phase);
            fast_edge();
            waited=waited+1;
        end
    endtask

    initial begin
        if (!$value$plusargs("ratio=%d",ratio)) ratio=8;
        if (ratio<1) $fatal(1,"need at least one fast edge per master edge");
        stress=$test$plusargs("stress");
        coded=$test$plusargs("pins");
        #1 fast=1; #1 fast=0;
        #1 clk=1; pin_clk=1; #1 clk=0; pin_clk=0; #1 rst=0;
        if ($test$plusargs("blind")) force dut.core.control.lanes[1].lane.meter_bits = '0;
        if (coded) begin
            din=1;
            repeat(2) begin #1 pin_clk=1; #1 pin_clk=0; end
        end
        for (t=0; t<37*112+4; t=t+1) begin
            din=t==0 && !coded;
            flip_early=stress && active==22 && step==93 ? 2 : 0;
            flip_lane=stress && active==22 && step==94 ? 1 : 0;
            for (phase=0; phase<16; phase=phase+1) begin
                ce=phase==0;
                // Align the next physical row during the preceding transfer.
                if (phase==1) begin
                    if (valid) begin
                        $display("read %0d %0d",active,step); $fflush();
                        if ($fscanf(32'h80000000,"%h",bits)!=1) $fatal(1,"no reports");
                    end else bits=0;
                end
                flip_row=stress && event_valid && phase>=1 && phase<=13 ? 2 : 0;
                #1;
                stall();
                if (event_valid && phase>=1 && phase<=13) begin
                    if ((^event_word)===1'bx) $fatal(1,"undriven detector link %d %d",t,phase);
                    received[32*(phase-1)+:32]=event_word;
                    transfers=transfers+1;
                    if (phase==13)
                        $display("event %0d %h",received[415:400],received[399:0]);
                end
                if (ce) begin
                    if (step!==t%112) $fatal(1,"phase %d",t);
                    if (start_j!==(active==22 && step==95)) $fatal(1,"launch %d",t);
                    if (start_j) begin
                        tick=0; launches=launches+1;
                        $display("launch %0d %0d",t,source_j);
                    end
                    if (|site_use) begin
                        if ((site_use & tap_valid)!==site_use) $fatal(1,"stale tap");
                        $display("use %0d %h %h",t,site_use,site_join);
                        uses=uses+1;
                    end
                    latch=commit;
                end
                if (phase%4==0) begin
                    flip=stress && tick>=0 && tick<3 ? 98'd2 : 0;
                    upset=coded && t>=37*112 && phase/4==1+t%3;
                    #1 sent=tx & tx_valid; enabled=tx_valid;
                    if (coded && phase==12 && t>=37*112) begin
                        if (reply_vote!==dout) $fatal(1,"pin data %d",t);
                        answer={answer[2:0],reply_vote};
                    end
                    if (tick<0 && |tx_valid) $fatal(1,"unexpected link activity");
                end
                #1 clk=1; pin_clk=phase%4==0; #1;
                if (fault!==0 || done!==(t>=36*112) || frame_done!==(t>=36*112+49))
                    $fatal(1,"control %d %d",t,phase);
                if (phase%4==0 && tick>=0) begin
                    $display("tree %0d %h %h %h %h %h",tick,sent,enabled,flip,tap_j,tap_valid);
                    tick=tick==55 ? -1 : tick+1;
                end
                if (ce) begin
                    if (dispatch) $display("issue %0d %0d",t,code);
                    if (latch)
                        $display("commit %0d %0d %0d %0d %0d %0d %0d %0d %0d",t,retired,
                                 raw,signs,frame_x,frame_z,need_s,checks,accept);
                    if (t>=37*112) begin
                        if (!coded) answer={answer[2:0],dout};
                    end else if (dout!==0) $fatal(1,"early output");
                end
                #1 clk=0; pin_clk=0; ce=0;
                // Elide idle pulses only when there is no pending handshake.
                for (integer k=0; k<ratio; k=k+1) begin
                    if (busy) fast_edge();
                    else ticks=ticks+1;
                end
            end
        end
        if (launches!=15 || uses!=105 || disagree!==stress) $fatal(1,"bad coverage");
        if (transfers!==13*(3920+7*accept) || completed!=N || busy || peak>DEPTH)
            $fatal(1,"incomplete decoder transfers %0d completed %0d",transfers,completed);
        $display("timing %0d %0d %0d %0d %0d",ticks,peak,queue_wait,commit_wait,early_wait);
        $display("reply %b",answer);
        $finish;
    end
endmodule
