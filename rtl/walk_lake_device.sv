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
`ifdef WALK_LAKE_CULTIVATION
// Keep the six-slice acquisition counter and both handoff strobes
// independent on each rail. Neither the report nor the CSS mask is
// copied here. Both remain on the protected station's output register.
module walk_lake_cultivation_phase(
    input wire clk,rst,start,substep,step,cut,consume,accepted,last,
    output wire [5:0] state
);
    reg [2:0] slice;
    reg serving,reply,handoff;
    assign state={slice,serving,reply,handoff};
    always @(posedge clk) begin
        if(rst) begin serving<=0; slice<=0; reply<=0; handoff<=0; end
        else begin
            if(start) serving<=1;
            if(substep) slice<=slice+1'b1;
            if(step) begin slice<=0; handoff<=0; end
            if(cut) reply<=1;
            if(consume) begin
                reply<=0;
                serving<=!(accepted || last);
                handoff<=accepted;
            end
        end
    end
endmodule
`endif
module walk_lake_device #(
    parameter integer D=7, PHASE=0, DEPTH=2, READER_DEPTH=64,
    parameter integer NF=8,NW=7,ND=9,NV=10,DATA_PHASE=0,
    parameter ROM_FILE="walk_lake_layers.hex", STATION_ROM="walk_lake_station.hex",
`ifdef WALK_LAKE_CULTIVATION
    parameter CULT_GATES="cultivation_gates.hex", CULT_TAPS="cultivation_taps.hex",
              CULT_MASKS="cultivation_masks.hex",
`endif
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
`ifdef WALK_LAKE_CULTIVATION
    // F7 then F0, 5 bits per physical site. While cult_ready, present
    // the indicated sublayer and return its reports on cult_valid.
    // Six such handshakes execute alongside the held walking plan,
    // followed by one in_ready/in_valid handshake to retire the round.
    input wire cult_valid,
    input wire [255:0] cult_pins,
    output wire cult_ready,
    output wire [2:0] cult_slice,
    output wire [1279:0] cult_gates,
`endif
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
    wire core_fault,core_meter_ready,sample_fault,sample_ready;
    wire [3:0] stored;
    wire pending;
    wire step=in_valid && in_ready && !probe;
`ifdef WALK_LAKE_CULTIVATION
    wire cultivation_start;
    wire [1:0] cultivation_limit;
    wire [1279:0] commands;
    wire cut,accepted,last,station_bad;
    wire [1:0] frame;
    wire [47:0] station_face;
    wire [63:0] mask;
    wire [2:0] slice;
    wire serving,reply,handoff;
    wire consume_reply=serving && core_meter_ready && reply;
    assign cult_ready=serving && gate_valid && !cut && !reply && slice<6;
    assign cult_slice=cult_ready ? slice : 3'd0;
    assign cult_gates=cult_ready ? commands : 1280'd0;
    wire substep=cult_valid && cult_ready;
    walk_lake_cultivator #(.GATES(CULT_GATES),.TAPS(CULT_TAPS),.MASKS(CULT_MASKS)) station(
        .clk(clk),.rst(rst),.start(cultivation_start),.step(substep),
        .limit({6'd0,cultivation_limit}),.pins(cult_pins),.gates(commands),
        .valid(cut),.accepted(accepted),.exhausted(last),.fault(station_bad),
        .frame(frame),.face(station_face),.tick(),.detectors(),.busy(),.isolated()
    );
    // A stalled final acquisition cannot lose the one-cycle valid.
    // Vote registered state only. Neither ready nor valid feeds the
    // voter combinationally, even if outstanding reports are held.
    wire [5:0] trajectory[0:2];
    for(genvar g=0;g<3;g=g+1) begin: acquisition
        (* keep_hierarchy="yes", dont_touch="yes" *)
        walk_lake_cultivation_phase track(
            .clk(clk),.rst(rst),.start(cultivation_start),.substep(substep),.step(step),
            .cut(cut),.consume(consume_reply),.accepted(accepted),.last(last),
            .state(trajectory[g])
        );
    end
    wire [2:0] pairs;
    reg [2:0] bad;
    walk_lake_control_vote #(.WIDTH(6)) phase_vote(
        .a(trajectory[0]),.b(trajectory[1]),.c(trajectory[2]),
        .bad(bad),.pairs(pairs),.word({slice,serving,reply,handoff})
    );
    wire station_fault=station_bad || !(|pairs);
    always @(posedge clk) begin
        if(rst) bad<=0;
        else bad<=~{pairs[1]||pairs[2],pairs[0]||pairs[2],pairs[0]||pairs[1]};
    end
    walk_lake_cultivator_face expand(.face(station_face),.mask(mask));
    wire [2*M-1:0] physical={in_pins[2*M-1:64],in_pins[63:0] ^ (handoff ? mask : 64'd0)};
    wire allow_row=!serving || slice==6;
    wire [3:0] meter=serving ? {1'b0,frame,accepted} : pending ? stored : meter_raw;
    wire available=serving ? reply : pending ? sample_ready : meter_valid;
    assign meter_ready=core_meter_ready && !pending && !serving;
`else
    wire station_fault=0,allow_row=1;
    wire [2*M-1:0] physical=in_pins;
    wire [3:0] meter=pending ? stored : meter_raw;
    wire available=pending ? sample_ready : meter_valid;
    assign meter_ready=core_meter_ready && !pending;
