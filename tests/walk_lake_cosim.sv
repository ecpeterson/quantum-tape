// Interactive Icarus bench. Only the stimuli crossing the device boundary
// travel towards the DUT. The return path includes internal scoreboarding
// signals. One line per layer rather than one round trip per comparison.
module walk_lake_cosim #(parameter integer NF=8,NW=7,ND=9,NV=10,D=7, PHASE=0, DATA_PHASE=0, DEPTH=2, READER_DEPTH=2*(2*D+2), parameter ROM_FILE="walk_lake_layers.hex");
`ifdef WALK_LAKE_STRIPS
    localparam integer LONGEST=(NF>NW ? NF : NW)>(ND>NV ? ND : NV) ?
        (NF>NW ? NF : NW) : (ND>NV ? ND : NV);
    localparam integer ALIGN_ROWS=LONGEST*(2*D+2);
`else
    localparam integer ALIGN_ROWS=0;
`endif
    localparam integer N=D*((D+1)/2), STDIN=32'h80000000;
    integer expected_phase;
    initial if($value$plusargs("data_phase=%d",expected_phase) && expected_phase!=DATA_PHASE)
        $fatal(1,"simulator and physical pin stimulus disagree on DATA_PHASE");
    reg clk=0,rst=1,load=0,din=0;
    reg row_valid=0,source_valid=0,meter_valid=0;
    reg [9:0] row_count=1;
`ifdef WALK_LAKE_PINS
    localparam integer VIRTUAL_BITS=56*(D+1)*(D+1);
`ifdef WALK_LAKE_FLYBY
    localparam integer PIN_BITS=2*(2*NF+2*ND)*(D+1)*(D+1);
`elsif WALK_LAKE_TURNOUT
    localparam integer PIN_BITS=2*(2*NF+2*ND+2)*(D+1)*(D+1);
`elsif WALK_LAKE_STRIPS
    localparam integer PIN_BITS=2*(NF+NW+ND+NV)*(D+1)*(D+1);
`else
    localparam integer PIN_BITS=VIRTUAL_BITS;
`endif
    reg [PIN_BITS-1:0] pins=0;
    reg [PIN_BITS/2-1:0] reader_face=0,late_face=0;
    wire [VIRTUAL_BITS-1:0] delivered,mapped;
    wire [VIRTUAL_BITS/2-1:0] face;
    wire [$clog2(READER_DEPTH+1)-1:0] reader_fill;
    wire accepting,delivering;
    wire [9:0] delivery_count;
    integer comparisons=0;
    string comparison_name;
    initial if($value$plusargs("comparisons=%s",comparison_name)) begin
        comparisons=$fopen(comparison_name,"w");
        if(!comparisons) $fatal(1,"cannot open comparisons");
    end
`else
    reg [56*N-1:0] hits=0;
`endif
    reg [1:0] source_signs=0;
    reg [3:0] raw=0,station_payload=0;
    wire row_ready,source_ready,meter_ready,layer_start,probe;
`ifdef WALK_LAKE_CULTIVATION
    wire cultivation_start;
    wire [1:0] cultivation_limit;
    // The receiver rejects station packets when either physical feature
    // is absent. Such builds can still run the ordinary program bench.
`ifdef WALK_LAKE_PROTECTED
`ifdef WALK_LAKE_FLYBY
`define WALK_LAKE_CULTIVATION_BENCH
`endif
`endif
`endif
    wire [1:0] kind;
    wire [3:0] count;
    wire [95:0] ops;
    wire [31:0] now;
    wire [9:0] outframe;
    wire released,exhausted,aborted,fault,read_valid;
    wire [4:0] read_bits;
`ifdef WALK_LAKE_PROTECTED
    wire [308:0] seam_layers;
    wire [2:0] seam_excluded;
    wire seam_inhibit,seam_ready,seam_fault;
`endif
`ifdef WALK_LAKE_PINS
    walk_lake_reader_input #(.D(D),.DEPTH(READER_DEPTH)) intake(
        .clk(clk),.rst(rst),.kind(kind),.source_ready(source_ready),.source_valid(source_valid),
        .reader_face(face),.in_valid(row_valid),.in_ready(accepting),
        .buffer_inhibit(1'b0),
        .in_pins(mapped),.in_count(row_count),.row_valid(delivering),.row_ready(row_ready),
        .pins(delivered),.row_count(delivery_count),.fill(reader_fill)
    );
    walk_lake_system #(.NF(NF),.ND(ND),.D(D),.ALIGN_ROWS(ALIGN_ROWS),.DATA_PHASE(DATA_PHASE),.PHASE(PHASE),.DEPTH(DEPTH),.ROM_FILE(ROM_FILE)) dut(
        .row_valid(delivering),.row_count(delivery_count),.pins(delivered),.*
    );
`else
    walk_lake_system #(.D(D),.ALIGN_ROWS(ALIGN_ROWS),.PHASE(PHASE),.DEPTH(DEPTH),.ROM_FILE(ROM_FILE)) dut(.*);
