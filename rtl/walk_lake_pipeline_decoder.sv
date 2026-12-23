// Fixed-Y B profile at d=7. A stage strobe changes the local wall
// schedule, independently of the older joint still consuming its split
// guard. All decisions below use device state and acquisition pins.
`ifdef WALK_LAKE_PIPELINE
`include "walk_lake_pipeline_stages.svh"
module walk_lake_pipeline_decoder #(
    parameter integer DATA_PHASE=5
)(
    input wire clk,rst,enter,leave,settle,birth_f0,
    input wire [31:0] now,
    input wire [5:0] stage,
    input wire [1:0] leg,
    input wire first,read_y,
    input wire [10:0] stage_left,
    input wire [9:0] row_count,
    input wire accept,probe,
    input wire [4351:0] pins,
    input wire [83:0] source_word,clear_mask,
    output wire [83:0] signs,
    output wire busy,active,rejected,fault,pin_pending,
    output wire [1567:0] comparison
);
    localparam [27:0] F0=28'd1, D3=28'd1<<17, V2=28'd1<<23;
    wire [15:0] pos_f=now%128, pos_d=(now+16*DATA_PHASE)%144;
    wire [2:0] col=(now/16)%7;
    wire [3583:0] mapped;
    // The top replays late instrument faces at their acquisition cut.
    walk_lake_flyby_pins map(
        .clk(clk),.rst(rst),.source_ready(1'b0),.source_valid(1'b0),
        .position({pos_d,pos_f}),.bank(col),.phase(now[3:0]),.physical(pins),
        .late(2176'd0),.mapped(mapped),.face()
    );

    // Each mask is the set of slots with that *local* CSS boundary.
    // The pulses cut comparisons on the first/last physical row. The
    // held copies below let slower automaton levels see the same wall.
    wire [27:0] zjoin,xjoin,px,pz,mx,mz;
    walk_lake_pipeline_geometry geometry(
        .stage(stage),.read_y(read_y),.leg(leg),.active(),
        .zjoin(zjoin),.xjoin(xjoin),.px(px),.pz(pz),.mx(mx),.mz(mz)
    );
    reg [27:0] wall_px,wall_pz,wall_mx,wall_mz;
    reg [31:0] wall_epoch;
    always @(posedge clk) begin
        if(rst) begin
            wall_px<=0; wall_pz<=0; wall_mx<=0; wall_mz<=0; wall_epoch<=0;
        end else if(enter) begin
            case(stage)
                // D3/4 retire at the WZZ opening. Keep their read cut
                // anchored to PREP, but W6/W0 now use the contact clock.
                `BP_WZZ: wall_px<=0;
                // Retain the read epoch through its full retirement.
                // BP_RESET starts *new* D3/D4 in spare banks, whose
                // preparation walls are timed separately inside spatial.
                `BP_D34_GUARD,`BP_H_CLEAR_GUARD,`BP_H_DRAIN,
                `BP_MY,`BP_RESET,`BP_PAD: begin end
                default: begin
                    wall_px<=px; wall_pz<=pz; wall_mx<=mx; wall_mz<=mz;
                    wall_epoch<=now;
                end
            endcase
        end else if(settle) begin
            wall_px<=0; wall_pz<=0; wall_mx<=0; wall_mz<=0;
        end
    end

    // Only the opening and the end of the guard change the decoder
    // chart. The actual quantum seam closes at the intervening split.
    // Encode the bounded contact sets of this profile. Save the
    // operands through the full guard, when the gate masks are empty.
    wire joint=|zjoin || |xjoin;
    reg [35:0] endpoints,saved;
    reg triple;
    always @* begin
        endpoints=0;
        if(zjoin[13]) endpoints[11:0]={2'd0,5'd7,5'd13};
        if(xjoin[12]) endpoints[11:0]={2'd1,5'd18,5'd12};
        if(xjoin[0]) begin
            endpoints[11:0]={2'd1,5'd7,5'd0};
            endpoints[23:12]={2'd0,5'd13,5'd12};
            endpoints[35:24]={2'd0,5'd17,5'd16};
        end else if(zjoin[16]) endpoints[11:0]={2'd0,5'd17,5'd16};
        if(zjoin[17]) endpoints[11:0]={2'd0,5'd18,5'd17};
        if(xjoin[16]) endpoints[11:0]={2'd1,5'd23,5'd16};
    end
    always @(posedge clk) begin
        if(rst) begin saved<=0; triple<=0; end
        else if(enter && joint) begin saved<=endpoints; triple<=xjoin[0]; end
    end
    // Operand bit 5 reserves the corresponding V bank for immediate
    // Z+ renewal. MY delays both births by one pitch.
    wire renewing=stage==`BP_READ;
    wire [23:0] readers={read_y ? 2'd3 : 2'd1,5'd1,5'd18,2'd1,5'd1,5'd17};
    wire [95:0] ops=renewing ? {72'd0,readers} : {60'd0,joint ? endpoints : saved};
    wire [3:0] count=renewing ? 2 : (joint ? xjoin[0] : triple) ? 3 : 1;
    wire guard=stage==`BP_BIRTH || stage==`BP_BELL_GUARD || stage==`BP_D23_GUARD ||
               stage==`BP_D34_GUARD || stage==`BP_H_SPLIT;
    wire at_start=first && !probe,at_end=stage_left==1 && !probe;
    walk_lake_pins detectors(
        .clk(clk),.rst(rst),.accept(accept),.walk(!probe),.now(now),
        .kind(2'd0),.count(4'd0),.ops(96'd0),.remaining(10'd0),
        .pipe_px(at_start ? px : 28'd0),.pipe_pz(at_start ? pz : 28'd0),
        .pipe_mx(at_end ? mx : 28'd0),.pipe_mz(at_end ? mz : 28'd0),
        .pipe_open(at_start && joint),.pipe_split(at_end && joint),
        .pins(mapped),.hits(comparison),.pending(pin_pending)
    );

    wire [27:0] launch=stage==`BP_H_BIRTH ? (leg==1 ? V2 : D3) :
                       stage==`BP_RESET ? 28'd0 : (px|pz);
    wire [27:0] create=(enter ? launch : 28'd0) | (birth_f0 ? F0 : 28'd0);
    wire geometry_fault;
    walk_lake_spatial #(.DATA_PHASE(DATA_PHASE)) decoder(
        .clk(clk),.rst(rst),.enter(enter && (joint || renewing)),
        .leave(leave && guard),.settle(settle),.accept(accept),.probe(probe),
        .now(now),.row_count(row_count),.kind(renewing ? 2'd2 : 2'd1),
        .count(count),.ops(ops),.source_word(source_word),.clear_mask(clear_mask),
        .wall_epoch(wall_epoch),.wall_px(wall_px),.wall_pz(wall_pz),
        .wall_mx(wall_mx),.wall_mz(wall_mz),.create(create),
        .my_face(enter && stage==`BP_MY),.hits(comparison),.busy(busy),.active(active),
        .rejected(rejected),.geometry_fault(geometry_fault),.signs(signs),
        .can_push(),.recharted(),.reached(),.received()
    );
    // Only completely empty intervals may be fast-forwarded. Busy
    // propagates back to the stage sequencer before any chart change.
    reg protocol_fault;
    always @(posedge clk) begin
        if(rst) protocol_fault<=0;
        else if((busy && (accept || enter || leave || settle || birth_f0)) ||
                (accept && (enter || leave || settle || birth_f0 || !row_count)) ||
                (accept && row_count>1 && (active || pin_pending || |pins)))
            protocol_fault<=1;
    end
    assign fault=geometry_fault || protocol_fault;
endmodule
`endif
