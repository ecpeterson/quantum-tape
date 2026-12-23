// Two continuous displacements. Only an accepted quantum round
// advances them. No phase correction, loop or parking is available.
module walk_lake_flyby_track #(
    parameter integer D=7,NF=8,ND=9,DATA_PHASE=0,
    localparam integer P=2*D+2,G=$clog2(P)
)(
    input wire clk,rst,step,
    input wire [G:0] delta,
    output wire [31:0] state
);
    // Shift both D and V once at reset. F and W retain the station origin.
    initial if(DATA_PHASE<0 || DATA_PHASE>=ND) $fatal(1,"invalid computer reset panel");
    reg [15:0] f,d;
    assign state={d,f};
    always @(posedge clk) begin
        if(rst) begin f<=0; d<=DATA_PHASE*P; end
        else if(step) begin
            f<=f+delta==NF*P ? 0 : f+delta;
            d<=d+delta==ND*P ? 0 : d+delta;
        end
    end
endmodule

// Voted lab address of the fixed two-panel port. Check the two local
// displacements every round independently of the program's wait logic.
module walk_lake_flyby #(
    parameter integer D=7,NF=8,ND=9,DATA_PHASE=0,
    localparam integer P=2*D+2,G=$clog2(P)
)(
    input wire clk,rst,step,opening,split,
    input wire [G:0] delta,
    input wire [G-1:0] phase,
    input wire [2:0] bank,excluded,
    input wire [27:0] zz,xx,
    output wire [31:0] position,
    output wire contact,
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
    wire [27:0] z=unroll(zz,bank),x=unroll(xx,bank);
    wire [31:0] trajectory[0:2];
    for(genvar i=0;i<3;i=i+1) begin: replica
        (* keep_hierarchy="yes", dont_touch="yes" *)
        walk_lake_flyby_track #(.D(D),.NF(NF),.ND(ND),.DATA_PHASE(DATA_PHASE)) track(
            .state(trajectory[i]),.*
        );
    end
    wire [2:0] pairs;
    reg [2:0] bad;
    reg lost;
    walk_lake_control_vote #(.WIDTH(32)) voter(
        .a(trajectory[0]),.b(trajectory[1]),.c(trajectory[2]),
        .bad(bad|excluded),.pairs(pairs),.word(position)
    );
    assign isolated=~{pairs[1]||pairs[2],pairs[0]||pairs[2],pairs[0]||pairs[1]};
    // Recover logical addresses before checking physical adjacency.
    // W5,W6,W0 are neighbors across the wrap. On unequal strips only
    // the simultaneous W5-D5 opening may use the inter-module links.
    wire inter=x[12];
    wire aligned=position[15:0]==2*P+phase &&
                 position[31:16]==(ND-5)*P+phase;
    wire unsupported=NF<7 || ND<7 || NF*P>65535 || ND*P>65535 ||
        position[15:0]%P!=phase || position[31:16]%P!=phase ||
        (NF>7 && (z[6] || z[11] || x[5] || x[6])) ||
        (ND>7 && (z[20] || z[27])) || |(x[13:7] & ~7'b0100000) ||
        (inter && (!aligned || (opening!=(phase==0)) || (split!=(phase==P-1)) ||
                  x!=28'h1000 || |z));
    assign fault=lost || !(|pairs) || unsupported;
    assign contact=inter && !rst && !fault;
    always @(posedge clk) begin
        if(rst) begin bad<=0; lost<=0; end
        else begin bad<=isolated; lost<=fault; end
    end
endmodule

// Gate-level endpoint for the protected processor. One accepted acquisition
// issues six ordered slices, each with one 5-bit word per physical site.
// A held cycle is not a second gate. Diagnostic rows have step=0.
// No gate lists enter this interface. Only the stationary library is ROM.
module walk_lake_flyby_emitter #(
    parameter integer D=7,SLOT=328,NF=8,ND=9,DATA_PHASE=0,
    parameter STATION_ROM="walk_lake_station.hex",
    localparam integer G=$clog2(2*D+2), WIDTH=5*6*(2*NF+2*ND)*2*(D+1)*(D+1)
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
    output wire contact,
    output wire [WIDTH-1:0] gates
);
    wire motion_fault,motion_ready,port_fault;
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
    walk_lake_flyby #(.D(D),.NF(NF),.ND(ND),.DATA_PHASE(DATA_PHASE)) port(
        .excluded(first_bad),.fault(port_fault),.*
    );
    assign fault=motion_fault || port_fault;
    assign ready=motion_ready && !fault;
    assign issue=step && !rst && !inhibit && !fault;
`ifdef WALK_LAKE_DESCRIPTOR_ONLY
    assign gates=0;
`else
    wire [WIDTH-1:0] placed;
    walk_lake_flyby_grid #(.D(D),.NF(NF),.ND(ND)) grid(.gates(placed),.*);
    assign gates=fault ? 0 : placed;
`endif
endmodule
