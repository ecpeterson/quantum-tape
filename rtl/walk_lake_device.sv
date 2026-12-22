// Integrated, uncompressed pin-level endpoint. Use the three defines
// WALK_LAKE_PROTECTED, WALK_LAKE_PINS, WALK_LAKE_SPATIAL. Only load and
// din carry program data. All other data ports are local instrument pins.
// Add WALK_LAKE_FLYBY for the 34-panel forward gallery. Physical lane
// order is F[0..7], W[0..7], D[0..8], V[0..8]. The W-D gap has links
// only at panels 0 and 1. position holds the D/V and F/W displacements
// (high and low halves) of the offered plan, including any held cycles.
`ifdef WALK_LAKE_PROTECTED
`ifdef WALK_LAKE_PINS
`ifdef WALK_LAKE_SPATIAL
`ifndef WALK_LAKE_REPORTS
module walk_lake_device #(
    parameter integer D=7, PHASE=0, DEPTH=2, READER_DEPTH=64,
    parameter integer NF=8,NW=7,ND=9,NV=10,
    parameter ROM_FILE="walk_lake_layers.hex", STATION_ROM="walk_lake_station.hex",
    localparam integer V=28*(D+1)*(D+1), G=$clog2(2*D+2),
`ifdef WALK_LAKE_FLYBY
    localparam integer M=(2*NF+2*ND)*(D+1)*(D+1), ALIGN_ROWS=0
`elsif WALK_LAKE_TURNOUT
    localparam integer M=(2*NF+2*ND+2)*(D+1)*(D+1), ALIGN_ROWS=0
`elsif WALK_LAKE_STRIPS
    localparam integer LONGEST=(NF>NW ? NF : NW)>(ND>NV ? ND : NV) ?
        (NF>NW ? NF : NW) : (ND>NV ? ND : NV),
    localparam integer M=(NF+NW+ND+NV)*(D+1)*(D+1), ALIGN_ROWS=LONGEST*(2*D+2)
`else
    localparam integer M=V, ALIGN_ROWS=0
`endif
)(
    input wire clk,rst,load,din,
    // One six-slice gate plan per round. Latch once when gate_valid
    // rises or a new round is due. Retire it with the corresponding
    // physical reports on in_valid && in_ready. Never double issue on
    // a held clock. Probe rows take the same pin path with no gates.
    input wire in_valid,
    output wire in_ready,probe,gate_valid,
    output wire [60*M-1:0] gates,
    input wire [2*M-1:0] in_pins,
    // Physical parity samples for renewable reads. Remaining raw meters
    // use their ordinary local ready/valid interface.
    input wire [3:0] physical_raw,meter_raw,
    input wire meter_valid,source_valid,
    input wire [1:0] source_signs,
    input wire [M-1:0] reader_face,
    output wire source_ready,meter_ready,
`ifdef WALK_LAKE_FLYBY
    output wire [31:0] position,
    output wire contact,
`elsif WALK_LAKE_TURNOUT
    output wire [31:0] position,
    output wire [1:0] on_loop,exiting,
`elsif WALK_LAKE_STRIPS
    // Lab positions at the current acquisition, independent of FIFO age.
    output wire [63:0] position,
    output wire [3:0] walk,
    output wire [1:0] st_row,
    output wire [15:0] st_x,
`endif
    output wire st_valid,
    output wire [1:0] st_kind,
    output wire [4:0] st_addr,
    output wire [G-1:0] st_phase,st_tick,
    output wire [$clog2(READER_DEPTH+1)-1:0] fill,
    output wire [9:0] outframe,
    output wire [4:0] read_bits,
    output wire released,exhausted,aborted,fault,read_valid
);
    wire [1:0] kind;
    wire [3:0] count;
    wire [95:0] ops;
    wire [308:0] seam_layers;
    wire [2:0] seam_excluded;
    wire layer_start,seam_inhibit,seam_ready,seam_fault;
    wire [9:0] row_count;
    wire [2*V-1:0] pins,mapped;
    wire [V-1:0] face;
    wire [G-1:0] phase;
    wire [2:0] bank;
`ifdef WALK_LAKE_FLYBY
    walk_lake_flyby_pins #(.D(D),.NF(NF),.ND(ND)) aperture(
        .physical(in_pins),.late(reader_face),.*
    );
