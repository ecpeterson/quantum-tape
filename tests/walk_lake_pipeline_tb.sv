// Physical stimulus replay. Only the program is serial control input.
// The monitor observes the live machine. It never supplies spans, verdicts,
// branch bits, detector events, geometry, frames or end-of-job times.
`include "walk_lake_pipeline_stages.svh"
module walk_lake_pipeline_tb #(parameter integer DATA_PHASE=5, EXPAND=0);
    reg clk=0,rst=1,load=0,din=0;
    reg row_valid=1,cult_valid=1,y_valid=1;
    reg [4351:0] pins=0;
    reg [1:0] meters=0;
    reg [255:0] cult_pins=0;
    reg [66:0] y_word=0;
    wire row_ready,cult_ready,y_ready,y_destructive,done,released,fault,aborted,exhausted;
    wire [130559:0] gates;
    wire [1279:0] cult_gates;
    wire [31:0] now;
    wire [5:0] stage;
    wire [3:0] req,mid;
    wire [9:0] data,known;
    wire [2:0] isolated,cult_isolated;
    walk_lake_pipeline #(.DATA_PHASE(DATA_PHASE),.EXPAND(EXPAND)) dut(
        .y_meter(y_word[66]),.y_frame(y_word[65:64]),.y_face(y_word[63:0]),.*
    );
    // The fast bench checks every descriptor. It also connects the real
    // physical endpoint to a sample-and-hold on every Y and Bell row.
    // EXPAND=1 instantiates the continuous endpoint in the DUT instead.
    reg [31:0] sample_time;
    reg [5:0] sample_stage;
    reg sample_first,sample_buffered,sample_reader;
    reg [1:0] sample_leg;
    reg [10:0] sample_left;
    wire [130559:0] sample_bus;
    wire sample_fault;
    generate if(!EXPAND) begin: sampled
        walk_lake_pipeline_gates #(.DATA_PHASE(DATA_PHASE)) endpoint(
            .now(sample_time),.stage(sample_stage),.first(sample_first),
            .buffered(sample_buffered),.read_y(sample_reader),
            .leg(sample_leg),.stage_left(sample_left),
            .fault(sample_fault),.gates(sample_bus)
        );
    end endgenerate
    task automatic tick;
        begin #1; clk=1; #1; clk=0; #1; end
    endtask
    integer code,physical,raw,ys,station,desc,events,monitor,expanded;
    integer pin_at,sub=0,count,index,cycles=0,prev=-1,steps=0,rows=0,worst=0;
    integer k,n,accepted=0;
    reg [7:0] octet;
    reg stall,upset;
    // Optional observer for the gallery. Record the real dispatch clock,
    // including delayed MY replay. These outputs never drive the DUT.
    integer service=0,half_id,src_panel,snapshots=0;
    localparam integer N=28, UNITS=68;
    function automatic integer logical_lane(input integer id);
        logical_lane=2*dut.receiver.decoder.logical_slot(id/2,
            dut.receiver.decoder.fcol,dut.receiver.decoder.dcol,2'b00)+id%2;
    endfunction
`define OBSERVED_DECODER dut.receiver.decoder
`include "walk_lake_spatial_snapshot.svh"
`undef OBSERVED_DECODER
    always @(posedge clk) if(!rst && service!=0) begin
        if(dut.walk)
            $fdisplay(service,"row %0d %0d %0d %0d %0d",now,cycles,stage,req,dut.leg);
        if(dut.accept) $fdisplay(service,"accept %0d %0d",dut.decoder_now,cycles);
        if(dut.receiver.decoder.hop) begin
            $fdisplay(service,"shift %0d %0d",dut.receiver.decoder.next_pitch,dut.active);
            if(dut.receiver.decoder.paired)
                for(half_id=0;half_id<2;half_id=half_id+1) begin
                    src_panel=half_id ? dut.receiver.decoder.receiver : dut.receiver.decoder.w5;
                    $fdisplay(service,"hop %0d %0d %0d %0d %0d %0d",
                        dut.receiver.decoder.next_pitch,half_id,src_panel,
                        dut.receiver.decoder.neighbor(src_panel,1),
                        dut.receiver.decoder.occupied[2*src_panel+:2],
                        dut.receiver.decoder.beat+1);
                end
        end
    end
    for(genvar w=17;w<32;w=w+2) begin: residents
        wire [3:0] qualified=dut.receiver.decoder.unit[w].lane.residents;
        integer v;
        always @(posedge clk) if(!rst && service!=0 &&
                dut.receiver.decoder.commit[w] && |qualified)
            for(v=0;v<4;v=v+1)
                if(qualified[v]) $fdisplay(service,"resident %0d %0d %0d %0d %0d",
                    dut.receiver.decoder.work_time,w/2,dut.receiver.decoder.receiver,v,
                    dut.receiver.decoder.unit[w].lane.stack[1].before_u[32*(24+v)+:8]-1);
    end
    initial begin
        if($test$plusargs("record")) begin
            service=$fopen("service","w");
            snapshots=$fopen("snapshots","w");
        end
        code=$fopen("program.hex","r"); physical=$fopen("physical","r");
        raw=$fopen("meters","r"); ys=$fopen("instruments","r");
        station=$fopen("station","r");
        desc=$fopen("descriptors","w"); events=$fopen("events","w");
        monitor=$fopen("comparisons","w"); expanded=$fopen("expanded","w");
        stall=$test$plusargs("stall");
        upset=$test$plusargs("upset");
        tick; tick; rst=0; load=1;
        while($fscanf(code,"%h",octet)==1)
            for(k=7;k>=0;k=k-1) begin din=octet[k]; tick; end
        load=0; tick;
        if($fscanf(physical,"%d",pin_at)!=1) $fatal(1,"missing end marker");
        while(!done && cycles<5000000) begin
            if(now!=prev) begin
                prev=now; pins=0; meters=0;
                if(pin_at==now) begin
                    if($fscanf(physical,"%d",count)!=1) $fatal(1,"pin count");
                    for(k=0;k<count;k=k+1) begin
                        if($fscanf(physical,"%d",index)!=1) $fatal(1,"pin address");
                        pins[index]=1;
                    end
                    if($fscanf(physical,"%d",pin_at)!=1) $fatal(1,"end marker");
                end
            end
            row_valid=!stall || cycles%11!=5;
            cult_valid=!stall || cycles%7!=1;
            y_valid=!stall || cycles%4==0;
            #1;
            if(dut.station_valid)
                $fdisplay(events,"C %0d %0d %0d %0h",now,dut.station_req,
                          dut.station_accepted,dut.detectors);
            if(cult_ready && cult_valid) begin
                if(sub>=691) begin
                    if($fscanf(station,"%b",cult_pins)!=1) $fatal(1,"missing station pins");
                end else cult_pins='x;
                sub=(sub+1)%768;
            end
            if(y_ready && y_valid) begin
                if($fscanf(ys,"%h",y_word)!=1) $fatal(1,"missing Y face");
                $fdisplay(events,"Y %0d %0d",now,y_destructive);
            end
            if(dut.walk) begin
                if(now!=rows) $fatal(1,"nonsequential quantum time");
                rows=rows+1;
                if(steps>worst) worst=steps;
                steps=0;
                $fdisplay(desc,"%0h %0h %0h %0h %0h %0h %0h %0h %0h %0h %0h %0h %0h %0h %0h %0h %0h",
                    dut.position,dut.bank,dut.phase,dut.live,dut.zz,dut.xx,
                    dut.init_x,dut.init_z,dut.read_x,dut.read_z,dut.opening,dut.split,
                    dut.st_valid,dut.st_kind,dut.st_addr,dut.st_phase,dut.st_tick);
                if(EXPAND && (dut.first || dut.cut || dut.st_valid || now%112==0 || stage==`BP_BELL))
                    $fdisplay(expanded,"%0d %0h",now,gates);
                if(!EXPAND && (dut.st_valid || stage==`BP_BELL)) begin
                    sample_time=now; sample_stage=stage; sample_first=dut.first;
                    sample_buffered=dut.buffered; sample_reader=dut.read_y;
                    sample_leg=dut.leg; sample_left=dut.stage_left;
                    #1;
                    if(sample_fault!==1'b0) $fatal(1,"endpoint fault at %0d",now);
                    $fdisplay(expanded,"%0d %0h",now,sample_bus);
                end
                if(dut.cut) case(stage)
                    `BP_PREP,`BP_D23,`BP_D34,`BP_READ,`BP_H_JOIN,`BP_H_READ:
                        if($fscanf(raw,"%h",meters)!=1) $fatal(1,"missing logical meter");
                    default: ;
                endcase
            end
            #1;
            if(dut.accept) accepted=accepted+1;
            if(dut.accept && |dut.comparison)
                $fdisplay(monitor,"%0d %0h",dut.decoder_now,dut.comparison);
            if(dut.base)
                $fdisplay(events,"B %0d %0d %0d",now,req,dut.basis);
            if(dut.fold || dut.finish_h) begin
                n=req;
                tick;
                $fdisplay(events,"R %0d %0d %0d %0d %0d",now,n,mid,data,known);
            end else tick;
            if(upset && now==64 && !isolated[0])
                dut.rail[0].frames.known=10'h080;
            cycles=cycles+1; steps=steps+1;
        end
        if(fault || !done || now!=rows || |cult_isolated || isolated!=(upset ? 1 : 0))
            $fatal(1,"pipeline fault at %d stage %d state %d, control %b, grid %b, decoder %b, station %b, timing %b, isolation %b",
                   now,stage,dut.state,dut.ctrl_fault,dut.grid_fault,dut.decoder_fault,
                   dut.cult_fault,dut.timing_fault,isolated);
        if(!aborted && (pin_at!=-1 || sub!=0 || $fscanf(raw,"%h",meters)==1 ||
           $fscanf(ys,"%h",y_word)==1 || $fscanf(station,"%b",cult_pins)==1))
            $fatal(1,"unconsumed physical stimulus at %d",now);
        $display("END %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d",now,released,
                 exhausted,aborted,mid,data,known,accepted,cycles,worst);
        $finish;
    end
endmodule
