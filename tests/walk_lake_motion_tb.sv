// Uncompressed acquisition, including holds at stationary boundaries.
// The reference calendar uses absolute cuts and immutable slot masks.
module walk_lake_motion_tb #(parameter integer D=7);
    localparam integer P=2*(D+1),G=$clog2(P),H=328;
    reg clk=0,rst=1,step=0,inhibit=0;
    reg [308:0] layers=0;
    reg [2:0] excluded=0;
    wire [2:0] isolated,bank;
    wire fault,ready,opening,split,guard,guard_last,st_valid;
    wire [G-1:0] phase,st_phase,st_tick;
    wire [G:0] max_span;
    wire [1:0] st_kind;
    wire [4:0] st_addr;
    wire [27:0] live,zz,xx,init_x,init_z,read_x,read_z;
    walk_lake_motion #(.D(D),.SLOT(H)) dut(.*);

`ifdef WALK_LAKE_FAST
    localparam integer LEAD=P;
`else
    localparam integer LEAD=H;
`endif
    integer t;
    task automatic pulse;
        begin #1 clk=1; #1 clk=0; #1; end
    endtask
    function automatic integer lab(input integer slot,cut);
        lab=7*(slot/7)+(slot%7+cut/P)%7;
    endfunction
    function automatic [27:0] moved(input [27:0] mask);
        integer i;
        begin
            moved=0;
            for(i=0;i<28;i=i+1) moved[lab(i,t)]=mask[i];
        end
    endfunction
    function automatic [11:0] op(input integer a,basis,reuse);
        op={basis[1:0],reuse[4:0],a[4:0]};
    endfunction

    localparam [27:0] DATA=28'h007c000;
    task automatic restart;
        begin
            rst=1; step=0; t=0; layers=0; pulse(); rst=0; #1;
            if(!ready || fault || live!==DATA || bank!==0 || phase!==0)
                $fatal(1,"missing initial data");
        end
    endtask
    task automatic launch(input [1:0] kind,input [3:0] count,input [95:0] ops);
        begin
            if(!ready) $fatal(1,"stalled command at t=%0d",t);
            step=0; layers={3{1'b1,kind,count,ops}};
            pulse(); layers=0;
            if(ready) $fatal(1,"missing busy at t=%0d",t);
        end
    endtask
    task automatic walk(input integer n);
        integer i;
        begin
            for(i=0;i<n;i=i+1) begin
                if(fault || bank!==t/P%7 || phase!==t%P ||
                   max_span==0 || max_span>P-t%P)
                    $fatal(1,"invalid motion at %0d",t);
                step=1; pulse(); t=t+1;
            end
            step=0;
        end
    endtask
    task automatic stop_check;
        begin
            #1;
            if(fault!==1 || |{live,read_x,read_z,init_x,init_z,st_valid,zz,xx,ready})
                $fatal(1,"invalid motion remained enabled");
        end
    endtask
    task automatic station_check(input integer kind,slot,cut,n,input [27:0] expected);
        integer i;
        begin
            for(i=0;i<n;i=i+1) begin
                // A held row must not advance any stationary address.
                pulse();
                if(!st_valid || st_kind!==kind || st_addr!==lab(slot,cut) ||
                    st_phase!==cut%P || st_tick!==i || max_span!==1 ||
                    live!==moved(expected) || |{init_x,init_z,read_x,read_z})
                    $fatal(1,"bad stationary command at %0d",t);
                walk(1);
            end
            if(st_valid) $fatal(1,"stationary overrun");
        end
    endtask

    localparam [27:0] PLUS=DATA|(1<<6)|(1<<8)|(1<<25);
    localparam [27:0] BOTH=(1<<16)|(1<<17);
`ifdef WALK_LAKE_FAST
    // A paired read finishes one full slot after the split, even though
    // the controller moves from the join to the read issue halfway along.
    // Check absolute ages separately from the receiver's remaining count.
    task automatic joint(input integer held,settle,input [27:0] z,x);
        begin
            if(!opening || !(|{z,x}) || zz!==moved(z) || xx!==moved(x) || max_span!=1)
                $fatal(1,"bad opening at %0d",t);
            walk(held-1);
            pulse(); // hold at the physical split
            if(!split || guard || zz!==moved(z) || xx!==moved(x) || max_span!=1)
                $fatal(1,"bad split at %0d",t);
            walk(1);
            if(!guard || |{zz,xx,guard_last,ready}) $fatal(1,"bad guard start at %0d",t);
            walk(settle-1);
            pulse();
            if(!guard_last || !guard || ready || max_span!=1) $fatal(1,"bad guard at %0d",t);
            walk(1);
            if(!ready || guard || fault) $fatal(1,"bad release at %0d",t);
        end
    endtask
    localparam [27:0] PAIR_F=(1<<1)|(1<<2)|(1<<8)|(1<<9);
    localparam [27:0] READ_F=(1<<2)|(1<<8);
    wire compact_full;
    // The top bit is the eighth operation's basis in this read.
    walk_lake_timing full(.kind(2'd2),.count(4'd8),.ops({1'b1,95'd0}),.compact(compact_full));