`elsif WALK_LAKE_TURNOUT
    walk_lake_turnout_pins #(.D(D),.NF(NF),.ND(ND)) aperture(
        .physical(in_pins),.late(reader_face),.*
    );
`elsif WALK_LAKE_STRIPS
    walk_lake_strip_pins #(.D(D),.NF(NF),.NW(NW),.ND(ND),.NV(NV)) aperture(
        .physical(in_pins),.late(reader_face),.*
    );
`else
    assign mapped=in_pins;
    assign face=reader_face;
`endif
    wire row_valid,row_ready;
    wire core_fault,core_meter_ready,sample_fault,sample_ready;
    wire [3:0] stored;
    wire pending;
    wire arm=layer_start && kind==2 && ops[5];
    wire consume=pending && core_meter_ready && sample_ready;
    wire [1:0] late={count>1 && ops[23:22]==3,ops[11:10]==3};
    assign meter_ready=core_meter_ready && !pending;
    assign fault=core_fault || sample_fault || seam_fault;
    // At physical completion, seam_ready blocks further FIFO writes.
    // Once empty, the controller alone admits the next row (including
    // memory or probe rows outside a layer). Its vote must see in_valid
    // even on a fault so suppression cannot undo the loss of quorum.
    wire space;
    assign in_ready=space && !rst && !fault;
    assign gate_valid=in_ready && !probe;
    wire step=in_valid && gate_valid;
    walk_lake_samples #(.D(D)) samples(
        .arm(arm),.span(10'd1),.consume(consume),.data(stored),
        .valid(sample_ready),.fault(sample_fault),.*
    );
    walk_lake_reader_input #(.D(D),.DEPTH(READER_DEPTH)) intake(
        .in_pins(mapped),.reader_face(face),
        .buffer_inhibit(seam_ready || fault || rst),.in_ready(space),
        .in_count(10'd1),.*
    );
    walk_lake_system #(.NF(NF),.ND(ND),.D(D),.PHASE(PHASE),.DEPTH(DEPTH),.ALIGN_ROWS(ALIGN_ROWS),.ROM_FILE(ROM_FILE)) core(
        .raw(pending ? stored : meter_raw),
        .meter_valid(pending ? sample_ready : meter_valid),
        .meter_ready(core_meter_ready),.fault(core_fault),.now(),.*
    );
`ifdef WALK_LAKE_FLYBY
    walk_lake_flyby_emitter #(.D(D),.NF(NF),.ND(ND),.STATION_ROM(STATION_ROM)) emitter(
`elsif WALK_LAKE_TURNOUT
    walk_lake_turnout_emitter #(.D(D),.NF(NF),.ND(ND),.STATION_ROM(STATION_ROM)) emitter(
`elsif WALK_LAKE_STRIPS
    walk_lake_strip_emitter #(.D(D),.STATION_ROM(STATION_ROM),
        .NF(NF),.NW(NW),.ND(ND),.NV(NV)) emitter(
`else
    walk_lake_emitter #(.D(D),.STATION_ROM(STATION_ROM)) emitter(
`endif
        .layers(seam_layers),.excluded(seam_excluded),.inhibit(seam_inhibit || sample_fault),
`ifdef WALK_LAKE_SEAM_SKIP
        .span({{G{1'b0}},1'b1}),
`endif
        .ready(seam_ready),.fault(seam_fault),.isolated(),.phase(phase),.bank(bank),
        .max_span(),.live(),.zz(),.xx(),.init_x(),.init_z(),.read_x(),.read_z(),
        .opening(),.split(),.guard(),.guard_last(),.issue(),.*
    );
endmodule
`endif
`endif
`endif
`endif
