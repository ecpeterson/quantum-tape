// Drive site detector frames directly. Expected data are read only by the
// scoreboard and have no path to the decoder. Chart placement in the cache
// can vary, so look up each expected state by its complete signed tag.
module bench;
    reg clk=0, rst=1, start=0;
    reg [5:0] op;
    reg [7:0] row;
    reg [415:0] frame;
    wire ready, done, failed, retire, early, decision;
    wire [13:0] correction, partial;
    walk_signed_decoder #(.CAP(40), .SLOTS(8), .PAIRS(128)) dut(.*);

    reg [6:0] expected_tick;
    reg [13:0] expect_partial, expect_cut, tag;
    reg expect_early, expect_retire, expect_occupied;
    reg [593:0] context_bits;
    reg [7:0] seen;
    reg [38:0] hit;
    reg [39:0] matched;
    reg [27:0] packet, hint;
    integer nhits;
    reg sent=0, signed_bit;
    string path;
    integer vectors, latency, status, count, i, j, found;
    integer n=0, clocks=0, total=0, worst=0, peak=0, charts=0, signs=0, packets=0;
    integer issued=0, latest=0, earliest=112, max_pairs=0, max_live=0;

    // Track the maximum use of the sparse hit table before pairing, and
    // of the candidate list before selection. Exclude the overflow tests.
    reg replay=0;
    always @(posedge clk) begin
        if (replay && dut.phase==dut.BEGIN_ROW && $countones(dut.live)>max_live)
            max_live=$countones(dut.live);
    end

    task automatic pulse;
        begin
            #1 clk=1; #1 clk=0; #1;
            clocks=clocks+1;
        end
    endtask
    task automatic step;
        begin
            pulse();
            if (failed!==0 || clocks>=200000)
                $fatal(1,"transaction %0d op %0d row %0d failed=%b after %0d clocks",
                       n,op,row,failed,clocks);
        end
    endtask
    task automatic clear;
        begin
            start=0; rst=1; pulse(); rst=0; #1;
            if ({failed,ready,done}!==3'b010) $fatal(1,"reset");
        end
    endtask
    task automatic probe(input [7:0] index, input [15:0] width,
                         input [399:0] hits, input bit expect_failure);
        begin
            clocks=0;
            op=14; row=index; frame={width,hits};
            start=1; pulse(); start=0;
            while (!done && !failed && clocks<20000) pulse();
            if (failed!==expect_failure || (!expect_failure && done!==1))
                $fatal(1,"guard row %0d width %0d failed=%b expected=%b",index,width,failed,expect_failure);
            if (expect_failure) begin
                repeat (3) pulse();
                if (failed!==1 || ready!==0) $fatal(1,"failure not sticky");
            end
        end
    endtask

    initial begin
        if (!$value$plusargs("vectors=%s",path)) $fatal(1,"missing +vectors");
        vectors=$fopen(path,"r");
        latency=$fopen({path,".cycles"},"w");
        if (!vectors || !latency) $fatal(1,"cannot open files");
        // INIT has 120 pins on row 0, then 240 on the following two.
        clear(); probe(1,240,0,1);       // out-of-order
        clear(); probe(0,119,0,1);       // wrong length
        clear(); probe(0,120,400'd1<<120,1); // nonzero padding
        clear(); probe(0,120,{41{1'b1}},1);  // exceeds CAP
        // At t=2, pins 13..50 induce exactly 128 candidate pairs.
        clear(); probe(0,120,400'h7ffffffffe000,0); probe(1,240,0,0); probe(2,240,0,0);
        if (dut.n!==128) $fatal(1,"did not fill candidate store");
        // Pins 0..39 fit the hit store but induce 148 candidates.
        clear(); probe(0,120,{40{1'b1}},0); probe(1,240,0,0); probe(2,240,0,1);
        if (dut.n!==128) $fatal(1,"wrong overflow cause");
        clear();
        replay=1;
        while (!$feof(vectors)) begin
            status=$fscanf(vectors,"%d %d %h %d %h %d %d %h %d %d",
                           op,row,frame,expected_tick,expect_partial,expect_early,
                           expect_retire,expect_cut,expect_occupied,count);
            if (status!=10) begin
                if (status>0 || !$feof(vectors)) $fatal(1,"truncated vector %0d",n);
            end else begin
                clocks=0;
                while (ready!==1) begin
                    step();
                    if (done!==0) $fatal(1,"repeated done before transaction %0d",n);
                end
                start=1; step(); start=0;
                if (done!==0) $fatal(1,"repeated done on launch %0d",n);
                // A FIFO may replace every input bit once a row is accepted.
                op=~op; row=~row; frame=~frame;
                while (done!==1) begin
                    if ({ready,done}!==2'b00) $fatal(1,"bad handshake at %0d",n);
                    step();
                end
                op=~op; row=~row; frame=~frame;
                if (partial!==expect_partial || early!==expect_early ||
                    retire!==expect_retire || correction!==expect_cut)
                    $fatal(1,"transaction %0d op %0d row %0d partial %h/%h early %b/%b retire %b/%b cut %h/%h",
                           n,op,row,partial,expect_partial,early,expect_early,
                           retire,expect_retire,correction,expect_cut);
                // Check the first permitted release using the *reference*
                // chart count, then check the promise through retirement.
                if (decision!==(op==22 && !sent &&
                        ((row>=dut.T_RELEASE && count==0) || row==92)))
                    $fatal(1,"transaction %0d op %0d row %0d decision %b",n,op,row,decision);
                if (decision) begin
                    signed_bit=partial[10];
                    sent=1;
                    issued=issued+1;
                    if (row<earliest) earliest=row;
                    if (row>latest) latest=row;
                end
                if (sent && partial[10]!==signed_bit) $fatal(1,"changed T sign at %0d",n);
                if (retire) sent=0;
                if (dut.bank.count!==count || dut.bank.occupied!==expect_occupied ||
                    dut.bank.tick!==expected_tick)
                    $fatal(1,"transaction %0d op %0d row %0d count %0d/%0d busy %b/%b tick %0d/%0d",
                           n,op,row,dut.bank.count,count,dut.bank.occupied,expect_occupied,
                           dut.bank.tick,expected_tick);
                seen=0;
                for (i=0; i<count; i=i+1) begin
                    if ($fscanf(vectors,"%h %h",tag,context_bits)!=2) $fatal(1,"missing state");
                    found=0;
                    for (j=0; j<count; j=j+1) begin
                        if (dut.bank.tags[j]===tag) begin
                            if (seen[j]) $fatal(1,"duplicate tag %h",tag);
                            found=found+1;
                            seen[j]=1;
                            if (dut.bank.states[j]!==context_bits)
                                $fatal(1,"transaction %0d op %0d row %0d tag %h context diff %h",
                                       n,op,row,tag,dut.bank.states[j]^context_bits);
                        end
                    end
                    if (found!=1) $fatal(1,"transaction %0d tag %h found %0d times",n,tag,found);
                end
                if ($fscanf(vectors,"%h %d",packet,nhits)!=2) $fatal(1,"missing filter state");
                if (dut.packet!==packet) $fatal(1,"both banks at %0d got %h want %h",n,dut.packet,packet);
                matched=0;
                for (i=0; i<nhits; i=i+1) begin
                    if ($fscanf(vectors,"%h",hit)!=1) $fatal(1,"missing survivor");
                    found=0;
                    for (j=0; j<40; j=j+1)
                        if (dut.live[j] && {dut.oldest[j],dut.middle[j],dut.index[j]}=={1'b0,hit[9:0]}) begin
                            matched[j]=1;
                            found=found+1;
                            hint=dut.shifted[j] ? {14'b0,dut.hints[j][27:14]} : dut.hints[j];
                            if (dut.hinted[j]!==hit[10] || (hit[10] && hint!==hit[38:11]))
                                $fatal(1,"row %0d incorrect hint at %h",n,hit[9:0]);
                        end
                    if (found!=1) $fatal(1,"row %0d survivor %h count %0d",n,hit[9:0],found);
                end
                if (matched!==dut.live) $fatal(1,"row %0d spurious hits",n);
                $fdisplay(latency,"%0d %0d %0d %0d %0d %0d %0d",n,op,row,clocks,count,decision,dut.n);
                if (clocks>worst) worst=clocks;
                if (count>peak) peak=count;
                if (dut.n>max_pairs) max_pairs=dut.n;
                total=total+clocks;
                charts=charts+count;
                signs=signs+early;
                packets=packets+retire;
                n=n+1;
            end
        end
        step();
        if (done!==0 || n!=3927 || signs!=15 || issued!=15 || packets!=35 || sent)
            $fatal(1,"incomplete job");
        $fclose(vectors);
        $fclose(latency);
        $display("%s passed %0d rows, %0d signs, %0d retirements, %0d charts, peak %0d, total %0d clocks, max %0d",
                 path,n,signs,packets,charts,peak,total,worst);
        $display("decisions %0d rows %0d..%0d, peak %0d hits and %0d candidates",
                 issued,earliest,latest,max_live,max_pairs);
        $finish;
    end
endmodule
