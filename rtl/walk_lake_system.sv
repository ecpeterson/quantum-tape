// One word covers all controller decisions, public and decoder-facing
// strobes and sign masks. Include local state used by the observation port
// so the co-simulator never follows an arbitrary replica after an upset.
typedef struct packed {
    logic align_request;
    logic row_ready,source_ready,meter_ready,layer_start,probe;
    logic [1:0] kind;
    logic [3:0] count;
    logic [95:0] ops;
    logic [31:0] now;
    logic [9:0] outframe;
    logic [4:0] read_bits;
    logic [3:0] mid;
    logic [1:0] mid_dest;
    logic exhausted,aborted,done,program_fault,io_fault;
    logic [3:0] state;
    logic [9:0] remaining,span;
    logic accept,invalid,enter,settle;
    logic [83:0] source_word,clear_mask;
    logic begin_block,at_dock,head,head_valid,check_valid,inverse;
    logic [3:0] req,pc,regs,checks,factory_id,value,correction;
    logic [1:0] attempt,cultivation_limit;
    logic [4:0] route;
    logic [5:0] block_index;
    logic [13:0] factory_packet,prepared;
    logic [10:0] data_packet;
    logic [9:0] data_frame,known_frame;
    logic prefetched;
} walk_lake_command;

// Each engine owns its serial receiver, resident program, schedule ROM,
// geometry sequencer and both frame registers. Only raw local inputs,
// detector handshakes and settled decoder signs are common to all copies.
module walk_lake_control #(
    parameter integer D=7, ALIGN_ROWS=0, DATA_PHASE=0,
    parameter ROM_FILE="build/walk_lake_layers.hex",
    localparam integer SLOT=328, REV=7*(2*D+2)
) (
    input wire clk,rst,load,din,row_valid,has_hits,
    input wire [9:0] row_count,
    input wire source_valid,
    input wire [1:0] source_signs,
    input wire meter_valid,
    input wire [3:0] raw,
    input wire busy,active,can_push,rejected,
    input wire [83:0] signs,
    output wire walk_lake_command command
);
    wire row_ready,source_ready,meter_ready,layer_start,probe;
    wire [1:0] kind;
    wire [3:0] count;
    wire [95:0] ops;
    reg [31:0] now;
    wire [9:0] outframe;
    wire exhausted,aborted;
    localparam [3:0] ISSUE=0, SELECT=1, RUNWAY=2, OPEN=3, WALK=4, CLOSE=5,
        FOLD=6, PAD=7, MEMORY=8, PROBE=9, FINAL=10, RETIRE=11, STOP=12, ALIGN=13;
    reg [3:0] state;
    reg [9:0] remaining;
    reg walked;
    wire ready,done,head,head_valid,check_valid,inverse,is_last,program_fault;
    wire [3:0] req,pc,regs,checks;
    wire [1:0] attempt;
    wire [4:0] route;
    wire [5:0] block_index;
    wire [3:0] value,correction;
    wire read_all=block_index==42;
    wire h_gate=route==31 && block_index<42;
    wire take_t=block_index==43;
    wire herald=block_index==47;
    wire [1:0] cultivation_limit;
    wire cultivated=|cultivation_limit;
    // A ROM alone is not enough. Only admit these headers on the
    // protected d=7 forward device with the full fast split guard.
`ifndef WALK_LAKE_CULTIVATION
    localparam CULTIVATION=0;
`elsif WALK_LAKE_SHORT_SPLIT
    localparam CULTIVATION=0;
`elsif WALK_LAKE_FAST
`ifdef WALK_LAKE_FLYBY
`ifdef WALK_LAKE_PROTECTED
    localparam CULTIVATION=(D==7);
`else
    localparam CULTIVATION=0;
`endif
`else
    localparam CULTIVATION=0;
`endif
`else
    localparam CULTIVATION=0;
