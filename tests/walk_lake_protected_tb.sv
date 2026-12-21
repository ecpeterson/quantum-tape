// Directed faults in the actual system, using a compiler-produced image
// and ROM. Compare each edge with a clean execution from the same reset.
// All detector rows are zero. Exercise the retry and dock handshakes.
module walk_lake_protected_tb;
    reg clk=0, rst=1, load=0, din=0, row_valid=0;
    reg [9:0] row_count=1;
    reg [3:0] raw=0;
    wire row_ready,source_ready,meter_ready,layer_start,probe;
    wire [1:0] kind;
    wire [3:0] count;
    wire [95:0] ops;
    wire [31:0] now;
    wire [9:0] outframe;
    wire released,exhausted,aborted,fault,read_valid;
    wire [4:0] read_bits;
    wire [308:0] seam_layers;
    wire [2:0] seam_excluded;
    wire seam_inhibit;
    reg seam_ready=1,seam_fault=0;
    reg [3583:0] reports=0;
    wire [1791:0] boundary=0;
    walk_lake_system #(.ROM_FILE("walk_lake_layers.hex")) dut(
        .source_valid(1'b1),.meter_valid(1'b1),.source_signs(2'b0),.*
    );

    // Include what is actually received by the decoder. Probing only the
    // top-level readouts could miss an unprotected internal fanout.
    wire [767:0] trace_word={
        row_ready,source_ready,meter_ready,layer_start,probe,kind,count,ops,
        now,outframe,released,exhausted,aborted,fault,read_valid,read_bits,
        dut.state,dut.remaining,dut.begin_block,dut.req,dut.pc,dut.regs,
        dut.block_index,dut.attempt,dut.route,dut.inverse,dut.factory_id,
        dut.head_valid,dut.head,dut.check_valid,dut.checks,dut.at_dock,
        dut.value,dut.correction,dut.factory_packet,dut.data_packet,
        dut.prepared,dut.prefetched,dut.known_frame,dut.data_frame,
        dut.decoder.accept,dut.decoder.enter,dut.decoder.leave,dut.decoder.settle,
        dut.decoder.kind,dut.decoder.count,dut.decoder.ops,dut.decoder.clear_mask,
        dut.decoder.source_word,dut.decoder.now,dut.decoder.probe,dut.decoder.row_count
    };
    reg [767:0] golden[0:65535];
    integer cycles,limit,blocks,meters,scenario;
    reg [2:0] expected_bad;

    task automatic pulse;
        begin #1 clk=1; #1 clk=0; #1; end
    endtask

    task automatic restart;
        integer f,b,i;
        begin
            raw=0; row_valid=0; row_count=1; seam_ready=1; seam_fault=0;
            rst=1; pulse(); rst=0;
            if(scenario==22) f=$fopen("adaptive.bin","rb");
            else if(scenario>=20) f=$fopen("measure.bin","rb");
            else f=$fopen("job.bin","rb");
            if(!f) $fatal(1,"missing job");
            load=1;
            b=$fgetc(f);
            while(b>=0) begin
                for(i=7;i>=0;i=i-1) begin din=b[i]; pulse(); end
                b=$fgetc(f);
            end
            $fclose(f);
            load=0; pulse();
            if(dut.begin_block!==1 || dut.control_bad!==0 || dut.control_lost!==0 || fault!==0)
                $fatal(1,"bad initial state in test %0d",scenario);
            cycles=0; blocks=0; meters=0; expected_bad=0;
        end
    endtask

    task automatic compare_step;
        begin
            // Compression is legal only on empty, drained input intervals.
            row_valid=row_ready && !dut.busy;
            row_count=row_valid ? dut.remaining : 1;
            raw=(meter_ready && dut.block_index==33 && dut.attempt==0) ? 1 : 0;
            #1;
            if(cycles>=65536 || fault!==0 || dut.control_lost!==0)
                $fatal(1,"unwanted stop at test %0d clock %0d",scenario,cycles);
            if(!scenario) golden[cycles]=trace_word;
            else if(cycles>=limit || trace_word!==golden[cycles])
                $fatal(1,"bad vote at test %0d clock %0d, delta=%h",scenario,cycles,
                       trace_word^golden[cycles]);
            if(dut.begin_block) begin
                blocks=blocks+1;
                if(dut.block_index==1 && (dut.regs!==4 || dut.route!==28))
                    $fatal(1,"missed conditional SWAP");
                if(dut.block_index==35 && dut.inverse!==1)
                    $fatal(1,"missed inverse dock");
            end
            if(meter_ready) meters=meters+1;
            pulse();
            if(dut.control_bad!==expected_bad)
                $fatal(1,"test %0d expected bad mask %b, got %b at clock %0d",
                       scenario,expected_bad,dut.control_bad,cycles);
            cycles=cycles+1;
        end
    endtask

    task automatic finish_job;
        begin
            while(dut.state!==dut.STOP) compare_step();
            compare_step();
            if(released!==1 || fault!==0 || exhausted!==0 || aborted!==0 ||
               blocks!=71 || meters!=33 || (scenario && limit!=cycles))
                $fatal(1,"wrong completion, test %0d blocks %0d meters %0d",scenario,blocks,meters);
            limit=cycles;
        end
    endtask

    task automatic fail_closed;
        begin
            #1;
            if(fault!==1 || seam_inhibit!==1 ||
               {layer_start,row_ready,meter_ready,source_ready,released,
                dut.decoder.accept,dut.decoder.enter,dut.decoder.leave,dut.decoder.settle}!==9'b0)
                $fatal(1,"unsafe output without quorum, test %0d",scenario);
        end
    endtask

    integer address;
    reg [135:0] prior_row;
    initial begin
        scenario=0;
        restart();
        finish_job();

        // Write a single wrong bit after successful CRC verification.
        // Replica 2 now skips the SWAP in *both* attempts. The real
        // machine must complete the entire golden sequence unchanged.
        scenario=1;
        restart();
        dut.replica[2].engine.control.words[1][10]=1;
        while(!(dut.begin_block && dut.block_index==1)) compare_step();
        #1;
        if(dut.replica[2].engine.route!==0 || dut.route!==28)
            $fatal(1,"instruction upset did not alter candidate route");
        expected_bad=3'b100;
        finish_job();

        for(scenario=2;scenario<=5;scenario=scenario+1) begin
            restart();
            while(!(dut.begin_block && dut.block_index==1)) compare_step();
            case(scenario)
                2: begin
                    dut.replica[0].engine.control.pc=0;
                    expected_bad=1;
                end
                3: begin
                    dut.replica[1].engine.control.regs[2]=0;
                    expected_bad=2;
                end
                4: begin
                    dut.replica[2].engine.control.bindings[1][0]=1;
                    expected_bad=4;
                end
                5: begin
                    dut.replica[0].engine.frames.data_frame[4]=1;
                    expected_bad=1;
                end
            endcase
            repeat(4) compare_step();
        end

        scenario=6;
        restart();
        compare_step();
        if(layer_start!==1) $fatal(1,"missing INIT");
        address=dut.replica[1].engine.layers.rom[0][9:0];
        prior_row=dut.replica[1].engine.layers.rom[address];
        dut.replica[1].engine.layers.rom[address]=prior_row ^ 136'h20;
        expected_bad=2;
        compare_step();
        dut.replica[1].engine.layers.rom[address]=prior_row;
        repeat(3) compare_step();

        scenario=7;
        restart();
        dut.replica[2].engine.control.done=1;
        expected_bad=4;
        repeat(3) compare_step();

        scenario=8;
        restart();
        while(!row_ready) compare_step();
        dut.replica[0].engine.now[0]=1;
        expected_bad=1;
        repeat(3) compare_step();

        // One transient on the command bus is masked. Once it disappears
        // its replica remains isolated. A different link then disagrees
        // during OPEN. Without isolation the first and third would agree.
        scenario=9;
        restart();
        compare_step();
        force dut.replica[1].engine.ops=96'hffff;
        expected_bad=2;
        compare_step();
        release dut.replica[1].engine.ops;
        #1;
        if(dut.decoder.enter!==1) $fatal(1,"missing preparation");
        force dut.replica[0].engine.ops=96'hffff;
        fail_closed();
        pulse();
        release dut.replica[0].engine.ops;
        repeat(3) begin
            fail_closed();
            if(dut.control_lost!==1) $fatal(1,"lost quorum was not sticky");
            pulse();
        end

        // Two distinct one-bit faults have a bitwise majority for the
        // original command, but no two complete commands agree.
        scenario=10;
        restart();
        compare_step();
        if(layer_start!==1) $fatal(1,"missing command");
        force dut.replica[0].engine.ops[0]=1;
        force dut.replica[2].engine.ops[1]=1;
        fail_closed();
        pulse();
        release dut.replica[0].engine.ops[0];
        release dut.replica[2].engine.ops[1];
        fail_closed();

        // Each endpoint sees an agreeing pair but not the *same* pair.
        // Their voted words would even match. The interlock must stop.
        scenario=11;
        restart();
        compare_step();
        force dut.replica[0].external_rail='0;
        force dut.replica[2].decoder_rail='0;
        #1;
        if(dut.external_pairs!==3'b100 || dut.decoder_pairs!==3'b001)
            $fatal(1,"link upsets did not reach independent voters");
        fail_closed();
        pulse();
        release dut.replica[0].external_rail;
        release dut.replica[2].decoder_rail;
        fail_closed();

        // A broken link on just one end degrades the whole replica.
        // The healthy link from that same engine cannot later outvote
        // either of the remaining two.
        scenario=12;
        restart();
        compare_step();
        force dut.replica[0].decoder_rail='x;
        expected_bad=1;
        #1;
        if(seam_excluded!==1) $fatal(1,"missing immediate seam exclusion");
        compare_step();
        release dut.replica[0].decoder_rail;
        #1;
        if(seam_excluded!==1) $fatal(1,"lost seam exclusion");
        compare_step();
        force dut.replica[1].external_rail='0;
        fail_closed();
        pulse();
        release dut.replica[1].external_rail;
        fail_closed();

        // Flip the first T packet's correction just before it determines
        // the next conditional S or DUMP. Inspect the issued layer too.
        scenario=13;
        restart();
        while(!meter_ready) compare_step();
        if(dut.block_index!==2 || dut.value!==0) $fatal(1,"missing T");
        dut.replica[1].engine.factory_packet[10]=1;
        #1;
        if(dut.replica[1].engine.value!==1 || dut.value!==0)
            $fatal(1,"T correction upset did not change one candidate");
        expected_bad=2;
        repeat(4) compare_step();
        // A flipped trailing MX report on D0 at local doubled site
        // (0,2) occurs in both C and E. The second event is acquired in
        // bank 1 while bank 0 is still working. A held FIFO input must
        // not lose or duplicate the pending sign.
        scenario=14;
        restart();
        while(!row_ready) pulse();
        row_count=15; row_valid=1; pulse();
        row_count=1;
        reports[14*64+7*8+1]=1;
        #1;
        if(now!==15 || !dut.decoder.accept ||
           dut.comparison!==(1568'd1<<((14*2+1)*28)))
            $fatal(1,"missing first half of physical report");
        pulse();
        reports=0;
        #1;
        if(now!==16 || !dut.decoder.accept || !dut.busy || !dut.pin_pending ||
           dut.comparison!==(1568'd1<<((15*2+1)*28)))
            $fatal(1,"bad carry through pitch crossing");
        pulse(); row_valid=0;
        if(dut.pin_pending || dut.decoder.fill!=1)
            $fatal(1,"second half of report did not enter FIFO exactly once");
        repeat(80) pulse();
        if(now!==17 || dut.busy || dut.decoder.offset!==1 || fault ||
           dut.control_lost || dut.control_bad!==0)
            $fatal(1,"bad drain after physical report");
        // Lost endpoint acknowledgement suppresses both sides on the
        // same edge. Restoring it does not revive a damaged command.
        for(scenario=15;scenario<=17;scenario=scenario+1) begin
            restart();
            if(scenario==15) begin
                while(!layer_start) compare_step();
                seam_ready=0;
            end else if(scenario==16) begin
                while(dut.state!=dut.CLOSE) compare_step();
                seam_ready=0;
            end else begin
                while(!row_ready) compare_step();
                seam_fault=1;
            end
            #1;
            if(!fault || layer_start || dut.decoder.leave || row_ready || released)
                $fatal(1,"ignored seam failure, test %0d",scenario);
            pulse();
            seam_ready=1; seam_fault=0;
            fail_closed();
        end
        // H4 followed by X4 and Z0..3 readout. Zero logical meters
        // leave a Z4 X4 byproduct, hence a corrected result of 16.
        // Corrupt the last H meter and a captured read bit separately.
        for(scenario=20;scenario<=21;scenario=scenario+1) begin
            restart();
            while(dut.state!=dut.STOP) begin
                if(fault || cycles>2048 || (!released && (read_valid || read_bits!=0)))
                    $fatal(1,"terminal handoff failed at %0d",cycles);
                if(dut.state==dut.RETIRE) begin
                    if(scenario==20 && dut.block_index==36)
                        dut.replica[1].engine.h_record[0]=1;
                    if(scenario==21 && dut.block_index==42)
                        dut.replica[1].engine.read_low[0]=1;
                end
                row_valid=row_ready && !dut.busy;
                row_count=row_valid ? dut.remaining : 1;
                pulse();
                cycles=cycles+1;
            end
            if(read_valid!==1 || read_bits!==16 || dut.control_bad!==2 || fault)
                $fatal(1,"incorrect terminal vote in scenario %0d",scenario);
        end
        // Raw MZ3=1 must select a Z read on D4, then enable X2.
        // Flip B's saved m0 just before both physical and frame uses.
        scenario=22;
        restart();
        while(dut.state!=dut.STOP) begin
            if(fault || cycles>2048) $fatal(1,"mid-circuit handoff failed");
            raw=(dut.req==0 && meter_ready) ? 1 : 0;
            if(dut.begin_block && dut.req==1) begin
                if(dut.mid!==1) $fatal(1,"first MR did not latch");
                dut.replica[1].engine.control.mid[0]=0;
                #1;
                if(!dut.replica[1].engine.route[3] || dut.route[3])
                    $fatal(1,"fault failed to change proposed basis");
            end
            if(dut.req==1 && layer_start && kind==2) begin
                if(ops[11:10]!==0) $fatal(1,"wrong conditional measurement");
                meters=meters+1;
            end
            row_valid=row_ready && !dut.busy;
            row_count=row_valid ? dut.remaining : 1;
            pulse();
            cycles=cycles+1;
        end
        if(read_valid!==1 || read_bits!==4 || dut.control_bad!==2 ||
                meters!=1 || fault || dut.mid!==1)
            $fatal(1,"failed mid-register vote");
        $display("resident control verified over %0d clocks",limit);
        $finish;
    end
endmodule