`endif
`ifdef WALK_LAKE_FLYBY
    walk_lake_flyby_pins #(.D(D),.NF(NF),.ND(ND)) aperture(
        .physical(physical),.late(reader_face),.*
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
    wire arm=layer_start && kind==2 && ops[5];
    wire consume=pending && core_meter_ready && sample_ready;
    wire [1:0] late={count>1 && ops[23:22]==3,ops[11:10]==3};
    assign fault=core_fault || sample_fault || seam_fault || station_fault;
    // At physical completion, seam_ready blocks further FIFO writes.
    // Once empty, the controller alone admits the next row (including
    // memory or probe rows outside a layer). Its vote must see in_valid
    // even on a fault so suppression cannot undo the loss of quorum.
    wire space;
    assign in_ready=space && !rst && !fault && allow_row;
    assign gate_valid=space && !rst && !fault && !probe;
    walk_lake_samples #(.D(D)) samples(
        .arm(arm),.span(10'd1),.consume(consume),.data(stored),
        .valid(sample_ready),.fault(sample_fault),.*
    );
    walk_lake_reader_input #(.D(D),.DEPTH(READER_DEPTH)) intake(
        .in_valid(in_valid && allow_row),.in_pins(mapped),.reader_face(face),
        .buffer_inhibit(seam_ready || fault || rst),.in_ready(space),
        .in_count(10'd1),.*
    );
    walk_lake_system #(.NF(NF),.ND(ND),.D(D),.PHASE(PHASE),.DEPTH(DEPTH),.ALIGN_ROWS(ALIGN_ROWS),
                       .DATA_PHASE(DATA_PHASE),.ROM_FILE(ROM_FILE)) core(
        .raw(meter),.meter_valid(available),
        .meter_ready(core_meter_ready),.fault(core_fault),.now(),.*
    );
`ifdef WALK_LAKE_FLYBY
    walk_lake_flyby_emitter #(.D(D),.NF(NF),.ND(ND),.DATA_PHASE(DATA_PHASE),
                              .STATION_ROM(STATION_ROM)) emitter(
`elsif WALK_LAKE_TURNOUT
    walk_lake_turnout_emitter #(.D(D),.NF(NF),.ND(ND),.STATION_ROM(STATION_ROM)) emitter(
`elsif WALK_LAKE_STRIPS
    walk_lake_strip_emitter #(.D(D),.STATION_ROM(STATION_ROM),
        .NF(NF),.NW(NW),.ND(ND),.NV(NV)) emitter(
`else
    walk_lake_emitter #(.D(D),.STATION_ROM(STATION_ROM)) emitter(
`endif
        .layers(seam_layers),.excluded(seam_excluded),.inhibit(seam_inhibit || sample_fault || station_fault),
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
