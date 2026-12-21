// Reports flow in only when requested by the running resident controller.
// Decoder responses are sampled at comparison edges, never from a future row.
module bench;
    logic clk=0, ce=0, rst=1, din=0;
`ifdef WALK_SITE
    logic [1791:0] bits=0;
    logic [2:0] flip_row=0;
    wire [31:0] event_word;
    logic [415:0] received;
    integer transfers=0;
`else
    logic [506:0] bits=0;
`endif
    logic [41:0] correction=0;
    logic [2:0] correction_valid=0, t_correction=0, t_correction_valid=0, flip_lane=0;
    logic [97:0] flip=0;
    wire commit, fault, done, frame_done, dout, dispatch;
    wire [5:0] code, active, measured, retired;
    wire valid, event_valid;
    wire [7:0] step, measured_step;
    wire [575:0] events;
    wire [15:0] event_count;
    wire [13:0] raw, signs;
    wire [4:0] frame_x, frame_z;
    wire [3:0] checks;
    wire need_s, accept, disagree, start_j;
    wire [2:0] source_j, lane_fault;
    wire [97:0] tap_j, tap_valid, tx, tx_valid, site_use, site_join;
    // Optional boundary adapters. The source holds a single extended
    // start pulse. The host sees three samples of each held reply bit.
    logic coded=0, upset=0;
    wire start_vote, reply_vote;
    // Optional adapters continue to sample at four dock ticks per round.
    logic pin_clk=0;
    walk_serial_vote chip_rx (.clk(pin_clk),.rst(rst),.sample(din),.decoded(start_vote));
    walk_serial_vote host_rx (.clk(pin_clk),.rst(rst),.sample(dout ^ upset),.decoded(reply_vote));
    walk_early dut(.din(coded ? start_vote : din), .*);

    integer t, k, tick=-1, launches=0, uses=0;
    logic latch, early, stress;
    logic [13:0] word;
    logic [97:0] sent, enabled;
    logic [3:0] answer=0;
    task automatic reports;
        if(valid) begin
            $display("read %0d %0d",active,step); $fflush();
            if($fscanf(32'h80000000,"%h",bits)!=1) $fatal(1,"no reports");
        end else bits=0;
    endtask
`ifdef WALK_SITE
    // Word zero is sampled on the first edge AFTER the comparison.
    // Exercise complete word inversion, including both halves of word 12.
    task automatic beat(input integer phase);
        if (event_valid && phase>=1 && phase<=13) begin
            flip_row=stress ? 3'b010 : 0;
            #1;
            if ((^event_word)===1'bx) $fatal(1,"undriven detector link %d %d",t,phase);
            received[32*(phase-1)+:32]=event_word;
            transfers=transfers+1;
            if (phase==13)
                $display("event %0d %h",received[415:400],received[399:0]);
        end else flip_row=0;
    endtask
`endif
    initial begin
        stress=$test$plusargs("stress");
        coded=$test$plusargs("pins");
        #1 clk=1; pin_clk=1; #1 clk=0; pin_clk=0; #1 rst=0;
`ifdef WALK_SITE
`ifndef MAPPED
        // Constant failure of a complete aligner, on the same lane as
        // the bad +93 port. Do not force a shared measurement source.
        if ($test$plusargs("blind")) force dut.control.lanes[1].lane.meter_bits = '0;
`endif
`endif
        if(coded) begin
            din=1;
            repeat(2) begin #1 pin_clk=1; #1 pin_clk=0; end
        end
        for(t=0; t<37*112+4; t=t+1) begin
            ce=1;
            din=t==0 && !coded;  // coded case corrupts sample three
            t_correction_valid=0;
            flip_lane=0;
            if (t%112==7 && t>=224 && t<37*112) begin
                $display("decode %0d",retired); $fflush();
                if($fscanf(32'h80000000,"%h",word)!=1) $fatal(1,"no packet");
                correction={3{word}};
                correction_valid=7;
            end
            if(active==22 && step==93) begin
                $display("early %0d",t); $fflush();
                if($fscanf(32'h80000000,"%b",early)!=1) $fatal(1,"no early bit");
                t_correction={3{early}};
                t_correction_valid=7;
                if(stress) t_correction[1]=~early;
            end
            if(stress && active==22 && step==94) flip_lane=1;
`ifndef WALK_SITE
            reports();
`endif
            #1;
            if(step!==t%112) $fatal(1,"phase %d",t);
            if(start_j!==(active==22 && step==95)) $fatal(1,"launch %d",t);
            if(start_j) begin
                tick=0; launches=launches+1;
                $display("launch %0d %0d",t,source_j);
            end
            if(|site_use) begin
                if ((site_use & tap_valid)!==site_use) $fatal(1,"stale tap");
                $display("use %0d %h %h",t,site_use,site_join);
                uses=uses+1;
            end
            latch=commit;
            for(k=0; k<4; k=k+1) begin
                ce=k==0;
`ifdef WALK_SITE
                beat(k*4);
`endif
                flip=stress && tick>=0 && tick<3 ? 98'd2 : 0;
                upset=coded && t>=37*112 && k==1+t%3;
                // Only sample occupied links. An ABC lookup table can
                // emit X for an idle data input in four-state simulation.
                #1 sent=tx & tx_valid; enabled=tx_valid;
                if(coded && k==3 && t>=37*112) begin
                    if(reply_vote!==dout) $fatal(1,"pin data %d",t);
                    answer={answer[2:0],reply_vote};
                end
                if (tick<0 && |tx_valid) $fatal(1,"unexpected link activity");
                #1 clk=1; pin_clk=1; #1;
                if(fault!==0 || done!==(t>=36*112) || frame_done!==(t>=36*112+49))
                    $fatal(1,"control %d %d",t,k);
                if (tick>=0) begin
                    $display("tree %0d %h %h %h %h %h",tick,sent,enabled,flip,tap_j,tap_valid);
                    tick=tick==55 ? -1 : tick+1;
                end
                if(ce) begin
                    if(dispatch) $display("issue %0d %0d",t,code);
`ifndef WALK_SITE
                    if(event_valid) $display("event %0d %h",event_count,events);
`endif
                    if(latch) begin
                        $display("commit %0d %0d %0d %0d %0d %0d %0d %0d %0d",t,retired,
                                 raw,signs,frame_x,frame_z,need_s,checks,accept);
                        correction_valid=0;
                    end
                    if(t>=37*112) begin
                        if(!coded) answer={answer[2:0],dout};
                    end else if(dout!==0) $fatal(1,"early output");
                end
                #1 clk=0; pin_clk=0;
`ifdef WALK_SITE
                // The controller now requests the next row. It is loaded
                // on phase 1 and contributes no event before the next ce.
                if(ce) reports();
                ce=0;
                for(integer sub=1; sub<=3; sub=sub+1) begin
                    beat(k*4+sub);
                    #1 clk=1; #1 clk=0;
                end
`endif
            end
        end
        if (launches!=15 || uses!=105 || disagree!==stress) $fatal(1,"bad coverage");
`ifdef WALK_SITE
        if (transfers!==13*(3920+7*accept)) $fatal(1,"bad link coverage %d",transfers);
`endif
        $display("reply %b",answer);
        $finish;
    end
endmodule