`endif

`ifdef WALK_LAKE_PINS
    always @(posedge clk) if(!rst && delivering && row_ready && comparisons) begin
        if(^dut.comparison===1'bx) $fatal(1,"unknown comparison at %0d",now);
        if(|dut.comparison) $fdisplay(comparisons,"%0d %0h",now,dut.comparison);
    end
`endif
    wire fused=layer_start && kind==2 && ops[5];
    wire [1:0] late_meter={count>1 && ops[23:22]==3, ops[11:10]==3};
    wire [3:0] sampled;
    wire saved,meter_fault,sample_pending;
    reg expect_saved=0;
    // The simulator knows both outcomes up front. Present each bit
    // only on its own physical row, even when the decoder is behind.
    // Count acquisitions independently of the RTL sampling registers.
    localparam integer READ_WALK=328, READ_Y=READ_WALK+2*D+2;
    reg [3:0] read_record=0,station_mask=0;
    integer read_age=0;
`ifdef WALK_LAKE_PINS
    wire acquire=row_valid && accepting && !probe;
`else
    wire acquire=row_valid && row_ready && !probe;
`endif
    wire [3:0] strobes=!expect_saved || !acquire || row_count!=1 ? 4'd0 :
        read_age==READ_WALK-1 ? ~station_mask : read_age==READ_Y-1 ? station_mask : 4'd0;
    wire [3:0] physical_raw=read_record ^ ~strobes;
    // Never compress over a report, even when it has no detector hits.
    function automatic integer limit_rows(input integer count_in);
        integer distance;
        begin
            distance=0;
            if(expect_saved && read_age<READ_WALK) distance=READ_WALK-read_age;
            else if(expect_saved && |station_mask && read_age<READ_Y) distance=READ_Y-read_age;
            limit_rows=distance==0 || count_in<distance ? count_in :
                       distance==1 ? 1 : distance-1;
        end
    endfunction
    walk_lake_samples #(.D(D)) samples(
        .clk(clk),.rst(rst),.arm(fused),.step(acquire),
        .span(row_count),.consume(meter_ready && meter_valid && expect_saved),
        .late(late_meter),.physical_raw(physical_raw),
        .pending(sample_pending),.valid(saved),.data(sampled),.fault(meter_fault)
    );
    always @(posedge clk) begin
        if(fused) begin
            expect_saved<=1;
            read_record<=station_payload;
            station_mask<={2'b00,late_meter};
            read_age<=0;
        end else if(acquire && expect_saved) begin
            if(limit_rows(row_count)!=row_count) $fatal(1,"compressed a physical meter");
            read_age<=read_age+row_count;
        end
        if(meter_ready && meter_valid) expect_saved<=0;
        if(!rst && (meter_fault || expect_saved!==sample_pending ||
            saved!==(expect_saved && read_age>=(|station_mask ? READ_Y : READ_WALK))))
            $fatal(1,"meter storage fault at %0d",now);
    end
    // The original late packet is only a cross-check. Drive the RTL
    // from the physical register after poisoning the acquisition port.
    task automatic supply_raw;
        reg [3:0] reference;
        begin
            reference=number();
            if(expect_saved) begin
                if(saved!==1 || sampled!==reference) $fatal(1,"lost raw meter");
                raw=sampled;
            end else raw=reference;
        end
    endtask

    // Optional independent observation port. After a shortcut on a
    // singleton the remaining simultaneous passes are identities.
    integer snapshots=0;
    string filename;
    initial if($value$plusargs("snapshots=%s",filename)) begin
        snapshots=$fopen(filename,"w");
        if(!snapshots) $fatal(1,"cannot open snapshot file");
    end
    integer service=0;
    integer cycles=0,elided=0,peak=0,taken;
`ifdef WALK_LAKE_SPATIAL
`include "walk_lake_spatial_observe.svh"
`else
    integer sub,stop_sub;
    wire first_fine=dut.busy && dut.decoder.state==dut.decoder.START;
    wire last_source=dut.decoder.state==dut.decoder.FINE &&
        dut.decoder.bottom.scanning && dut.decoder.bottom.moving &&
        !dut.decoder.bottom.targets &&
        !(dut.decoder.bottom.sources & (dut.decoder.bottom.sources-1'b1));
    always @(posedge clk) if(snapshots && (first_fine || last_source)) begin
        sub=first_fine ? 0 : 1+dut.decoder.bottom.pass;
        #1;
        stop_sub=dut.decoder.complete[0] ? 3 : sub;
        if(sub==0) sub=1;
        for(;sub<=stop_sub;sub=sub+1) begin
            if(|dut.decoder.new_f[0+:3*N])
                $fdisplay(snapshots,"%0d 0 %0d %0d %0h",now-1,sub,dut.decoder.ia,
                          dut.decoder.new_f[0+:3*N]);
            if(|dut.decoder.new_f[3*N+:3*N])
                $fdisplay(snapshots,"%0d 0 %0d %0d %0h",now-1,sub,dut.decoder.ib,
                          dut.decoder.new_f[3*N+:3*N]);
        end
    end
    for(genvar level=1;level<=3;level=level+1) begin: observe
        integer pass;
        always @(posedge clk) if(snapshots && dut.decoder.state==level+1 &&
            dut.decoder.stack[level].plane.phase!=0) begin
            pass=dut.decoder.stack[level].plane.phase;
            #1;
            if(|dut.decoder.after_u[level][0+:32*N])
                $fdisplay(snapshots,"%0d %0d %0d %0d %0h",now-1,level,pass,dut.decoder.ia,
                          dut.decoder.after_u[level][0+:32*N]);
            if(|dut.decoder.after_u[level][32*N+:32*N])
                $fdisplay(snapshots,"%0d %0d %0d %0d %0h",now-1,level,pass,dut.decoder.ib,
                          dut.decoder.after_u[level][32*N+:32*N]);
        end
    end

`endif
    // Optional service trace. Clock numbers count completed pulses, including
    // the skipped empty rows. Observe control edges before the NBA updates.
    string service_name;
    initial if($value$plusargs("service=%s",service_name)) begin
        service=$fopen(service_name,"w");
        if(!service) $fatal(1,"cannot open service trace");
    end
    always @(posedge clk) if(service && !rst) begin
        if(layer_start) $fdisplay(service,"layer %0d %0d",now,cycles+elided);
        if(dut.enter) $fdisplay(service,"open %0d %0d",now,cycles+elided);
        if(dut.state==dut.CLOSE) $fdisplay(service,"close %0d %0d",now,cycles+elided);
        if(dut.settle) $fdisplay(service,"fold %0d %0d",now,cycles+elided);
        if(meter_ready && meter_valid) $fdisplay(service,"meter %0d %0d",now,cycles+elided);
    end
`ifdef WALK_LAKE_PROTECTED
`include "walk_lake_seam_observe.svh"
`endif
    task automatic pulse;
        begin
`ifdef WALK_LAKE_PROTECTED
            seam_edge();
`endif
            #1 clk=1;
            #1 clk=0;
            #1;
            cycles=cycles+1;
`ifdef WALK_LAKE_SPATIAL
            account();
`endif
            if(fault) $fatal(1,"DUT fault at %0d",now);
            if(cycles>500000000) $fatal(1,"watchdog at %0d",now);
        end
    endtask
    function automatic integer number();
        integer x;
        begin
            if($fscanf(STDIN,"%d",x)!=1) $fatal(1,"short input at %0d", now);
            number=x;
        end
    endfunction
    integer rows,next_t,nh,idx,bits,byte_in,k,n,until_t;
    reg [7:0] opening;
    reg [1:0] reader_signs;
    reg [3:0] val,cor;
    reg [3:0] old_req;
`ifdef WALK_LAKE_CULTIVATION_BENCH
    reg was_herald;
`endif
`ifdef WALK_LAKE_SPATIAL
`include "walk_lake_spatial_interval.svh"
`ifdef WALK_LAKE_PINS
`include "walk_lake_reader_guard.svh"
`endif
`else
    task automatic interval;
        begin
            until_t=now+dut.remaining;
            while(now<until_t) begin
                if(!row_ready) $fatal(1,"interval not ready");
                hits=0; row_count=1;
                if(next_t==now) begin
                    nh=number();
                    for(idx=0;idx<nh;idx=idx+1) begin
                        k=number();
                        if(k<0 || k>=56*N || hits[k]) $fatal(1,"bad site %0d",k);
                        hits[k]=1;
                    end
                    rows=rows-1;
                    next_t=rows>0 ? number() : 32'h7fffffff;
                end else if(!dut.active) begin
                    row_count=limit_rows((next_t<until_t ? next_t : until_t)-now);
                end
                row_valid=1;
                taken=cycles;
                elided=elided+row_count-1;
                pulse();
                row_valid=0;
                hits=0;
                while(dut.busy) pulse();
                if(service) $fdisplay(service,"row %0d %0d %0d %0d",now-row_count,
                    taken+elided-row_count+1,row_count,cycles-taken);
                if(cycles-taken>peak) peak=cycles-taken;
            end
        end
    endtask
`endif
`ifdef WALK_LAKE_PROTECTED
    integer upset=-1;
`endif
    initial begin
        pulse();
        rst=0;
        n=number();
        for(bits=0;bits<n*8;bits=bits+1) begin
            if(bits%8==0) byte_in=number();
            din=byte_in[7-bits%8]; load=1; pulse();
        end
        load=0; pulse();
        while(dut.state!=dut.STOP) begin
            if(dut.begin_block) begin
                $display("I %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d",
                   now,dut.req,dut.attempt,dut.block_index,dut.pc,dut.regs,dut.route,
                   dut.inverse,dut.factory_id,dut.head_valid,dut.head,dut.check_valid,dut.checks,dut.mid_dest);
                pulse();
            end else if(layer_start || row_ready) begin
                if(layer_start)
                    $display("L %0d %0d %0d %024h", now,kind,count,ops);
                else if(dut.state==dut.ALIGN)
                    $display("A %0d %0d %0d %024h",now,dut.remaining,count,ops);
                else $display("M %0d %0d %0d",now,dut.remaining,probe);
                $fflush();
`ifdef WALK_LAKE_CULTIVATION_BENCH
                if(herald && !probe) read_station();
`endif
                {station_payload,source_signs}=number();
`ifdef WALK_LAKE_PINS
                late_face=0;
                if(layer_start)
                    for(n=0;n<count;n=n+1) if(
                        (kind==2 && ops[12*n+10+:2]==3) ||
                        (kind==0 && source_extra>0 && ops[12*n+11] && !ops[12*n+5])) begin
                        nh=number();
                        for(idx=0;idx<nh;idx=idx+1) begin
                            k=number();
                            if(k<0 || k>=PIN_BITS/2 || late_face[k]) $fatal(1,"invalid station face");
                            late_face[k]=1;
                        end
                    end
`endif
                rows=number();
                next_t=rows>0 ? number() : 32'h7fffffff;
                opening=0;
                if(layer_start) begin
                    pulse();
                    if(dut.state==dut.RUNWAY) begin interval(); pulse(); end
`ifdef WALK_LAKE_PINS
                    if(source_ready && source_extra>0) begin
                        reader_signs=source_signs; source_signs=reader_signs ^ 2'b11;
                        buffer_reader();
                    end else
`endif
                    begin source_valid=1; pulse(); source_valid=0; end
                    opening=dut.recharted;
                    interval();
                    if(source_ready) begin
                        // Y is the only reader using the stationary port.
                        // Invalidate the sign payload while the station
                        // works. No row or meter can cross the handshake.
                        reader_signs=source_signs; source_signs=reader_signs ^ 2'b01;
`ifdef WALK_LAKE_PINS
                        buffer_reader();
`else
`ifdef WALK_LAKE_SPATIAL
                        reader_wait=reader_wait+PITCH*period+reader_extra;
                        while(wall_clock+1<due+PITCH*period+reader_extra) begin
                            if(!source_ready || row_ready || meter_ready)
                                $fatal(1,"Y reader advanced early");
                            pulse();
                        end
                        catching_up=1;
`else
                        repeat(2*D+2) pulse();
`endif
                        if(!source_ready || row_ready || meter_ready)
                            $fatal(1,"lost reader request");
                        source_signs=reader_signs;
                        source_valid=1; pulse(); source_valid=0;
                        if(source_ready || !row_ready) $fatal(1,"Y handshake repeated");
`endif
                        interval();
                    end
                    pulse(); pulse();
                    if(dut.state!=dut.FOLD) $fatal(1,"missing fold");
                    if(snapshots) $fflush(snapshots);
                    $display("C %0d %0d %0d %021h", now,opening,dut.recharted,dut.signs);
                    if(meter_ready) begin
                        if($test$plusargs("delay_meters")) begin
                            raw=4'hf;
                            pulse();
                            if(!meter_ready || dut.state!=dut.FOLD || dut.settle)
                                $fatal(1,"meter was consumed while invalid");
                        end
                        $fflush();
                        supply_raw(); meter_valid=1;
                    end
                    pulse(); meter_valid=0;
                end else begin
                    interval();
                    if(snapshots) $fflush(snapshots);
                    pulse();
                end
                if(rows!=0) $fatal(1,"layer too short");
            end else if(meter_ready || dut.state==dut.RETIRE) begin
                $display("P %0d %0d %0d %0d %0d",now,dut.at_dock,dut.factory_packet,
                         dut.data_packet,dut.active);
                $fflush();
`ifdef WALK_LAKE_CULTIVATION_BENCH
                was_herald=herald;
                if(herald) begin
                    if($test$plusargs("delay_meters")) begin
                        raw=4'hf; pulse();
                        if(!meter_ready || dut.state!=dut.RETIRE || dut.settle)
                            $fatal(1,"herald consumed while invalid");
                    end
                    if(!meter_ready || !station_valid || station_tick!=now || station_fault)
                        $fatal(1,"station unavailable at cut");
                    raw={1'b0,station_frame,station_accepted};
                end else
`endif
                if(meter_ready) supply_raw(); else raw=0;
                meter_valid=meter_ready; #1;
                val=dut.value; cor=dut.correction; old_req=dut.req;
                pulse(); meter_valid=0;
`ifdef WALK_LAKE_CULTIVATION_BENCH
                if(was_herald) begin
                    if(exhausted!==station_exhausted || station_busy!==(dut.begin_block && herald))
                        $fatal(1,"station and CPU disagree on retry");
                    if($test$plusargs("upset") && upset<0 && station_accepted) begin
                        upset=now;
                        dut.replica[1].engine.station_frame[1]=~dut.replica[1].engine.station_frame[1];
                        #1;
                    end
                end
`endif
`ifdef WALK_LAKE_PROTECTED
                // Simulate a storage upset between the first T measurement
                // and use of its result by the conditional factory block.
                if($test$plusargs("upset") && upset<0 && dut.head_valid) begin
                    upset=now;
                    dut.replica[1].engine.control.head=~dut.replica[1].engine.control.head;
                    #1;
                end
`endif
                $write("V %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d",val,cor,
                    dut.regs,dut.data_frame,dut.known_frame,dut.prepared,dut.prefetched,
                    dut.req!=old_req,dut.done,exhausted,dut.mid);
`ifdef WALK_LAKE_CULTIVATION_BENCH
                if(was_herald) $write(" %0d %0d",station_face,station_detectors);
`endif
                $display("");
                $fflush();
            end else pulse();
        end
`ifdef WALK_LAKE_PINS
        if(comparisons) $fclose(comparisons);
`endif
`ifdef WALK_LAKE_PROTECTED
        $display("B %0d %0d %0d",dut.control_bad,dut.control_lost,upset);
`endif
        if(snapshots) $fclose(snapshots);
        if(service) $fclose(service);
`ifdef WALK_LAKE_SPATIAL
        $write("Q %0d %0d %0d %0d %0d %0d %0d ",period,stalls,delay_total,peak_delay,peak_fill,wait_rows,queue_total);
        $write("%0d %0d %0d %0d %0d %0d ",max_wait,transfers,live_transfers,wraps,peak_lanes,elapsed_rows);
        $write("%0d %0d %0d %0d %0d %0d %0d",physical_work,boundary_slack,meter_slack,DEPTH,
            reader_wait,reader_peak,reader_max);
`ifdef WALK_LAKE_PINS
        if(source_extra>0) $write(" %0d %0d %0d",source_wait,source_peak,source_max);
`endif
        $display("");
`endif
        $display("X %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d",now,released,exhausted,
                 aborted || dut.rejected,dut.reached,dut.received,dut.active,cycles+elided,peak,outframe,read_valid,read_bits);
        $finish;
    end
endmodule
`undef WALK_LAKE_CULTIVATION_BENCH