`endif
    integer cut;
    initial begin
        restart();
        walk(2);
        // T at F6. W1 and V4 are born on the same cut.
        launch(0,3,{op(6,2,0),op(8,1,0),op(25,0,0)});
        cut=t+LEAD; walk(LEAD-D-1);
        station_check(0,6,cut,D+1,DATA);
        if(init_x!==moved(1<<8) || init_z!==moved(1<<25) ||
            live!==moved(PLUS) || max_span!==1) $fatal(1,"T output cut");
        walk(H);
        // Read D2 in X and D3 in Y. Both become Z+ only after
        // the stationary reader frees the two footprints.
        launch(2,2,{op(16,1,1),op(17,3,1)});
        cut=t+H; walk(H-1);
        if(read_x!==moved(1<<16) || read_z!==0 || st_valid || max_span!==1)
            $fatal(1,"X read at the Y boundary");
        walk(1);
        station_check(2,17,cut,P,PLUS & ~BOTH);
        if(init_z!==moved(BOTH) || live!==moved(PLUS) || max_span!==1)
            $fatal(1,"MY reinitialization");
        walk(H);
        // Pure X recycling skips the reader pitch.
        launch(2,1,op(16,1,1));
        walk(H-1);
        if(read_x!==moved(1<<16) || st_valid) $fatal(1,"MX read");
        walk(1);
        if(init_z!==moved(1<<16) || live!==moved(PLUS))
            $fatal(1,"MX replacement delayed");
        walk(H);
        // Ordinary Z retirement, then Y preparation at the same slot.
        launch(2,1,op(8,0,0)); walk(H-1);
        if(read_z!==moved(1<<8)) $fatal(1,"MZ read");
        walk(1);
        if(live!==moved(PLUS & ~(1<<8)) || |init_z) $fatal(1,"MZ retained");
        walk(H);
        launch(0,1,op(8,3,0));
        cut=t+LEAD; walk(LEAD-P);
        station_check(1,8,cut,P,PLUS & ~(1<<8));
        if(live!==moved(PLUS) || |{init_x,init_z}) $fatal(1,"Y output");
        walk(H);
        // Isolate a damaged physical occupancy register and verify
        // the common-pair interlock against a different seam upset.
        dut.replica[1].track.present=0; #1;
        if(fault || live!==moved(PLUS) || isolated!==2)
            $fatal(1,"lost majority of live data");
        pulse();
        dut.seams.replica[0].track.phase=phase^1'b1;
        stop_check(); pulse(); stop_check();

`ifdef WALK_LAKE_FAST
        if(compact_full!==0) $fatal(1,"eighth operation interpreted as timing metadata");
        restart(); walk(2);
        launch(0,4,{op(9,1,0),op(8,0,0),op(2,1,0),op(1,0,0)}); walk(H);
        launch(1,2,{1'b1,71'd0,op(8,0,9),op(1,0,2)});
        // The guard width participates in the same vote as the cut.
        dut.seams.replica[0].track.short_guard=0;
        #1;
        if(isolated!==1 || fault) $fatal(1,"guard timing disagreement escaped vote");
        joint(H,H/2,(1<<8)|(1<<1),0);
        launch(2,2,{1'b1,71'd0,op(8,1,0),op(2,1,0)}); walk(H/2-1);
        if(read_x!==moved(READ_F) || live!==moved(DATA|PAIR_F) || max_span!==1)
            $fatal(1,"folded read cut at %0d",t);
        walk(1);
        if(live!==moved(DATA|(PAIR_F&~READ_F)) || |read_x) $fatal(1,"stale folded data");
        walk(H);
        if(!ready) $fatal(1,"folded read shortened retirement");

        // Unmarked joins only get a shorter guard in the opt-in profile.
        restart(); launch(1,1,op(14,0,15));
`ifdef WALK_LAKE_SHORT_SPLIT
        joint(H,H/2,1<<14,0);
`else
        joint(H,H,1<<14,0);
`endif
        // The W5-D5 port is exempt even if a spare high bit is set.
        launch(0,2,{op(19,0,0),op(12,0,0)}); walk(H);
        launch(1,1,{1'b1,83'd0,op(12,1,19)});
        joint(P,H,0,1<<12);
`endif
        restart(); launch(0,1,op(14,0,0)); stop_check();
        restart(); launch(2,1,op(0,1,0)); stop_check();
        restart(); launch(2,1,op(15,3,0)); stop_check();
        restart(); launch(0,1,op(20,2,0)); stop_check();
        restart(); launch(0,2,{op(0,2,0),op(5,3,0)}); stop_check();
        restart(); launch(1,1,op(18,0,19)); stop_check();
        $finish(0);
    end
endmodule
