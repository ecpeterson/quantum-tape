// Gate-level endpoint for the protected processor. One accepted acquisition
// issues six ordered slices, each with one 5-bit word per physical site.
// A held cycle is not a second gate. Diagnostic rows have step=0.
// No gate lists enter this interface. Only the stationary library is ROM.
module walk_lake_emitter #(
    parameter integer D=7,SLOT=328,
    parameter STATION_ROM="walk_lake_station.hex",
    localparam integer G=$clog2(2*D+2), WIDTH=5*6*28*2*(D+1)*(D+1)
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
    output wire [WIDTH-1:0] gates
);
    wire motion_fault, motion_ready;
    walk_lake_motion #(.D(D),.SLOT(SLOT)) track(
        .fault(motion_fault),.ready(motion_ready),.*
    );
`ifdef WALK_LAKE_DESCRIPTOR_ONLY
    // Fast replay can observe the complete inputs to the stateless
    // expansion without building the full lab-wide bus in Icarus.
    assign fault=motion_fault;
    assign gates=0;
`else
    wire collision;
    wire [WIDTH-1:0] combined;
    walk_lake_expand #(.D(D),.STATION_ROM(STATION_ROM)) expand(
        .gates(combined),.fault(collision),.*
    );
    assign fault=motion_fault || collision;
    // Plan ahead of the sensor edge. The physical front end can see
    // all six slices without asserting a measurement-valid strobe.
    assign gates=(!rst && !inhibit && !fault) ? combined : 0;
`endif
    assign ready=motion_ready && !fault;
    assign issue=step && !rst && !inhibit && !fault;
endmodule

// Purely combinational expansion. Equal descriptors imply equal lab buses.
// No history, clocks or controller state are inputs to this module.
module walk_lake_expand #(
    parameter integer D=7, PORT_D4=0,
    parameter STATION_ROM="walk_lake_station.hex",
    localparam integer G=$clog2(2*D+2), WIDTH=5*6*28*2*(D+1)*(D+1)
)(
    input wire [G-1:0] phase,
    input wire [27:0] live,zz,xx,init_x,init_z,read_x,read_z,
    input wire opening,split,st_valid,
    input wire [1:0] st_kind,
    input wire [4:0] st_addr,
    input wire [G-1:0] st_phase,st_tick,
    output wire [WIDTH-1:0] gates,
    output wire fault
);
    wire conflict,invalid,overlap;
    wire [WIDTH-1:0] walking;
    walk_lake_gate_grid #(.D(D),.PORT_D4(PORT_D4)) grid(.gates(walking),.*);
    walk_lake_station_overlay #(.D(D),.ROM(STATION_ROM)) overlay(
        .walking_gates(walking),.fault(invalid),.conflict(overlap),.*
    );
    assign fault=invalid || conflict || overlap;
endmodule
