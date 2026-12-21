
module reconsider_bench;
    localparam integer D=`DISTANCE, W=14*(D+1), LAPS=124, M=9*D*D+10*D-4, K=12*(D*D-1);
    reg [M*W-1:0] physical [0:LAPS];
    reg [9:0] lengths [0:24*256-1];
    logic clk=0, fast=0, rst=1, din=0;
    logic [M-1:0] bits;
    wire fault, done, frame_done, dout, valid, busy, hold;
    wire [5:0] active;
    wire [7:0] step;
    walk_reconsider_processor #(.D(D),.DEPTH(`WAITING),.CAP(`CAPACITY)) dut(.*);

    integer t, offset, base, count, ticks;
    logic latch;
    logic [3:0] answer=0;
    integer budget,delay_ticks,periods=0,served=0,remaining,max_set=0;
    integer gather=0,auction=0,exchanges=0,groups=0,exact=0,peak=0;
    task run_period;
        begin
            remaining=budget;
            while(remaining>0 && (busy || dut.ready || $test$plusargs("full_clocks"))) begin
                if(dut.start) begin
                    if(ticks!=0) $fatal(1,"overlap");
                    gather=0;auction=0;exchanges=0;groups=0;exact=0;
                end
                if(dut.start || dut.decoding) begin
                    ticks=ticks+1;
                    if(dut.decoder.phase<=7) gather=gather+1;
                    else if(dut.decoder.phase<=10) auction=auction+1;
                    else if(dut.decoder.phase<=13) exchanges=exchanges+1;
                    else if(dut.decoder.phase<=18) groups=groups+1;
                    if(dut.decoder.phase==17) exact=exact+1;
                end
                #1 fast=1; #1 fast=0; #1;
                if(fault!==0 || ticks>50000) $fatal(1,"decoder at t=%d row=%d phase=%d",t,served,dut.decoder.phase);
                if(!dut.decoding && ticks!=0) begin
                    if(dut.ready!==((served>=W)&&(served%W==D-1))) $fatal(1,"retire at %d",served);
                    $display("service %0d %0d %0d %0d %0d %0d %0d",ticks,dut.decoder.n,
                             gather,auction,exchanges,groups,exact);
                    if(max_set<dut.decoder.n) max_set=dut.decoder.n;
                    served=served+1; ticks=0;
                end
                if(dut.count>peak) peak=dut.count;
                remaining=remaining-1;
            end
            if(busy!==0 && busy!==1) $fatal(1,"unknown busy");
        end
    endtask
    initial begin
        ticks=0;
        if(!$value$plusargs("budget=%d",budget) || budget<1) $fatal(1,"budget");
        $readmemh("physical.hex",physical);
        $readmemh("lengths.hex",lengths);
        #1 clk=1; #1 clk=0; #1 fast=1; #1 fast=0; #1 rst=0; #1;
        for(t=0;t<(LAPS+2)*W+4;t=t+1) begin
            delay_ticks=0;
            while(hold===1) begin
                if(delay_ticks>50000) $fatal(1,"deadlock at %d",t);
                run_period();
                delay_ticks=delay_ticks+budget;
                periods=periods+1;
            end
            if(delay_ticks!=0) $display("pause %0d %0d",t,delay_ticks/budget);
            if(hold!==0) $fatal(1,"invalid hold at %d",t);
            din=t==0;
            if(valid) begin
                if(step==0) begin
                    base=0;
                    $display("lap %0d",active);
                end
                // Only the hardware-selected operation addresses this
                // geometry ROM. The input file holds whole physical laps.
                count=lengths[{active,step}];
                bits=physical[t/W-1][base+:M] & ({M{1'b1}} >> (M-count));
                base=base+count;
            end else bits='x;
            latch=dut.commit;
            #1 clk=1; #1;
            if(fault!==0 || done!==(t>=(LAPS+1)*W) ||
               frame_done!==(t>=(LAPS+1)*W+W/2-7)) $fatal(1,"control at %d",t);
            offset=t%W-(W/2-6);
            if(dut.dispatch!==(t<LAPS*W && offset==0) ||
               dut.bus_valid!==(t<LAPS*W && offset>=0 && offset<6) ||
               (dut.bus_valid && dut.bus_bit!==dut.code[5-offset])) $fatal(1,"bus at %d",t);
            if(dut.dispatch) $display("issue %0d %0d",t,dut.code);
            if(latch) begin
                $display("commit %0d %0d %0d %0d %0d %0d %0d %0d %0d",t,dut.retired,
                         dut.raw,dut.signs,dut.frame_x,dut.frame_z,dut.need_s,dut.checks,dut.accept);
                $fflush();
            end
            if(t>=(LAPS+2)*W) answer={answer[2:0],dout};
            else if(dout!==0) $fatal(1,"early output");
            #1 clk=0;
            if(dut.event_valid) $display("event %0d %h",dut.event_count,dut.events);
            run_period();
        end
        if(busy || ticks!=0 || served!=LAPS*W+D) $fatal(1,"unfinished job");
        $display("summary %0d %0d %0d %0d",budget,periods,peak,max_set);
        $display("reply %b",answer);
        $finish;
    end
endmodule
