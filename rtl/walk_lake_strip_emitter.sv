// Gate-level endpoint for the protected processor. One accepted acquisition
// issues six ordered slices, each with one 5-bit word per physical site.
// A held cycle is not a second gate. Diagnostic rows have step=0.
// No gate lists enter this interface. Only the stationary library is ROM.
module walk_lake_strip_emitter #(
    parameter integer D=7,SLOT=328,NF=8,NW=7,ND=9,NV=10,
    parameter STATION_ROM="walk_lake_station.hex",
    localparam integer G=$clog2(2*D+2), P=2*D+2,WIDTH=5*6*(NF+NW+ND+NV)*2*(D+1)*(D+1)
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
    output wire [63:0] position,
    output wire [3:0] walk,
    output wire [1:0] st_row,
    output wire [15:0] st_x,
    output wire [WIDTH-1:0] gates
);
    // Keep lifetime and frame bookkeeping in the decoder's virtual
    // seven-panel coordinates. Undo this rotation before gate expansion.
    wire motion_fault,motion_ready,strip_fault,collision;
    wire [G:0] virtual_limit,strip_limit;
    walk_lake_motion #(.D(D),.SLOT(SLOT)) track(
        .fault(motion_fault),.ready(motion_ready),.max_span(virtual_limit),.*
    );
`ifdef WALK_LAKE_SEAM_SKIP
    wire [G:0] delta=span;
`else
    wire [G:0] delta=1;
`endif
    walk_lake_strip_motion #(.D(D),.SLOT(SLOT),.NF(NF),.NW(NW),.ND(ND),.NV(NV)) travel(
        .fault(strip_fault),.limit(strip_limit),.*
    );
    assign max_span=strip_limit<virtual_limit ? strip_limit : virtual_limit;
    function automatic [27:0] logical_mask(input [27:0] m,input integer b);
        integer r;
        reg [13:0] doubled;
        for(r=0;r<28;r=r+7) begin
            doubled={m[r+:7],m[r+:7]};
            logical_mask[r+:7]=doubled[b+:7];
        end
    endfunction

    // The legacy station address names the virtual *cut*. Recover
    // the logical origin and put it at the physical cut on this row.
    // A preparation precedes that cut and a read follows it.
    assign st_row=st_valid ? st_addr/7 : 0;
    integer lead,col,len;
    reg [15:0] anchor;
    always @* begin
        lead=(st_kind==2 ? 0 : st_kind==0 ? D+1 : P);
        lead=lead-st_tick;
        col=((14*P+P*(st_addr%7)+st_phase-bank*P-phase-lead)%(7*P))/P;
        if(st_row==1 && col==0) col=7;
        len=P*(st_row==0 ? NF : st_row==1 ? NW : st_row==2 ? ND : NV);
        anchor=(position[16*st_row+:16]+col*P+len+lead)%len;
    end
    assign st_x=st_valid ? anchor : 0;
`ifdef WALK_LAKE_DESCRIPTOR_ONLY
    assign collision=0;
    assign gates=0;
`else
    wire [WIDTH-1:0] combined;
    walk_lake_strip_grid #(.D(D),.NF(NF),.NW(NW),.ND(ND),.NV(NV),.ROM(STATION_ROM)) grid(
        .live(logical_mask(live,bank)),.zz(logical_mask(zz,bank)),
        .xx(logical_mask(xx,bank)),.init_x(logical_mask(init_x,bank)),
        .init_z(logical_mask(init_z,bank)),.read_x(logical_mask(read_x,bank)),
        .read_z(logical_mask(read_z,bank)),.gates(combined),.conflict(collision),.*
    );
    assign gates=(!rst && !inhibit && !fault) ? combined : 0;
`endif
    assign fault=motion_fault || strip_fault || collision;
    assign ready=motion_ready && !fault;
    assign issue=step && !rst && !inhibit && !fault;
endmodule