`endif
    wire mid_measure=block_index==44;
    wire [3:0] mid;
    wire [1:0] mid_dest;
    wire measure=read_all || herald || (block_index>=2 && block_index<=30 && !block_index[0]) ||
                 block_index==33 || block_index==46;
    wire advance=state==RETIRE && (meter_valid || !measure);
    wire begin_block=state==ISSUE && ready;
    // A long acquisition has no ordinary FOLD. Finish the outstanding
    // memory rows, then stop before consuming a herald or issuing a retry.
    wire lap_end=herald && state==MEMORY && !busy && remaining==0;
    wire abort=rejected && (state==FOLD || state==FINAL || lap_end);
    walk_lake_program #(.CULTIVATION(CULTIVATION)) control(
        .clk(clk),.rst(rst),.load(load),.din(din),.advance(advance),.abort(abort),
        .mid_in(value[0]),.mid(mid),.mid_dest(mid_dest),
        .head_in(value[0]),.checks_in(value),.ready(ready),.fault(program_fault),
        .done(done),.exhausted(exhausted),.aborted(aborted),.req(req),.pc(pc),
        .regs(regs),.block_index(block_index),.attempt(attempt),.route(route),
        .inverse(inverse),.is_last(is_last),.cultivation_limit(cultivation_limit),
        .head(head),.head_valid(head_valid),
        .checks(checks),.check_valid(check_valid)
    );

    wire valid,early,finished,dock;
    wire [83:0] clear_mask;
    wire [3:0] factory_id;
    wire [13:0] factory_delta;
    wire [10:0] data_delta;
    wire at_dock=state==SELECT && early;
    wire choose=at_dock && meter_valid;
    // Route 31 is a standalone H4. Each non-preparation layer
    // contributes one raw meter. The decoder supplies a separate sign.
    // Terminal readout transfers D0..D3 on FOLD and D4 on RETIRE
    // over the same four local meter pins. A waiting cycle is inert.
    // The transfer also issues factory operations. Only its three
    // D-lane measurements use this raw port. Capture them in order.
    reg data_meter;
    integer m;
    always @* begin
        data_meter=0;
        for(m=0;m<8;m=m+1)
            if(m<count && kind!=0 && ops[12*m+:5]>=14) data_meter=1;
    end
    wire fold_meter=state==FOLD && !rejected &&
        (read_all || ((h_gate || take_t || mid_measure) && data_meter));
    wire fold=state==FOLD && !rejected && (!fold_meter || meter_valid);
    wire next_layer=choose || fold;
    reg [5:0] h_record;
    reg [10:0] data_packet;
    reg [3:0] read_low;
    reg [4:0] read_bits;
    wire [4:0] read_flip=(route & outframe[9:5]) | (~route & outframe[4:0]);
    // Reuse the raw shift register. For TAKE the old D4 read
    // drops out, leaving the ZZ bit first and the X bit second.
    wire [3:0] frame_raw=take_t ? {2'b0,h_record[0],h_record[1]} :
        mid_measure ? {3'b0,h_record[0]} : h_gate ?
        {1'b0,^h_record[1:0],^h_record[3:2],^h_record[5:4]} :
        (meter_valid ? raw : 4'd0);
    wire prefetched;
    reg hot;
    reg [1:0] station_frame;
    always @(posedge clk) begin
        if(rst) begin hot<=0; h_record<=0; read_low<=0; read_bits<=0; station_frame<=0; end
        else begin
            if(advance && herald && raw[0]) station_frame<=raw[2:1];
            if(advance && block_index==0) hot<=prefetched;
            if(begin_block) h_record<=0;
            else if(fold_meter && meter_valid) begin
                if(read_all) read_low<=raw;
                else h_record<={h_record[4:0],raw[0]};
            end
            if(advance && read_all)
                read_bits<={raw[0],read_low} ^ read_flip ^ data_packet[4:0];
        end
    end
    // Reserve a fresh alignment interval only after the real branch is
    // selected. The decoded layer stays in the ROM until FOLD.
    reg aligned;
    reg vertical;
    integer bridge;
    always @* begin
        vertical=0;
        for(bridge=0;bridge<8;bridge=bridge+1)
            if(bridge<count && ops[12*bridge+10]) vertical=1;
    end
    wire align_request=ALIGN_ROWS!=0 && state==SELECT && valid &&
                       kind==1 && vertical && !aligned;
`ifdef WALK_LAKE_FLYBY
    // W5 starts at 6 of 8 and D5 at 5 + DATA_PHASE of 9. Adding
    // eight pitches preserves the factory position and moves D back
    // one panel modulo nine. Only acquired rounds advance now.
    localparam integer PITCH=2*D+2, PERIOD=72*PITCH,
        TARGET=((58+8*DATA_PHASE)%72)*PITCH;
    localparam [3:0] PORT_WAIT=14;
    wire port_joint=kind==1 && count==1 && ops[11:0]=={2'd1,5'd19,5'd12};
    wire [31:0] port_phase=now%PERIOD;
    wire [31:0] port_wait=(port_phase<=TARGET ? TARGET : TARGET+PERIOD)-port_phase;
    wire waiting=port_joint && port_wait!=0;
    wire [9:0] join_rows=port_joint ? PITCH : SLOT;
    wire idle_walk=state==PORT_WAIT;
`else
    wire waiting=0, idle_walk=0;
    wire [9:0] join_rows=SLOT;
`endif
`ifdef WALK_LAKE_FAST
    wire compact;
    walk_lake_timing timing(.kind(kind),.count(count),.ops(ops),.compact(compact));
    localparam integer LAUNCH_ROWS=2*D+2;
`else
    wire compact=0;
    localparam integer LAUNCH_ROWS=SLOT;
`endif
    assign layer_start=state==SELECT && valid && !align_request && !waiting;
    always @(posedge clk) begin
        if(rst || layer_start) aligned<=0;
        else if(state==ALIGN && !busy && remaining==0) aligned<=1;
    end
    assign meter_ready=fold_meter || at_dock || (state==RETIRE && measure);
    reg [83:0] reader_word;
    walk_lake_layers #(.ROM_FILE(ROM_FILE)) layers(
        .clk(clk),.rst(rst),.begin_block(begin_block),.next_layer(next_layer),
        .block_index(block_index),.route(route),.inverse(inverse),.head(head),.checks(checks),
        .prefetched(block_index==1 ? hot : prefetched),.cultivated(cultivated),
        .dock(dock),.signs(signs ^ reader_word),
        .factory_id(factory_id),.valid(valid),.early(early),.finished(finished),
        .kind(kind),.count(count),.ops(ops),.factory_signs(factory_delta),
        .data_signs(data_delta),.clear_mask(clear_mask)
    );

    reg [13:0] factory_packet;
    wire [9:0] data_frame,known_frame;
    wire [13:0] prepared;
    wire frame_issue = begin_block && block_index==45;
    walk_lake_frames #(.EARLY_WHEN(1)) frames(
        .clk(clk),.rst(rst),.advance(advance),.block_index(block_index),
        .route(route),.factory_packet(factory_packet),.data_packet(data_packet),
        .raw(frame_raw),.early(choose || frame_issue),.inverse(inverse),.cultivated(cultivated),
        .correction(correction),
        .value(value),.dock(dock),.data_frame(data_frame),.known_frame(known_frame),
        .outframe(outframe),.prepared(prepared),.prefetched(prefetched),
        .head(),.checks()
    );

    // Only one stationary T/Y launch can occur in a layer of this ROM.
    reg has_source, has_reader;
    reg [83:0] source_word, reader_input;
    reg reader_returned;
    integer i;
    always @* begin
        has_source=0; has_reader=0;
        source_word=0; reader_input=0;
        for(i=0;i<8;i=i+1)
            if(i<count && kind==0 && ops[12*i+:12]==12'h820) begin
                // Frame latched from the local herald, not a second
                // T-state launch. The outgoing CSS face uses F0 pins.
                source_word[1:0]=station_frame;
            end else if(i<count && kind==0 && ops[12*i+11]) begin
                has_source=1;
                source_word[3*ops[12*i+:5]+:2]=source_valid ? source_signs : 2'd0;
            end else if(i<count && kind==2 && ops[12*i+10+:2]==3) begin
                has_reader=1;
                reader_input[3*ops[12*i+:5]+:2]=source_signs;
            end
    end
    // Stop the decoder clock at the final expansion E until the local
    // reader supplies its two correction signs. The first row after
    // this handshake XORs the reader comparisons into the pending face.
    // No geometry re-entry, no change of epoch, no temporal wall on Y.
    wire before_reader=state==WALK && has_reader && !reader_returned;
    // The stationary reader holds both footprints for one pitch.
    // After that, the fresh Z preparation gets its full H rounds.
    wire [9:0] guard_rows=SLOT+(has_reader && ops[5] ? 2*D+2 : 0);
    wire [9:0] span=before_reader ? remaining-guard_rows : remaining;
    wire at_reader=before_reader && remaining==guard_rows;
    always @(posedge clk) begin
        // A fused read has no subsequent preparation layer. Consume the
        // reader correction on FOLD only, never on the survivor packet.
        if(rst || layer_start || fold) begin reader_returned<=0; reader_word<=0; end
        else if(at_reader && source_ready && source_valid) begin
            reader_returned<=1; reader_word<=reader_input;
        end
    end
    reg io_fault;
    assign source_ready=(state==OPEN && has_source) || (at_reader && !busy);
    assign probe=state==PROBE;
    assign row_ready=(state==WALK || state==MEMORY || state==ALIGN || idle_walk || state==RUNWAY || probe) &&
                     span!=0 && can_push;
    wire accept=row_ready && row_valid;
    wire enter=state==OPEN && (!has_source || source_valid);
    wire settle=fold || state==FINAL;
    wire invalid=row_count==0 || row_count>span ||
                 (row_count!=1 && (busy || active || has_hits));
    // In strip mode there is no joint revolution. All layer durations
    // are even and the next request may start at this comparison cut.
    wire [9:0] pad_rounds=ALIGN_ROWS!=0 ? REV : REV-now%REV;
    always @(posedge clk) begin
        if(rst) begin
            state<=ISSUE; now<=0; remaining<=0; io_fault<=0; walked<=0;
            factory_packet<=0; data_packet<=0;
        end else if(accept) begin
            if(invalid) begin io_fault<=1; state<=STOP; end
            else begin remaining<=remaining-row_count; now<=now+row_count; end
        end else case(state)
            ISSUE: if(ready) begin
                factory_packet<=0; data_packet<=0; walked<=0;
                // Previous FINAL has already folded every survivor. No new
                // rows arrive during a frame XOR. Only the last instruction
                // still has to run the independent terminal probe.
                if(herald) begin
                    // One fixed eight-panel lap. D/V keep walking. No
                    // decoder FINAL at retry or before PORT's data WAIT.
                    remaining<=8*(2*D+2); state<=MEMORY;
                end else state<=block_index==45 && !is_last ? RETIRE : SELECT;
            end else if(done) begin
                // Keep the same terminal diagnostic on exhaustion. There is
                // no consumer or released word on this path.
                if(exhausted) begin remaining<=1+2*SLOT; state<=PROBE; end
                else state<=STOP;
            end
            SELECT: if(valid) begin
                walked<=1;
`ifdef WALK_LAKE_FLYBY
                // Split only the memory command when it exceeds the
                // 10-bit counter. Re-evaluate the residue on every cut.
                if(waiting) begin
                    remaining<=port_wait>1022 ? 10'd1022 : port_wait[9:0];
                    state<=PORT_WAIT;
                end else
`endif
                if(align_request) begin remaining<=ALIGN_ROWS; state<=ALIGN; end
                else if(has_source) begin remaining<=LAUNCH_ROWS; state<=RUNWAY; end
                else state<=OPEN;
            end else if(finished) state<=PAD;
`ifdef WALK_LAKE_FLYBY
            PORT_WAIT: if(!busy && remaining==0) state<=SELECT;
`endif
            ALIGN: if(!busy && remaining==0) state<=SELECT;
            RUNWAY: if(!busy && remaining==0) state<=OPEN;
            OPEN: if(enter) begin
                remaining<=kind==0 ? SLOT : join_rows+guard_rows-(compact ? SLOT/2 : 0);
                state<=WALK;
            end
            WALK: if(!busy && remaining==0) state<=CLOSE;
            CLOSE: state<=FOLD;
            FOLD,FINAL: if(abort) state<=STOP;
            else if(settle) begin
                factory_packet<=factory_packet^factory_delta;
                data_packet<=data_packet^data_delta;
                state<=state==FINAL ? RETIRE : SELECT;
            end
            // A standalone Pauli-frame XOR needs control clocks only.
            PAD: if((!walked && block_index!=45) || pad_rounds!=REV) begin
                remaining<=walked ? pad_rounds : SLOT;
                walked<=1; state<=MEMORY;
            end else if(is_last) begin
                remaining<=1+2*SLOT; state<=PROBE;
            end else state<=FINAL;
            MEMORY: if(!busy && remaining==0)
                state<=abort ? STOP : herald ? RETIRE : PAD;
            PROBE: if(!busy && remaining==0) state<=exhausted ? STOP : FINAL;
            RETIRE: if(advance) state<=ISSUE;
            default: state<=STOP;
        endcase
    end

    // Never compare the unqualified payload of an idle input port.
    assign command.align_request=align_request;
    assign command.row_ready=row_ready;
    assign command.source_ready=source_ready;
    assign command.meter_ready=meter_ready;
    assign command.layer_start=layer_start;
    assign command.probe=probe;
    assign command.kind=kind;
    assign command.count=count;
    assign command.ops=ops;
    assign command.now=now;
    assign command.outframe=outframe;
    assign command.read_bits=read_bits;
    assign command.mid=mid;
    assign command.mid_dest=mid_dest;
    assign command.exhausted=exhausted;
    assign command.aborted=aborted;
    assign command.done=done;
    assign command.program_fault=program_fault;
    assign command.io_fault=io_fault;
    assign command.state=state;
    assign command.remaining=remaining;
    assign command.span=span;
    assign command.accept=accept;
    assign command.invalid=accept && invalid;
    assign command.enter=enter;
    assign command.settle=settle;
    assign command.source_word=source_word;
    assign command.clear_mask=clear_mask;
    assign command.begin_block=begin_block;
    assign command.at_dock=at_dock;
    assign command.head=head;
    assign command.head_valid=head_valid;
    assign command.check_valid=check_valid;
    assign command.inverse=inverse;
    assign command.req=req;
    assign command.pc=pc;
    assign command.regs=regs;
    assign command.checks=checks;
    assign command.factory_id=factory_id;
    assign command.value=value;
    assign command.correction=correction;
    assign command.attempt=attempt;
    assign command.cultivation_limit=cultivation_limit;
    assign command.route=route;
    assign command.block_index=block_index;
    assign command.factory_packet=factory_packet;
    assign command.prepared=prepared;
    assign command.data_packet=data_packet;
    assign command.data_frame=data_frame;
    assign command.known_frame=known_frame;
    assign command.prefetched=prefetched;
endmodule

// Closed-loop controller for the padded two-ring experiment.
// The host loads one sequence. Detector rows, source signs and raw meters
// are local inputs; no decisions, geometry or packet signs are host inputs.
// Each ready/valid handshake transfers its input on one edge. row_count=1 for
// normal streaming. A run of known zeros may skip time only when quiescent.
module walk_lake_system #(
    parameter integer D=7, PHASE=0, DEPTH=2, ALIGN_ROWS=0, NF=8, ND=9, DATA_PHASE=0,
    parameter ROM_FILE="build/walk_lake_layers.hex",
    localparam integer N=D*((D+1)/2)
) (
    input wire clk,rst,load,din,
    input wire row_valid,
    input wire [9:0] row_count,
`ifdef WALK_LAKE_PINS
`ifdef WALK_LAKE_REPORTS
    input wire [56*(D+1)*(D+1)-1:0] reports,
    input wire [28*(D+1)*(D+1)-1:0] boundary,
`else
    input wire [56*(D+1)*(D+1)-1:0] pins,
`endif
`else
    input wire [56*N-1:0] hits,
`endif
    input wire source_valid,
    input wire [1:0] source_signs,
    input wire meter_valid,
    input wire [3:0] raw,
    output wire row_ready,source_ready,meter_ready,
`ifdef WALK_LAKE_CULTIVATION
    // Local, voted start and attempt limit for the F7/F0 appliance.
    output wire cultivation_start,
    output wire [1:0] cultivation_limit,
`endif
    output wire [1:0] kind,
    output wire [3:0] count,
    output wire [95:0] ops,
    output wire layer_start,probe,
    output wire [31:0] now,
    output wire [9:0] outframe,
    output wire read_valid,
    output wire [4:0] read_bits,
`ifdef WALK_LAKE_PROTECTED
    // Separate internal rails to the physical seam receivers. These
    // bypass the decoder clock and add no serial-program input pins.
    output wire [308:0] seam_layers,
    output wire [2:0] seam_excluded,
    output wire seam_inhibit,
    input wire seam_ready,seam_fault,
`endif
    output wire released,exhausted,aborted,fault
);
    localparam [3:0] ISSUE=0, SELECT=1, RUNWAY=2, OPEN=3, WALK=4, CLOSE=5,
        FOLD=6, PAD=7, MEMORY=8, PROBE=9, FINAL=10, RETIRE=11, STOP=12, ALIGN=13;
`ifdef WALK_LAKE_FLYBY
    initial if(NF!=8 || ND!=9 || ALIGN_ROWS!=0 || DATA_PHASE<0 || DATA_PHASE>=ND)
        $fatal(1,"forward aperture requires 8/9 panels, a valid reset panel and no parking");
`else
    initial if(DATA_PHASE!=0) $fatal(1,"computer reset panel requires forward aperture");
`endif
    wire busy,active,can_push,rejected,received,geometry_fault;
    wire [83:0] signs;
    wire [3:0] reached;
    wire [7:0] recharted;
    wire walk_lake_command cmd,local_cmd;
`ifdef WALK_LAKE_PINS
    wire [56*N-1:0] comparison;
    wire pin_pending;
    // Skip validation must see pending physical parities even if they
    // would cancel on this edge. Avoid feedback through accept/invalid.
`ifdef WALK_LAKE_REPORTS
    localparam integer M=28*(D+1)*(D+1);
    wire has_hits=(|reports) || (|boundary) || pin_pending;
    wire [2*M-1:0] reduced;
    // Source output signs, initial patch constraints and the ideal
    // terminal probe are local check parities at the incoming cut.
    wire [2*M-1:0] pins=reduced ^ {{M{1'b0}},boundary};
    walk_lake_readout #(.D(D)) extract(
        .now(local_cmd.now),.walk(local_cmd.state==WALK),
        .remaining(local_cmd.remaining),.kind(local_cmd.kind),
        .count(local_cmd.count),.ops(local_cmd.ops),
        .reports(reports),.pins(reduced)
    );
`else
    wire has_hits=(|pins) || pin_pending;
`endif
    walk_lake_pins #(.D(D)) detectors(
        .clk(clk),.rst(rst),.accept(local_cmd.accept && !local_cmd.invalid),
        .walk(local_cmd.state==WALK),.now(local_cmd.now),
        .remaining(local_cmd.remaining),.kind(local_cmd.kind),
        .count(local_cmd.count),.ops(local_cmd.ops),.pins(pins),
        .hits(comparison),.pending(pin_pending)
    );
`else
    wire [56*N-1:0] comparison=hits;
    wire has_hits=|hits;
`endif
    wire control_lost,interlock;
    localparam integer WIDTH=$bits(walk_lake_command);
`ifdef WALK_LAKE_PROTECTED
    localparam integer COPIES=3;
    reg [2:0] control_bad;
`else
    localparam integer COPIES=1;
    wire [2:0] control_bad=0;
`endif
    // Physical builds must also preserve and separate the replicas and
    // their links at placement. The voters and interlock are trusted.
    generate for(genvar g=0;g<COPIES;g=g+1) begin: replica
        wire [WIDTH-1:0] word;
        (* keep_hierarchy="yes", dont_touch="yes" *)
        walk_lake_control #(.D(D),.ALIGN_ROWS(ALIGN_ROWS),.ROM_FILE(ROM_FILE),
                            .DATA_PHASE(DATA_PHASE)) engine(
            .clk(clk),.rst(rst),.load(load),.din(din),
            .row_valid(row_valid),.row_count(row_count),.has_hits(has_hits),
            .source_valid(source_valid),.source_signs(source_signs),
            .meter_valid(meter_valid),.raw(raw),.busy(busy),.active(active),
            .can_push(can_push),.rejected(rejected),.signs(signs),.command(word)
        );
        (* keep="yes", dont_touch="yes" *) wire [WIDTH-1:0] external_rail;
        (* keep="yes", dont_touch="yes" *) wire [WIDTH-1:0] decoder_rail;
        assign external_rail=word;
        assign decoder_rail=word;
`ifdef WALK_LAKE_PROTECTED
        wire walk_lake_command issue=external_rail;
        assign seam_layers[103*g+:103]={issue.layer_start,
            issue.align_request ? 2'd3 : issue.kind,issue.count,issue.ops};
`endif
    end endgenerate

`ifdef WALK_LAKE_PROTECTED
    wire [WIDTH-1:0] external_word,decoder_word;
    wire [2:0] external_pairs,decoder_pairs;
    (* keep_hierarchy="yes", dont_touch="yes" *)
    walk_lake_control_vote #(.WIDTH(WIDTH)) issue_vote(
        .a(replica[0].external_rail),.b(replica[1].external_rail),
        .c(replica[2].external_rail),.bad(control_bad),
        .pairs(external_pairs),.word(external_word)
    );
    (* keep_hierarchy="yes", dont_touch="yes" *)
    walk_lake_control_vote #(.WIDTH(WIDTH)) decoder_vote(
        .a(replica[0].decoder_rail),.b(replica[1].decoder_rail),
        .c(replica[2].decoder_rail),.bad(control_bad),
        .pairs(decoder_pairs),.word(decoder_word)
    );

    // The same pair must agree at both consumers. Mask a dissenting
    // replica until reset, even if its outputs later rejoin the others.
    // Suppress both destinations on the first bad edge, before latching
    // loss of agreement. No voted state is fed back into a replica.
    wire [2:0] pairs=external_pairs & decoder_pairs;
    wire [2:0] agreed={pairs[1] || pairs[2],pairs[0] || pairs[2],
                       pairs[0] || pairs[1]};
    reg lost;
    assign control_lost=lost || !(|pairs) || external_word!=decoder_word;
    always @(posedge clk) begin
        if(rst) begin lost<=0; control_bad<=0; end
        else if(control_lost) lost<=1;
        else control_bad<=~agreed;
    end
    // A separate counter at the unbuffered acquisition edge must have
    // finished both the active extraction and the split guard by CLOSE.
    // A disagreement here is a broken calendar, not a normal FIFO stall.
    // Check before filtering the command. Feed only registered loss
    // back to the seam inhibit line to avoid a combinational loop.
    wire walk_lake_command issued=external_word;
    wire need_ack=issued.align_request || issued.layer_start || issued.state==CLOSE || issued.done;
    wire no_ack=seam_fault || (need_ack && !seam_ready);
    reg seam_lost;
    always @(posedge clk) begin
        if(rst) seam_lost<=0;
        else if(no_ack) seam_lost<=1;
    end
    assign interlock=control_lost || seam_lost || no_ack;
    assign cmd=interlock ? {WIDTH{1'b0}} : external_word;
    assign local_cmd=interlock ? {WIDTH{1'b0}} : decoder_word;
    // The physical trajectory quorum must include a pair that agrees
    // on both controller paths on this edge. agreed already excludes
    // every controller isolated on an earlier edge.
    assign seam_excluded=~agreed;
    assign seam_inhibit=control_lost || seam_lost || issued.program_fault ||
                         issued.io_fault || geometry_fault;
`else
    assign control_lost=0;
    assign interlock=0;
    assign cmd=replica[0].external_rail;
    assign local_cmd=replica[0].decoder_rail;
`endif

    // Public handshake and observation point after endpoint agreement.
    assign row_ready=cmd.row_ready;
    assign source_ready=cmd.source_ready;
    assign meter_ready=cmd.meter_ready;
`ifdef WALK_LAKE_CULTIVATION
    assign cultivation_start=cmd.begin_block && cmd.block_index==47 && cmd.attempt==0;
    assign cultivation_limit=cmd.cultivation_limit;
`endif
    assign layer_start=cmd.layer_start;
    assign probe=cmd.probe;
    assign kind=cmd.kind;
    assign count=cmd.count;
    assign ops=cmd.ops;
    assign now=cmd.now;
    assign read_valid=released && cmd.block_index==42;
    assign read_bits=read_valid ? cmd.read_bits : 5'd0;
    assign outframe=read_valid ? 10'd0 : cmd.outframe;
    assign exhausted=cmd.exhausted;
    assign aborted=cmd.aborted;
    wire done=cmd.done;
    wire program_fault=cmd.program_fault;
    wire io_fault=cmd.io_fault;
    wire [3:0] state=interlock ? STOP : cmd.state;
    // Largest compressed input interval that stays before the next handshake.
    wire [9:0] remaining=cmd.span;
    wire accept=cmd.accept;
    wire invalid=cmd.invalid;
    wire enter=cmd.enter;
    wire settle=cmd.settle;
    wire [83:0] source_word=cmd.source_word;
    wire [83:0] clear_mask=cmd.clear_mask;
    wire begin_block=cmd.begin_block;
    wire at_dock=cmd.at_dock;
    wire head=cmd.head;
    wire head_valid=cmd.head_valid;
    wire check_valid=cmd.check_valid;
    wire inverse=cmd.inverse;
    wire [3:0] req=cmd.req;
    wire [3:0] pc=cmd.pc;
    wire [3:0] regs=cmd.regs;
    wire [3:0] mid=cmd.mid;
    wire [1:0] mid_dest=cmd.mid_dest;
    wire [3:0] checks=cmd.checks;
    wire [3:0] factory_id=cmd.factory_id;
    wire [3:0] value=cmd.value;
    wire [3:0] correction=cmd.correction;
    wire [1:0] attempt=cmd.attempt;
    wire [4:0] route=cmd.route;
    wire [5:0] block_index=cmd.block_index;
    wire [13:0] factory_packet=cmd.factory_packet;
    wire [13:0] prepared=cmd.prepared;
    wire [10:0] data_packet=cmd.data_packet;
    wire [9:0] data_frame=cmd.data_frame;
    wire [9:0] known_frame=cmd.known_frame;
    wire prefetched=cmd.prefetched;

`ifdef WALK_LAKE_SPATIAL
    // Fixed physical comparison ports, one FIFO stripe at each station.
    walk_lake_spatial #(.NF(NF),.ND(ND),.D(D),.PHASE(PHASE),.DEPTH(DEPTH),
                        .DATA_PHASE(DATA_PHASE)) decoder(
        .clk(clk),.rst(rst),.enter(local_cmd.enter),.leave(local_cmd.state==CLOSE),
        .settle(local_cmd.settle),.accept(local_cmd.accept && !local_cmd.invalid),
        .probe(local_cmd.probe),.now(local_cmd.now),
        .row_count(row_count),.can_push(can_push),.geometry_fault(geometry_fault),
`else
    assign can_push=!busy;
    assign geometry_fault=0;
    wire tick=local_cmd.accept && !local_cmd.invalid && row_count==1;
    walk_lake_decoder #(.D(D),.PHASE(PHASE)) decoder(
        .clk(clk),.rst(rst),.enter(local_cmd.enter),.leave(local_cmd.state==CLOSE),
        .settle(local_cmd.settle),.tick(tick),.now(busy ? local_cmd.now-1'b1 : local_cmd.now),
`endif
        .kind(local_cmd.kind),.count(local_cmd.count),.ops(local_cmd.ops),
        .source_word(local_cmd.source_word),
        .clear_mask(local_cmd.clear_mask),.hits(comparison),.busy(busy),.active(active),
        .rejected(rejected),.signs(signs),.recharted(recharted),
        .reached(reached),.received(received)
    );
    assign fault=interlock || program_fault || io_fault || geometry_fault;
    assign released=done && !fault && !aborted && !exhausted && !rejected;
endmodule
