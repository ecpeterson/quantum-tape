// Resident d=7, 35-lap factory. WALK_SITE selects walk_site_meter.emit()
// and three alignment rings. Otherwise use walk_meter_rtl.emit(7,narrow=True).
// A comparison advances on a rising edge with ce high. Between those edges
// the local multicast runs on clk. Pulse din on comparison zero after reset.
//
// Three lanes have independent counters, meters, packet/frame logic and J
// registers. Each lane votes the three registered states at its own input.
// The voter at the monitor boundary never feeds a lane. Preserve hierarchy
// and separate the three physical implementations when mapping this design.
// Raw reports, reset, clock/enable and the decoder's answer prior to
// replication are trusted. Each correction port has three separate copies.
typedef struct packed {
    logic [5:0] lap;
    logic [7:0] step, measured_step;
    logic [5:0] active, measured, retired, code;
    logic dispatch, done, frame_done, bad, dout;
    logic [3:0] checks, response;
    logic checked, need_s, y_sign, corrected_a;
    logic [4:0] x, z;
    logic [13:0] raw;
    logic [287:0] outgoing;
} walk_early_state_t;

(* keep_hierarchy = "yes" *)
module walk_early_lane (
    input wire clk, rst, ce, din,
`ifdef WALK_SITE
    input wire [1791:0] bits,
`else
    input wire [506:0] bits,
`endif
    input wire [13:0] correction,
    input wire correction_valid, t_correction, t_correction_valid, flip,
    input walk_early_state_t a, b, c,
    input wire [2:0] source_j,
    output walk_early_state_t stored,
    output logic j,
    output wire [575:0] events,
    output wire [15:0] event_count
);
    localparam [5:0] INIT=14, CHECK=15, S=16, DUMP=17, ACCEPT=18,
                     REJECT=19, WAIT_OUT=20, T_Y=22, PARK=23, NARROW=25,
                     DUMP_ROUTE=29, S_ROUTE=31, NONE=63;
    wire walk_early_state_t q = (a & b) | (b & c) | (c & a);
    walk_early_state_t n;
    wire join_y = (source_j[0] & source_j[1]) | (source_j[1] & source_j[2])
                | (source_j[2] & source_j[0]);
    wire [575:0] detectors;
    wire [15:0] count;
    wire [13:0] packet;
`ifdef WALK_SITE
    wire [1791:0] meter_bits;
    walk_report_ring aligner (.clk(clk), .rst(rst), .ce(ce),
        .step(q.step), .park(q.active == PARK), .bits(bits), .aligned(meter_bits));
`else
    wire [506:0] meter_bits = bits;
`endif
    walk_meter meter (
        .clk(clk), .rst(rst), .valid(ce && q.active != NONE),
        .code(q.active), .step(q.step), .bits(meter_bits),
        .detectors(detectors), .count(count), .packet(packet)
    );

    // At d=7 each open patch contributes 48 checks followed, on the
    // final row, by 48 signs. The resident templates have 0, 1, 5 or 6
    // patches. T+Y carries all six even on discard. Split the two halves
    // at their known boundaries instead of building two barrel shifters.
    wire no_patch = q.measured == REJECT;
    wire one_patch = q.measured == ACCEPT || q.measured == WAIT_OUT ||
                     q.measured == CHECK;
    wire six_patches = q.measured == T_Y;
    wire [15:0] ports = no_patch ? 0 : one_patch ? 48 : six_patches ? 288 : 240;
    wire [287:0] outgoing = no_patch ? 288'b0 :
                            one_patch ? {240'b0,detectors[95:48]} :
                            six_patches ? detectors[575:288] :
                            {48'b0,detectors[479:240]};
    wire [287:0] final_checks = no_patch ? 288'b0 :
                                one_patch ? {240'b0,detectors[47:0]} :
                                six_patches ? detectors[287:0] :
                                {48'b0,detectors[239:0]};
    wire last = q.measured_step == 111;
    assign event_count = q.measured == NONE ? 0 : last ? count - ports : count;
    // walk_meter zero-pads every row. At step zero its leading checks
    // span the predecessor's entire (zero-padded) outgoing vector.
    wire [575:0] incoming = q.measured_step == 0 ? {288'b0,q.outgoing} : 0;
    // At most 400 actual events. Higher bits on final rows are ports.
    wire [575:0] local_checks = last ? {288'b0,final_checks} : {176'b0,detectors[399:0]};
    assign events = q.measured == NONE ? 0 : local_checks ^ incoming;

    // The earlier route has already committed at +49 when we sample the
    // partial T packet at +93. The T packet's outgoing X4 is still unknown.
    // Keep all three copies of J for the multicast and vote independently
    // inside each lane for the local meter and controller.
    always_ff @(posedge clk) begin
        if (rst) j <= 0;
        else if (ce && q.active == T_Y && q.step == 94)
            j <= q.corrected_a ^ q.x[4] ^ flip;
    end

    wire [13:0] signs = q.raw ^ correction;
    wire branch = signs[10] ^ q.x[4];
    wire [4:0] rx = {^q.x[2:0],q.x[4:2],q.x[0]};
    wire [4:0] rz = {q.z[1],q.z[4:3],q.z[2]^q.z[1],q.z[0]^q.z[1]};
    wire [4:0] nx = q.x ^ signs[4:0];
    wire [4:0] nz = q.z ^ signs[9:5];
    wire do_s = q.retired == S_ROUTE;
    wire byproduct = branch ^ q.y_sign;
    wire commit = q.step == 49 && q.retired != NONE && !q.frame_done;
    wire accept = q.checked && q.checks == 0;

    always @* begin
        n = q;
        n.measured = q.active;
        n.measured_step = q.step;
        n.dispatch = 0;
        n.dout = 0;
        if (q.lap == 0 && q.step == 0 && !din) n.bad = 1;
        if (q.lap == 36 && q.step == 0) n.done = 1;
        if (q.step == 111) begin
            n.step = 0;
            if (q.lap < 37) n.lap = q.lap + 1'b1;
            n.retired = q.active;
            n.active = q.active == ACCEPT ? PARK : q.lap >= 35 ? NONE : q.code;
        end else begin
            n.step = q.step + 1'b1;
            if (q.active == PARK && q.step == 6) n.active = NONE;
        end
        if (last && q.measured != NONE) begin
            n.raw = packet;
            n.outgoing = outgoing;
        end

        // Codes are local template selections for the meter. The dock's
        // only adaptive wire during the 15 rotations is the coded J stream.
        if (q.active == T_Y) begin
            if (q.step == 93) begin
                n.corrected_a = packet[10] ^ t_correction;
                if (!t_correction_valid) n.bad = 1;
            end
            if (q.step == 95) begin
                n.dispatch = 1;
                n.code = q.lap == 31 ? (join_y ? S : DUMP)
                                     : (join_y ? S_ROUTE : DUMP_ROUTE);
            end
        end else if (q.lap < 35 && q.step == 50) begin
            n.dispatch = 1;
            case (q.lap)
                 0: n.code = INIT;
                 1: n.code = NARROW;
                32: n.code = CHECK;
                33: n.code = WAIT_OUT;
                34: n.code = accept ? ACCEPT : REJECT;
                default: n.code = T_Y;
            endcase
        end

        // All physical x,b terms were folded into the ten transport signs
        // by walk_meter. The outgoing X frame must not enter this branch.
        if (commit) begin
            if (!correction_valid) n.bad = 1;
            n.x = nx;
            n.z = nz;
            case (q.retired)
                INIT: n.x = 0;
                T_Y: begin
                    // Compare with the action actually installed at the
                    // boundary. The source latches were used at +95 only.
                    if (branch != (q.active == S || q.active == S_ROUTE)) n.bad = 1;
                    n.need_s = branch;
                    n.y_sign = signs[13];
                end
                NARROW, S_ROUTE, DUMP_ROUTE: begin
                    n.x = rx ^ signs[4:0];
                    n.z = rz ^ signs[9:5] ^ {1'b0,do_s & byproduct,3'b0};
                    n.need_s = 0;
                    n.y_sign = 0;
                end
                S, DUMP: begin
                    if (q.retired == S) n.z = nz ^ {byproduct,4'b0};
                    n.need_s = 0;
                    n.y_sign = 0;
                end
                CHECK: begin
                    n.x = {4'b0,~nx[0]};
                    n.z = {4'b0,nz[0]};
                    n.checks = signs[13:10] ^ nz[4:1];
                    n.checked = 1;
                end
                ACCEPT, REJECT: begin
                    if (q.retired == REJECT) begin
                        n.x = 0;
                        n.z = 0;
                    end
                    n.frame_done = 1;
                    n.response = {1'b1,accept,accept & nx[0],accept & nz[0]};
                end
                default: ; // WAIT_OUT retains only the D0 transport signs.
            endcase
        end
        if (q.frame_done && q.step < 4) begin
            n.dout = q.response[3];
            n.response = {q.response[2:0],1'b0};
        end
    end

    always_ff @(posedge clk) begin
        if (rst) begin
            stored <= '0;
            stored.active <= NONE;
            stored.measured <= NONE;
            stored.retired <= NONE;
        end else if (ce) stored <= n;
    end
endmodule

module walk_early_control (
    input wire clk, rst, ce, din,
`ifdef WALK_SITE
    input wire [1791:0] bits,
`else
    input wire [506:0] bits,
`endif
    input wire [41:0] correction,
    input wire [2:0] correction_valid, t_correction, t_correction_valid,
    input wire [2:0] flip_lane,
    output wire [2:0] source_j, lane_fault,
    output wire [2:0] dock_en,
    output wire [23:0] dock_step,
    output wire start_j, disagree,
    output wire commit, fault, done, frame_done, dout, dispatch,
    output wire [5:0] code,
    output wire valid, event_valid,
    output wire [5:0] active, measured, retired,
    output wire [7:0] step, measured_step,
`ifdef WALK_SITE
    input wire [2:0] flip_row,
    output wire [31:0] event_word,
`else
    output wire [575:0] events,
    output wire [15:0] event_count,
`endif
    output wire [13:0] raw, signs,
    output wire [4:0] frame_x, frame_z,
    output wire [3:0] checks,
    output wire need_s, accept
);
    // Use distinct named nets. Some synthesis front ends index an unpacked
    // array of these packed structs as a single vector, losing state bits.
    wire walk_early_state_t a, b, c;
    wire [575:0] rows [0:2];
    wire [15:0] counts [0:2];
    for (genvar k = 0; k < 3; k = k + 1) begin : lanes
        wire walk_early_state_t state;
        if (k == 0) assign a = state;
        if (k == 1) assign b = state;
        if (k == 2) assign c = state;
        (* keep_hierarchy = "yes", dont_touch = "yes" *)
        walk_early_lane lane (
            .clk(clk), .rst(rst), .ce(ce), .din(din), .bits(bits),
            .correction(correction[k*14+:14]), .correction_valid(correction_valid[k]),
            .t_correction(t_correction[k]), .t_correction_valid(t_correction_valid[k]),
            .flip(flip_lane[k]), .source_j(source_j), .j(source_j[k]),
            .a(a), .b(b), .c(c), .stored(state),
            .events(rows[k]), .event_count(counts[k])
        );
    end
    wire walk_early_state_t q = (a & b) | (b & c) | (c & a);
    // Expose three schedule copies so a station can perform its own vote.
    // The identity of the selected branch stays on the local meter side.
    function automatic dock_active(input [5:0] op);
        dock_active = op == 16 || op == 17 || op == 29 || op == 31;
    endfunction
    assign dock_en = {dock_active(c.active),dock_active(b.active),dock_active(a.active)};
    assign dock_step = {c.step,b.step,a.step};
`ifdef WALK_SITE
    wire row_diff;
    walk_event_link uplink (
        .clk(clk), .rst(rst), .ce(ce), .flip_row(flip_row),
        .a({counts[0], rows[0][399:0]}), .b({counts[1], rows[1][399:0]}),
        .c({counts[2], rows[2][399:0]}), .word(event_word), .mismatch(row_diff)
    );
`else
    assign events = (rows[0] & rows[1]) | (rows[1] & rows[2]) | (rows[2] & rows[0]);
    assign event_count = (counts[0] & counts[1]) | (counts[1] & counts[2])
                       | (counts[2] & counts[0]);
    wire row_diff = rows[0] != rows[1] || rows[1] != rows[2] ||
                    counts[0] != counts[1] || counts[1] != counts[2];
`endif
    assign lane_fault = {c.bad,b.bad,a.bad};
    wire different = a != b || b != c || source_j[0] != source_j[1] ||
                     source_j[1] != source_j[2] || row_diff;
    logic seen;
    always_ff @(posedge clk) begin
        if (rst) seen <= 0;
        else if (different) seen <= 1;
    end
    assign disagree = seen || different;

    // Sample start_j and commit before the enabled edge. Observe dispatch,
    // the detector row, committed frame and serial reply after the edge.
    assign step = q.step;
    assign measured_step = q.measured_step;
    assign active = q.active;
    assign measured = q.measured;
    assign retired = q.retired;
    assign valid = active != 63;
    assign event_valid = measured != 63;
    assign code = q.code;
    assign dispatch = q.dispatch;
    assign commit = step == 49 && retired != 63 && !frame_done;
    assign fault = q.bad;
    assign start_j = ce && active == 22 && step == 95 && !fault;
    assign done = q.done;
    assign frame_done = q.frame_done;
    assign dout = q.dout && !fault;
    assign raw = q.raw;
    assign signs = raw ^ ((correction[13:0] & correction[27:14]) |
                          (correction[27:14] & correction[41:28]) |
                          (correction[41:28] & correction[13:0]));
    assign frame_x = q.x;
    assign frame_z = q.z;
    assign checks = q.checks;
    assign need_s = q.need_s;
    assign accept = q.checked && checks == 0;
endmodule
