// One independent acquisition clock trajectory. Inputs are already voted
// lifetime and seam edges. Nothing here is clocked by decoder delivery.
module walk_lake_turnout_track #(
    parameter integer D=7,NF=8,ND=9,
    localparam integer P=2*D+2,G=$clog2(P)
)(
    input wire clk,rst,step,birth,cut,
    input wire [G:0] delta,
    output wire [36:0] state
);
    reg [15:0] f,d;
    reg [1:0] riding,switching;
    reg apart;
    // A half can leave only for a complete pitch, including when
    // the split is itself a pitch boundary. W5 is at NF-2, D5 at 5.
    wire [1:0] begin_exit={d==(ND-5)*P,f==2*P};
    wire [1:0] on_loop=riding | {2{birth}};
    wire [1:0] exiting=switching | (begin_exit & riding & {2{apart}});
    assign state={apart,exiting,on_loop,d,f};
    always @(posedge clk) begin
        if(rst) begin
            f<=0; d<=0; riding<=0; switching<=0; apart<=0;
        end else if(step) begin
            f<=f+delta==NF*P ? 0 : f+delta;
            d<=d+delta==ND*P ? 0 : d+delta;
            apart<=cut || (apart && |(riding & ~exiting));
            if(f%P+delta==P) begin
                switching<=0;
                riding<=on_loop & ~exiting;
            end else begin
                switching<=exiting;
                riding<=on_loop;
            end
        end
    end
endmodule

// W is bit zero. The full switch trajectory, including both displacements,
// is voted before either acquisition or gate placement can consume it.
module walk_lake_turnout #(
    parameter integer D=7,SLOT=328,NF=8,ND=9,
    localparam integer P=2*D+2,G=$clog2(P)
)(
    input wire clk,rst,step,split,guard_last,
    input wire [G:0] delta,
    input wire [G-1:0] phase,
    input wire [2:0] bank,excluded,
    input wire [27:0] zz,xx,init_z,read_x,read_z,
    output wire [31:0] position,
    output wire [1:0] on_loop,exiting,
    output wire [2:0] isolated,
    output wire fault
);
    function automatic [27:0] unroll(input [27:0] mask, input integer offset);
        integer j;
        reg [13:0] row;
        for(j=0;j<28;j=j+7) begin
            row={mask[j+:7],mask[j+:7]};
            unroll[j+:7]=row[offset+:7];
        end
    endfunction
    wire [27:0] z=unroll(zz,bank),x=unroll(xx,bank),
                prep=unroll(init_z,bank),retire=unroll(read_x|read_z,bank);
    wire birth=prep[12] && prep[19];
    wire cut=split && x[12];
    wire [36:0] trajectory[0:2],chosen;
    for(genvar i=0;i<3;i=i+1) begin: replica
        (* keep_hierarchy="yes", dont_touch="yes" *)
        walk_lake_turnout_track #(.D(D),.NF(NF),.ND(ND)) track(
            .state(trajectory[i]),.*
        );
    end
    wire [2:0] pairs;
    reg [2:0] bad;
    reg lost;
    walk_lake_control_vote #(.WIDTH(37)) voter(
        .a(trajectory[0]),.b(trajectory[1]),.c(trajectory[2]),
        .bad(bad|excluded),.pairs(pairs),.word(chosen)
    );
    assign isolated=~{pairs[1]||pairs[2],pairs[0]||pairs[2],pairs[0]||pairs[1]};
    wire apart;
    assign {apart,exiting,on_loop,position}=chosen;
    // The ROM only prepares W5 together with D5. No other W-D links
    // exist. A loop must be empty of all other joins and retirements.
    wire unsupported=NF<7 || ND<7 || NF*P>65535 || ND*P>65535 ||
        position[15:0]%P!=phase || position[31:16]%P!=phase ||
        (NF>7 && (z[6] || z[11] || x[5] || x[6])) ||
        (ND>7 && (z[20] || z[27])) || |(x[13:7] & ~7'b0100000) ||
        (x[12] && (on_loop!=3 || |exiting || apart)) ||
        (on_loop[0] && (z[11] || z[12] || x[5] || retire[12])) ||
        (on_loop[1] && (z[18] || z[19] || x[19] || retire[19])) ||
        (guard_last && |(on_loop & ~({2{phase==P-1}} & exiting)));
    assign fault=lost || !(|pairs) || unsupported;
    always @(posedge clk) begin
        if(rst) begin bad<=0; lost<=0; end
        else begin bad<=isolated; lost<=fault; end
    end
endmodule

// Gate-level endpoint for the protected processor. One accepted acquisition
// issues six ordered slices, each with one 5-bit word per physical site.
// A held cycle is not a second gate. Diagnostic rows have step=0.
// No gate lists enter this interface. Only the stationary library is ROM.
module walk_lake_turnout_emitter #(
    parameter integer D=7,SLOT=328,NF=8,ND=9,
    parameter STATION_ROM="walk_lake_station.hex",
    localparam integer G=$clog2(2*D+2), WIDTH=5*6*(2*NF+2*ND+2)*2*(D+1)*(D+1)
)(
    input wire clk,rst,step,
`ifdef WALK_LAKE_SEAM_SKIP
    input wire [G:0] span,
`endif
    input wire [308:0] layers,
    input wire [2:0] excluded,
    input wire inhibit,
    output wire [2:0] isolated,
    output wire fault,ready,opening,split,guard,guard_last,
    output wire [G-1:0] phase,
    output wire [2:0] bank,
    output wire [27:0] live,zz,xx,init_x,init_z,read_x,read_z,
    output wire st_valid,
    output wire [1:0] st_kind,
    output wire [4:0] st_addr,
    output wire [G-1:0] st_phase,st_tick,
    output wire [G:0] max_span,
    output wire issue,
    output wire [31:0] position,
    output wire [1:0] on_loop,exiting,
    output wire [WIDTH-1:0] gates
);
    wire motion_fault,motion_ready,switch_fault;
    wire [2:0] first_bad;
    wire [60*28*(D+1)*(D+1)-1:0] walking;
    walk_lake_emitter #(.D(D),.SLOT(SLOT),.STATION_ROM(STATION_ROM)) virtual_ring(
        .isolated(first_bad),.fault(motion_fault),.ready(motion_ready),
        .gates(walking),.issue(),.*
    );
`ifdef WALK_LAKE_SEAM_SKIP
    wire [G:0] delta=span;
`else
    wire [G:0] delta=1;
`endif
    walk_lake_turnout #(.D(D),.SLOT(SLOT),.NF(NF),.ND(ND)) switches(
        .excluded(first_bad),.fault(switch_fault),.*
    );
    assign fault=motion_fault || switch_fault;
    assign ready=motion_ready && !fault;
    assign issue=step && !rst && !inhibit && !fault;
`ifdef WALK_LAKE_DESCRIPTOR_ONLY
    assign gates=0;
`else
    wire [WIDTH-1:0] placed;
    walk_lake_turnout_grid #(.D(D),.NF(NF),.ND(ND)) grid(.gates(placed),.*);
    assign gates=fault ? 0 : placed;
`endif
endmodule
