// Distance-seven fixed-Y two-strip machine. A single serial program drives
// walking commands, station reservations, comparisons and local feedback.
// Define WALK_LAKE_PIPELINE and WALK_LAKE_FLYBY, add rtl to the include path.
`ifdef WALK_LAKE_PIPELINE
`include "walk_lake_pipeline_stages.svh"
module walk_lake_pipeline #(
    parameter integer DATA_PHASE=5, EXPAND=1,
    parameter STATION_ROM="walk_lake_station.hex"
)(
    input wire clk,rst,load,din,
    // One physical walking row. The last edge of PREP carries MZ3,
    // D23/D34 their parity, READ {MX4,MX3}, H_JOIN/H_READ one bit.
    input wire row_valid,
    input wire [4351:0] pins,
    input wire [1:0] meters,
    output wire row_ready,
    output wire [130559:0] gates,
    // Six station sublayers per participating row. The last commits
    // together with the walking row. Other rows need no station data.
    input wire cult_valid,
    input wire [255:0] cult_pins,
    output wire cult_ready,
    output wire [1279:0] cult_gates,
    // Bounded local Y matcher interface. The open face is panel-local.
    // y_meter is sampled only on the destructive branch.
    input wire y_valid,y_meter,
    input wire [1:0] y_frame,
    input wire [63:0] y_face,
    output wire y_ready,y_destructive,
    output wire [31:0] now,
    output wire [5:0] stage,
    output wire [3:0] req,mid,
    output wire [9:0] data,known,
    output wire done,released,aborted,exhausted,fault,
    output wire [2:0] isolated,cult_isolated
);
    wire valid,ctrl_fault,ctrl_done,ctrl_abort,first,read_y,is_h,last,inverse,prefetch,basis;
    wire station_start,station_active,buffered;
    wire [1:0] leg,limit;
    wire [3:0] data_phase,station_req;
    wire [10:0] remaining,stage_left;
    wire station_valid,station_accepted,station_exhausted,cult_fault;
    wire advance,cut,leave,base,finish_t,finish_h,fold,my_result,walk;
    wire [83:0] signs;
    wire busy,active,rejected,decoder_fault,pin_pending;
    reg [5:0] previous;
    reg [1:0] old_leg;

    // Vote complete rail outputs, including frame updates and the basis.
    // A divergent rail cannot rejoin this program.
    localparam integer WIDTH=5+6+4+32+2+2+4+4+22+3+2+4+1+20+4;
    wire [WIDTH-1:0] rails [0:2];
    wire [WIDTH-1:0] voted;
    reg [2:0] bad;
    wire [2:0] pairs;
    genvar r;
    generate for(r=0;r<3;r=r+1) begin: rail
        wire go,err,complete,stop,empty,head,reader,h,tail,inv,pf,start,run,stored,choose;
        wire [5:0] op;
        wire [3:0] index,offset,owner,regs;
        wire [31:0] stamp;
        wire [1:0] l,budget;
        wire [10:0] n,left;
        wire [9:0] estimate,byproduct;
        (* keep_hierarchy="yes", dont_touch="yes" *)
        walk_lake_pipeline_control #(.DATA_PHASE(DATA_PHASE)) sequencer(
            .clk(clk),.rst(rst),.load(load),.din(din),.abort_in(rejected),
            .advance(advance),.advance_rows({9'b0,walk}),.basis(choose),
            .station_valid(station_valid),.station_accepted(station_accepted),
            .station_exhausted(station_exhausted),.valid(go),.fault(err),
            .done(complete),.aborted(stop),.exhausted(empty),.stage(op),.req(index),
            .now(stamp),.leg(l),.first(head),.read_y(reader),.is_h(h),.last(tail),
            .inverse(inv),.prefetch(pf),.data_phase(offset),.remaining(n),.stage_left(left),
            .station_start(start),.station_active(run),.buffered(stored),
            .limit(budget),.station_req(owner)
        );
        (* keep_hierarchy="yes", dont_touch="yes" *)
        walk_lake_pipeline_frames frames(
            .clk(clk),.rst(rst),.cut(cut),.leave(leave),.base(base),
            .finish_t(finish_t),.finish_h(finish_h),.fold(fold),.my_result(my_result),
            .stage(op),.previous(previous),.old_leg(old_leg),.meters(meters),
            .y_meter(y_meter),.inverse(inv),.read_y(reader),.signs(signs),
            .basis(choose),.data(estimate),.known(byproduct),.mid(regs)
        );
        assign rails[r]={go,err,complete,stop,empty,op,index,stamp,l,head,reader,
                         h,tail,inv,pf,offset,n,left,start,run,stored,budget,owner,
                         choose,estimate,byproduct,regs};
    end endgenerate
    walk_lake_control_vote #(.WIDTH(WIDTH)) control_vote(
        .a(rails[0]),.b(rails[1]),.c(rails[2]),.bad(bad),.pairs(pairs),.word(voted)
    );
    assign isolated=~{pairs[1]|pairs[2],pairs[0]|pairs[2],pairs[0]|pairs[1]};
    always @(posedge clk) if(rst) bad<=0; else bad<=isolated;
    assign {valid,ctrl_fault,ctrl_done,ctrl_abort,exhausted,stage,req,now,leg,first,read_y,
            is_h,last,inverse,prefetch,data_phase,remaining,stage_left,station_start,
            station_active,buffered,limit,station_req,basis,data,known,mid}=voted;

    wire [31:0] position;
    wire [2:0] bank;
    wire [3:0] phase,st_phase,st_tick;
    wire [27:0] live,zz,xx,init_x,init_z,read_x,read_z;
    wire opening,split,st_valid,grid_fault;
    wire [1:0] st_kind;
    wire [4:0] st_addr;
    walk_lake_pipeline_gates #(.DATA_PHASE(DATA_PHASE),.EXPAND(EXPAND),
                               .STATION_ROM(STATION_ROM)) grid(
        .now(now),.stage(stage),.first(first),.buffered(buffered),.read_y(read_y),
        .leg(leg),.stage_left(stage_left),.position(position),.bank(bank),.phase(phase),
        .live(live),.zz(zz),.xx(xx),.init_x(init_x),.init_z(init_z),
        .read_x(read_x),.read_z(read_z),.opening(opening),.split(split),
        .st_valid(st_valid),.st_kind(st_kind),.st_addr(st_addr),
        .st_phase(st_phase),.st_tick(st_tick),.fault(grid_fault),.gates(gates)
    );

    localparam [3:0] OPEN=0, ROW=1, CLOSE=2, RECEIVE=3, REPLAY=4,
                     DRAIN=5, COMMIT=6, HALT=7;
    reg [3:0] state;
    reg [2:0] slice;
    reg f0_pending,face_pending;
    wire [1:0] station_frame;
    wire [47:0] station_face;
    wire [63:0] mask;
    wire cult_step=cult_ready && cult_valid;
    wire [268:0] detectors;
    walk_lake_cultivator station(
        .clk(clk),.rst(rst),.start(station_start),.step(cult_step),
        .limit({6'd0,limit}),.pins(cult_pins),.gates(cult_gates),.busy(),
        .valid(station_valid),.accepted(station_accepted),
        .exhausted(station_exhausted),.fault(cult_fault),.tick(),
        .detectors(detectors),.frame(station_frame),.face(station_face),.isolated(cult_isolated)
    );
    walk_lake_cultivator_face face(.face(station_face),.mask(mask));

    // Suspend comparison time at the MY cut until its last sublayer.
    // The other patches continue walking. Store their unmodified samples
    // in a one-pitch FIFO. Neither the program nor the gate grid rewinds.
    reg [4351:0] history [0:15];
    reg [3:0] cursor;
    reg [9:0] drain_tick;
    reg [63:0] late;
    wire probe=state==DRAIN;
    wire replay=state==REPLAY;
    wire reader=state==RECEIVE;
    wire [31:0] decoder_now=probe ? now+drain_tick :
                           reader || replay ? now-16+cursor : now;
    wire [5:0] decoder_stage=state==CLOSE || reader || replay ? previous : stage;
    wire [1:0] decoder_leg=state==CLOSE ? old_leg : leg;
    wire [10:0] decoder_left=replay ? 11'd16-cursor : stage_left;
    wire safe=!rst && !fault && !rejected && !aborted;
    wire idle=safe && !busy;
    wire birth_f0=idle && f0_pending && state!=CLOSE;
    wire ready=idle && !f0_pending && !station_valid;
    wire running=valid && ready && state==ROW;
    assign row_ready=running && (!station_active || (slice==5 && cult_valid));
    assign cult_ready=running && station_active && (slice!=5 || row_valid);
    assign walk=row_valid && row_ready;
    assign cut=walk && stage_left==1;
    assign y_destructive=reader;
    assign y_ready=ready && (reader || (state==OPEN && valid && stage==`BP_H_BIRTH));
    assign my_result=reader && y_ready && y_valid;
    wire launch=y_ready && y_valid && !reader;
    wire enter=my_result || launch || (state==OPEN && ready && valid && stage_left!=0 &&
                                      stage!=`BP_H_BIRTH && stage!=`BP_MY);
    assign leave=state==CLOSE && idle;
    assign base=state==OPEN && ready && valid && stage==`BP_BASE;
    wire retiring=state==OPEN && ready && valid && stage==`BP_RETIRE;
    assign finish_t=retiring && !is_h;
    assign finish_h=state==COMMIT && ready && is_h;
    assign fold=state==COMMIT && ready && !is_h;
    assign advance=walk || base || finish_h || fold;
    wire accept=(walk && stage!=`BP_MY) || (ready && (replay || probe));

    wire [83:0] source_word=birth_f0 ? {82'd0,station_frame} :
        my_result ? {28'd0,y_frame,54'd0} :
        launch && leg==1 ? {13'd0,y_frame,69'd0} :
        launch ? {31'd0,y_frame,51'd0} : 84'd0;
    wire [4351:0] physical=probe ? 0 : replay ? history[cursor] : pins;
    // First contraction port of F0, D panel 7 or V panel 7 respectively.
    wire [4351:0] measured=physical ^
        (face_pending ? {4288'd0,mask} : 4352'd0) ^
        ((replay && cursor==0) || (!replay && stage==`BP_H_BIRTH && first && leg!=1)
             ? {2816'd0,late,1472'd0} : 4352'd0) ^
        (!replay && stage==`BP_H_BIRTH && first && leg==1
             ? {2240'd0,late,2048'd0} : 4352'd0);
    wire [1567:0] comparison;
    walk_lake_pipeline_decoder #(.DATA_PHASE(DATA_PHASE)) receiver(
        .clk(clk),.rst(rst),.enter(enter),.leave(leave),
        .settle(base || finish_t || finish_h || fold),.birth_f0(birth_f0),
        .now(decoder_now),.stage(decoder_stage),.leg(decoder_leg),
        .first(replay ? cursor==0 : first),.read_y(read_y),.stage_left(decoder_left),
        .row_count(10'd1),.accept(accept),.probe(probe),.pins(measured),
        .source_word(source_word),.clear_mask(base ? {42'd0,{42{1'b1}}} :
                                                     {27'd0,{15{1'b1}},42'd0}),
        .signs(signs),.busy(busy),.active(active),.rejected(rejected),
        .fault(decoder_fault),.pin_pending(pin_pending),.comparison(comparison)
    );

    reg timing_fault;
    assign fault=!(|pairs) || ctrl_fault || cult_fault || decoder_fault ||
                 timing_fault || (valid && stage_left!=0 && grid_fault);
    assign aborted=ctrl_abort || rejected;
    assign done=aborted || fault || state==HALT ||
                (ctrl_done && !exhausted);
    assign released=done && !fault && !aborted && !exhausted;
    always @(posedge clk) begin
        if(rst) begin
            state<=OPEN; previous<=0; old_leg<=0; cursor<=0; drain_tick<=0;
            slice<=0; f0_pending<=0; face_pending<=0; timing_fault<=0; late<=0;
        end else if(safe) begin
            if(cult_step) slice<=slice==5 ? 0 : slice+1'b1;
            if(station_valid && station_accepted) begin
                // The fixed D4 cut occupies factory phases 96..111.
                // A verdict at phase zero can never bisect this FIFO.
                if(f0_pending || face_pending || reader || replay || stage==`BP_MY)
                    timing_fault<=1;
                f0_pending<=1;
            end
            if(birth_f0) begin f0_pending<=0; face_pending<=1; end
            if(accept && face_pending) face_pending<=0;
            if(y_ready && y_valid) late<=y_face;
            case(state)
                OPEN: if(ready) begin
                    if(exhausted || (retiring && last)) begin
                        state<=DRAIN; drain_tick<=0;
                    end else if(retiring) state<=COMMIT;
                    else if(enter || (valid && stage==`BP_MY)) state<=ROW;
                end
                ROW: if(walk) begin
                    if(stage==`BP_MY) begin
                        history[cursor]<=pins;
                        cursor<=cursor+1'b1;
                    end
                    if(cut) begin
                        previous<=stage; old_leg<=leg;
                        state<=stage==`BP_MY ? RECEIVE : CLOSE;
                    end
                end
                RECEIVE: if(my_result) state<=REPLAY;
                REPLAY: if(accept) begin
                    cursor<=cursor+1'b1;
                    if(cursor==15) state<=CLOSE;
                end
                CLOSE: if(leave) state<=OPEN;
                DRAIN: if(accept) begin
                    if(drain_tick==656) state<=exhausted ? HALT : COMMIT;
                    else drain_tick<=drain_tick+1'b1;
                end
                COMMIT: if(advance) state<=OPEN;
                default: ;
            endcase
        end
    end
endmodule
`endif
