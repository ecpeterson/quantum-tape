// Physical sector memory ports. One immutable image mapped for simulation.
// Read both banks by absolute word address. No shot-specific writes.
module walk_pair_static_store #(parameter integer HOME=0)(
    input wire clk,
    input wire [31:0] addr_a,addr_b,
    input wire [19:0] slot_addr,
    output reg [127:0] data_a,data_b,
    output reg [15:0] detector
);
    reg [15:0] wires [0:1048575];
    string path;
    initial begin
        if(!$value$plusargs("WIRES=%s",path)) $fatal(1,"missing detector ROM");
        $readmemh($sformatf("%s/sector%0d.hex",path,HOME),wires);
    end
    always @(posedge clk) detector<=wires[slot_addr];
    `include "walk_pair_grid_memory.svh"
endmodule

module walk_pair_stream_tb #(parameter integer SHARED=0);
    reg clk=0,rst=1,din=0,sensor_valid=0,meter_valid=0;
    reg [15:0] sensor;
    reg [3:0] meter=0;
    reg [1:0] limit,policy;
    reg [7:0] header;
    reg [3:0] meters [0:63];
    wire sense;
    reg [255:0] sample_bits [0:15];
    integer total=0,used=0,j,k,s,slotno=0,rows=0;
    integer seen=0,extra=0,last_seal=0,pause_every=0;
    reg [15:0] peak=0,box_peak=0;
    integer run_cycles[0:3],box_cycles=0;
    `ifdef VERILATOR
    import "DPI-C" function int grid_open(input string name);
    `endif
    wire need_meter,fault,done,exhausted,park_t,head_valid,check_valid,select_valid;
    wire branch,install,compare;
    wire [3:0] checks;
    wire [9:0] out_frame,physical_frame;
    integer acquired,acquire_clock,local_xor,prior,decided,decision_clock;
    wire [6:0] step;
    wire [5:0] lap;
    wire [27:0] xx,zz,prep_x,prep_z,read_x,read_z;
    wire [1:0] launch_y,load_y;
    wire [97:0] taps,fresh;
    wire [15:0] t,pending;
    wire [172:0] pins={park_t,load_y,launch_y,read_z,read_x,prep_z,prep_x,zz,xx};
    reg [172:0] previous;
    integer delay=-1,cycles=0,n,i,fd;
    reg relay_edge,live;
    reg [111:0] host;
    reg [271:0] script;
    integer script_bytes;
    reg [3:0] issued_pc,before_bits;
    reg [15:0] issued_word;
    reg issued_pred;
    string rom,path;
    reg gate_ready=0;
    reg [15:0] read_bits;
    integer probe_beat=0;
    wire [1:0] gate_valid;
    wire [447:0] gate_words;
    wire [2:0] gate_layer;
    wire layer_end,scoring;
    reg [1023:0] raw_row [0:3];
    integer lane,op,word_idx,nword,m,started;
    integer count[0:1],bundles[0:1],reads[0:1];
    reg [31:0] fingerprint[0:1],hash;
    wire [39:0] probes;
    walk_pair_stream #(.SHARED(SHARED)) dut(.*);
    if(SHARED) assign probes=dut.sequencer.front.sizes;
    else assign probes=0;

    // +TRACE_BOXES passively samples the three nested state machines on
    // the same pre-edge as W and Q. All fields are unsigned decimal.
    // Z <event> <comparison> <clock since SEAL> ...; positions/keys are
    // packed {t,x,y} in bins. Only proposal keys carry the t,y bias.
    // A solver WIN may recur in later windows. Only an owned REPORT with
    // no older member reaches W and charges the packet accumulator.
    `define PAIR_GRID dut.boxes.hierarchy
    `define PAIR_BFS dut.boxes.hierarchy.solver
    reg trace_boxes;
    reg [11:0] parent [0:4095];
    reg [11:0] old_tail;
    task trace_hierarchy;
        integer j,dt;
        reg [47:0] winner;
        begin
            dt=cycles-last_seal;
            if(dut.boxes.state==dut.boxes.REPORT)
                $display("Z REPORT %0d %0d %0d %0d %0d %0d",t,dt,
                    dut.radius,dut.key,dut.boxes.owned,dut.boxes.older);
            if(dut.boxes.state==dut.boxes.SOLVE) begin
                if(`PAIR_GRID.state==`PAIR_GRID.BEGIN_JOB) begin
                    $write("Z JOB %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d",t,dt,
                        `PAIR_GRID.radius,dut.boxes.cut,dut.boxes.frontier,dut.boxes.stop_at,
                        `PAIR_GRID.vertices,`PAIR_GRID.arcs,`PAIR_GRID.owners,`PAIR_GRID.count);
                    for(j=0;j<`PAIR_GRID.count;j=j+1) $write(" %0d",`PAIR_GRID.ids[j]);
                    $display("");
                end
                if(`PAIR_GRID.state==`PAIR_GRID.RUN) begin
                    // An accepted enqueue advances the tail on an EDGE
                    // clock and leaves the source at the queue head. This
                    // shadow RAM attaches that source to the eventual pop.
                    if(`PAIR_BFS.state==`PAIR_BFS.EDGE && `PAIR_BFS.tail!=old_tail)
                        parent[old_tail]=`PAIR_BFS.u;
                    old_tail=`PAIR_BFS.tail;
                    case(`PAIR_BFS.state)
                        `PAIR_BFS.CELL:
                            $display("Z CELL %0d %0d %0d %0d %0d",t,dt,
                                `PAIR_BFS.scale,`PAIR_BFS.slot,
                                `PAIR_BFS.origin(`PAIR_BFS.pos[`PAIR_BFS.original[`PAIR_BFS.slot]],`PAIR_BFS.scale));
                        `PAIR_BFS.NEXT_CELL:
                            $display("Z ROOT %0d %0d %0d %0d %0d",t,dt,
                                `PAIR_BFS.slot,`PAIR_BFS.minimum,`PAIR_BFS.value);
                        `PAIR_BFS.COVER:
                            $display("Z TRY %0d %0d %0d %0d %0d %0d %0d",t,dt,
                                `PAIR_BFS.slot,`PAIR_BFS.offset,`PAIR_BFS.center,
                                `PAIR_BFS.covered,|(`PAIR_BFS.covered & (`PAIR_BFS.anchor-1'b1)));
                        `PAIR_BFS.POP: if(`PAIR_BFS.visit)
                            $display("Z VIS %0d %0d %0d %0d %0d %0d %0d %0d",t,dt,
                                `PAIR_BFS.second,`PAIR_BFS.u,`PAIR_BFS.pos[`PAIR_BFS.u],
                                `PAIR_BFS.head==0 ? 12'd0 : parent[`PAIR_BFS.head],
                                `PAIR_BFS.path,`PAIR_BFS.match & `PAIR_BFS.group_mask);
                        `PAIR_BFS.EDGE: if(`PAIR_BFS.arc!=`PAIR_BFS.row_z[`PAIR_BFS.u] &&
                                         `PAIR_BFS.v==0 && !`PAIR_BFS.second &&
                                         (!`PAIR_BFS.sink || `PAIR_BFS.u<`PAIR_BFS.sink))
                            $display("Z EXIT %0d %0d %0d %0d",t,dt,
                                `PAIR_BFS.u,`PAIR_BFS.weight[`PAIR_BFS.arc]);
                        `PAIR_BFS.FINISH:
                            $display("Z END %0d %0d %0d %0d %0d %0d %0d %0d",t,dt,
                                `PAIR_BFS.second,`PAIR_BFS.odd,`PAIR_BFS.sink,
                                `PAIR_BFS.minimum,`PAIR_BFS.need,`PAIR_BFS.value);
                        `PAIR_BFS.OFFER:
                            $display("Z OFFER %0d %0d %0d %0d %0d",t,dt,
                                `PAIR_BFS.group_mask,`PAIR_BFS.arb.engine.better & `PAIR_BFS.group_mask,
                                `PAIR_BFS.arb.engine.accepted);
                        `PAIR_BFS.RETIRE: if(|`PAIR_BFS.retire) begin
                            winner=0;
                            for(j=0;j<8;j=j+1)
                                if(`PAIR_BFS.selected[j]) winner=`PAIR_BFS.chosen[48*j+:48];
                            $display("Z VOTE %0d %0d %0d %0d %0d",t,dt,
                                `PAIR_BFS.retire,`PAIR_BFS.erase,winner);
                        end
                        `PAIR_BFS.COMMIT:
                            $display("Z WIN %0d %0d %0d %0d %0d",t,dt,
                                `PAIR_BFS.center,`PAIR_BFS.group_mask,`PAIR_BFS.value);
                        default: ;
                    endcase
                end
            end
        end
    endtask
    `undef PAIR_GRID
    `undef PAIR_BFS

    // The quantum peripheral receives only the accepted pin bundles.
    // Supply bits strictly in measurement order. Never use detector IDs
    // or the internal readout counter to select the results.
    task peripheral;
        begin
            gate_ready=pause_every==0 || cycles%pause_every!=0;
            if(dut.state==24) begin
                if(rows!=t) $fatal(1,"wrong raw time");
                rows=rows+1;
                started=cycles;
                for(lane=0;lane<4;lane=lane+1)
                    if($fscanf(fd,"%h",raw_row[lane])!=1) $fatal(1,"short raw row %0d",t);
                if(!dut.terminal && (|raw_row[0] || |raw_row[1]))
                    $fatal(1,"unexpected internal probe %0d",t);
                for(lane=0;lane<2;lane=lane+1) begin
                    count[lane]=0; fingerprint[lane]=0; reads[lane]=0; bundles[lane]=0;
                end
            end
            read_bits=0;
            if(scoring && gate_ready) begin
                if(probe_beat>=64) $fatal(1,"probe overrun");
                read_bits={raw_row[1][probe_beat*8+:8],raw_row[0][probe_beat*8+:8]};
                probe_beat=probe_beat+1;
            end
            if(gate_ready) for(lane=0;lane<2;lane=lane+1) if(gate_valid[lane]) begin
                bundles[lane]=bundles[lane]+1;
                nword=0;
                for(m=0;m<8;m=m+1) begin
                    op=gate_words[224*lane+28*m+24+:4];
                    if(op!=0) nword=nword+1;
                    if(op==5 || op==6) begin
                        word_idx=probes[(lane+2)*10+:10]+reads[lane];
                        if(word_idx>=1024) $fatal(1,"readout overrun");
                        read_bits[8*lane+m]=raw_row[lane+2][word_idx];
                        reads[lane]=reads[lane]+1;
                    end
                end
                count[lane]=count[lane]+nword;
                hash={fingerprint[lane][26:0],fingerprint[lane][31:27]}^gate_layer^(nword<<4);
                for(m=0;m<7;m=m+1) hash=hash^gate_words[224*lane+m*32+:32];
                fingerprint[lane]=hash;
                if(layer_end && gate_layer==5)
                    $display("G %0d %0d %0d %0d %0d %h %0d",t,lane,bundles[lane],count[lane],
                        reads[lane],fingerprint[lane],cycles-started+1);
            end
        end
    endtask
    task tick;
        begin
            #1;
            if(!rst) begin
                if(fault!==0 || cycles>700000000)
                    $fatal(1,"machine error t=%0d state=%0d grid=%b site=%b filter=%b box=%b front=%b stencil=%b",t,dut.state,dut.grid_error,dut.wire_error,dut.f_error,dut.h_error,dut.front_error,dut.stencil_error);
                if(SHARED && (need_meter || meter_valid || sense)) $fatal(1,"external tap");
                if(dut.issue_lap) begin
                    issued_pc=dut.program_pc;
                    issued_word=dut.program_word;
                    before_bits=dut.local_bits;
                    issued_pred=dut.execute;
                end
                if(SHARED && dut.state==24 && !dut.terminal && step==0 && lap<36)
                    $display("K %0d %0d %0d %0d %0d %0d %0d",t,lap,issued_pc,issued_word,
                             before_bits,issued_pred,dut.local_bits);
                if(SHARED && (head_valid || check_valid || select_valid)) begin
                    decided=t; decision_clock=cycles;
                end
                if(SHARED && dut.state==3 && step==0 && dut.plan_valid)
                    $display("U %0d %0d %0d %0d",decided,t,dut.plan_owner,cycles-decision_clock);
                if(dut.acquire) begin
                    acquired=t; acquire_clock=cycles; local_xor=dut.bare; prior=dut.carry;
                end
                if(SHARED && dut.state==17)
                    $display("O %0d %0d %0d %0d %0d %0d",acquired,t,local_xor,prior,
                             dut.saved_meter,cycles-acquire_clock);
                if(SHARED && compare && step==111)
                    $display("A %0d %0d %0d",t,dut.measured_packets[13:0],dut.measured_packets[27:14]);
                if(dut.valid) $display("B %0d %0d %0d %0d %0d %0d",t,dut.beat,
                                      dut.packet,dut.compute,dut.raw,dut.early);
                if(head_valid || select_valid) begin
                    $display("J %0d %0d",t,select_valid ? install : branch);
                    delay=0;
                end
                if(check_valid) $display("C %0d %0d",t,checks);
                if(live && (check_valid || head_valid || select_valid)) $fflush();
                if(compare) begin
                    if(step==0) $display("L %0d %0d",t,lap);
                    if(step==0 || previous!==pins) $display("P %0d %h",t,pins);
                    previous=pins;
                end
                if(dut.state==11) begin
                    last_seal=cycles;
                    box_cycles=0;
                    for(s=0;s<4;s=s+1) run_cycles[s]=0;
                end
                if(dut.state==15) begin
                    box_cycles=box_cycles+1;
                    if(trace_boxes) trace_hierarchy();
                end
                for(s=0;s<4;s=s+1) begin
                    if(dut.state==8 && dut.active[s]) seen=seen+1;
                    if(dut.state==9 && dut.to_left[s]) extra=extra+1;
                    if(dut.state==10 && dut.to_right[s]) extra=extra+1;
                    if(dut.state==12 && !dut.finished[s]) run_cycles[s]=run_cycles[s]+1;
                    if(dut.occupancy[s]>peak) peak=dut.occupancy[s];
                    if(dut.report_valid[s])
                        $display("H %0d %0d %h %h",t,s,dut.report_id[s],dut.report_pos[s]);
                    if(dut.kind[s]!=0)
                        $display("E %0d %0d %0d %h %h %h",t,s,dut.kind[s],dut.members[s],dut.fa[s],dut.fb[s]);
                end
                if(dut.h_occupancy>box_peak) box_peak=dut.h_occupancy;
                if(dut.h_win)
                    $display("W %0d %0d %h %h %h %h",t,dut.radius,dut.key,dut.h_members,dut.owners,dut.masks);
                if(dut.state==16 && dut.remaining==0)
                    $display("Q %0d %0d %0d %0d %0d %0d %0d",t,cycles-last_seal,
                        run_cycles[0],run_cycles[1],run_cycles[2],run_cycles[3],box_cycles);
                if((compare || done || (dut.state==16 && dut.terminal && dut.remaining==0)))
                    $display("R %0d %0d %0d %0d %0d %0d",t,
                        dut.occupancy[0],dut.occupancy[1],dut.occupancy[2],dut.occupancy[3],dut.h_occupancy);
            end
            relay_edge=dut.stations.relay_tick;
            clk=1; #1; clk=0; #1;
            if(delay>=0 && relay_edge) begin
                if(delay%4==3) $display("T %0d %0d %h %h",t-1,delay,fresh,taps&fresh);
                delay=delay==55 ? -1 : delay+1;
            end
            cycles=cycles+1;
        end
    endtask
    initial begin
        if((!SHARED && !$value$plusargs("GRID_ROM=%s",rom)) || !$value$plusargs("INPUT=%s",path))
            $fatal(1,"missing image or log");
`ifdef VERILATOR
        if(!SHARED && grid_open(rom)!=1) $fatal(1,"cannot map geometry");
`endif
        live=$test$plusargs("ONLINE");
        trace_boxes=$test$plusargs("TRACE_BOXES");
        fd=live ? 32'h80000000 : $fopen(path,"r");
        if(fd==0 || $fscanf(fd,"%h %d %d",host,limit,policy)!=3) $fatal(1,"bad stream");
        if(SHARED && ($fscanf(fd,"%d %h",script_bytes,script)!=2 ||
                     script_bytes<4 || script_bytes>34)) $fatal(1,"bad program length");
        if(!live && !SHARED)
            if($fscanf(fd,"%d",total)!=1 || total>64) $fatal(1,"bad meter count");
        for(i=0;i<total;i=i+1)
            if($fscanf(fd,"%h",meters[i])!=1) $fatal(1,"missing tap");
        if(!$value$plusargs("GAP=%d",pause_every)) pause_every=0;
        tick(); rst=0;
        header={limit,policy,~limit,~policy};
        if($test$plusargs("FLIP_HEADER")) header[0]=~header[0];
        for(i=7;i>=0;i=i-1) begin din=header[i]; tick(); end
        if(SHARED) begin
            for(i=script_bytes*8-1;i>=0;i=i-1) begin din=script[i]; tick(); end
            if(!dut.program_ready || fault) $fatal(1,"invalid program");
        end
        for(i=111;i>=0;i=i-1) begin din=host[i]; tick(); end
        din=0;
        while(!done) begin
            #1;
            if(SHARED && dut.state==24 && t==336 && $test$plusargs("FIRST_ARM")) begin
                $display("ARM %0d",dut.templates[dut.current_f]);
                $finish(0);
            end else if(SHARED) peripheral();
            if(!SHARED && need_meter) begin
                if(live) begin
                    if($fscanf(fd,"%h",meter)!=1) $fatal(1,"missing live tap");
                end else begin
                    if(used>=total) $fatal(1,"meter overrun");
                    meter=meters[used]; used=used+1;
                end
                meter_valid=1;
            end
            if(sense && (pause_every==0 || cycles%pause_every!=0)) begin
                if(slotno==0) begin
                    if(rows!=t) $fatal(1,"wrong sensor time");
                    rows=rows+1;
                    for(i=0;i<16;i=i+1)
                        if($fscanf(fd,"%h",sample_bits[i])!=1) $fatal(1,"short row t=%0d",t);
                end
                for(j=0;j<4;j=j+1)
                    for(k=0;k<4;k=k+1)
                        sensor[4*j+k]=sample_bits[4*k+j][slotno];
                sensor_valid=1;
                slotno=(slotno+1)%256;
            end
            tick(); meter_valid=0; sensor_valid=0;
        end
        if(fault!==0 || used!=total || slotno!=0 || rows!=t+1 || (SHARED && probe_beat!=64))
            $fatal(1,"bad stream end");
        if(!live) begin
            if($fscanf(fd,"%h",meter)==1) $fatal(1,"extra sensor data");
            $fclose(fd);
        end
        for(i=0;i<dut.blocks[0];i=i+1) $display("I %0d",dut.templates[i]);
        if(SHARED && !exhausted) $display("Y %0d %0d",dut.gauge,physical_frame);
        if(exhausted) $display("X %0d",t);
        else $display("F %h",out_frame);
        $display("D %0d %0d %0d %0d %0d %0d %0d",t,pending,cycles,seen,extra,peak,box_peak);
        $finish(0);
    end
endmodule
