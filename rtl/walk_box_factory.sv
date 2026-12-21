// Distance-seven, guarded subset of the revised 35-lap machine.
// One external start pulse. 'bits' is the packed measurement bus, sampled
// at the end of phase five. Unsupported hits invalidate the job and inhibit
// the serial response. Silent faults cannot be recognized by this guard.
// Generate the three tile modules and the static pin map with
// python -m php.walk_box_feedback. Use the packed walk_meter build.
module walk_box_factory(
    input wire clk, rst, din,
    input wire [506:0] bits,
    output logic [2:0] phase,
    output wire ce, fault, dout, frame_done,
    output wire [5:0] active, retired,
    output wire [7:0] step,
    output wire [4:0] frame_x, frame_z,
    output wire commit, start_j,
    output wire [2:0] source_j,
    output wire [13:0] raw, signs,
    output wire [97:0] site_use, site_join,
    output wire [1791:0] reset_x, reset_z, seed, check_x,
        cx_se, cx_sw, cx_ne, cx_nw, meas_x, meas_z
);
    localparam [5:0] T_Y=22, NARROW=25, S=16;
    wire [5:0] measured;
    wire [7:0] measured_step;
    wire [575:0] events;
    wire event_valid, reply, control_fault;
    assign ce = phase==5;
    always_ff @(posedge clk) begin
        if (rst) phase <= 0;
        else phase <= phase+1'b1;
    end

    // Six edges advance one station measurement. Phase 6 sees both the
    // wedge's registered comparison and the voted row for the same time.
    wire [1791:0] reports, wedge_hits, wedge_mask;
    wire wedge_valid, handoff;
    walk_wedge station(.clk(clk),.rst(rst),.ce(phase<6),
        .start(phase==0 && step==0),.t_lap(active==T_Y),.reports(reports),
        .valid(wedge_valid),.hits(wedge_hits),.mask(wedge_mask),.handoff(handoff),
        .reset_x(reset_x),.reset_z(reset_z),.seed(seed),.check_x(check_x),
        .cx_se(cx_se),.cx_sw(cx_sw),.cx_ne(cx_ne),.cx_nw(cx_nw),
        .meas_x(meas_x),.meas_z(meas_z));
    wire sample = phase==6 && event_valid;
    wire outside;
    wire [22:0] head_piece;
    wire [11:0] narrow_piece;
    wire [3:0] joint_piece;
    walk_box_ports pins(.*);

    // One transaction per occurrence of each region. Only NARROW itself
    // uses this routing tile. S+NARROW and DUMP+NARROW are distinct graphs.
    wire on_head = sample && measured==T_Y;
    wire on_route = sample && measured==NARROW;
    wire joint_start = on_head && measured_step==111 && active==S;
    wire head_send = on_head && measured_step==9;
    wire narrow_send = on_route && measured_step==29;
    wire joint_send = sample && measured==S && measured_step==1;
    logic [22:0] head_hold;
    logic [11:0] narrow_hold;
    logic [3:0] joint_hold;
    wire [22:0] head_hits = head_hold | head_piece;
    wire [11:0] narrow_hits = narrow_hold | narrow_piece;
    wire [3:0] joint_hits = joint_hold | joint_piece;
    wire [13:0] head_word, narrow_word;
    wire [27:0] joint_word;
    wire head_in, narrow_in, joint_in, head_out, narrow_out, joint_out;
    wire head_more, narrow_more, joint_more;
    walk_box_head head(.clk(clk),.rst(rst),.hits(head_hits),
        .in_valid(head_send),.in_ready(head_in),.out_ready(1'b1),
        .out_valid(head_out),.correction(head_word),.unresolved(head_more));
    walk_box_narrow narrow(.clk(clk),.rst(rst),.hits(narrow_hits),
        .in_valid(narrow_send),.in_ready(narrow_in),.out_ready(1'b1),
        .out_valid(narrow_out),.correction(narrow_word),.unresolved(narrow_more));
    walk_box_joint joint(.clk(clk),.rst(rst),.hits(joint_hits),
        .in_valid(joint_send),.in_ready(joint_in),.out_ready(1'b1),
        .out_valid(joint_out),.correction(joint_word),.unresolved(joint_more));

    logic [13:0] t_mask, route_mask;
    logic [27:0] joint_mask;
    logic t_ok, route_ok, joint_ok, invalid;
    always_ff @(posedge clk) begin
        if (rst) begin
            head_hold <= 0;
            narrow_hold <= 0;
            joint_hold <= 0;
            t_mask <= 0;
            route_mask <= 0;
            joint_mask <= 0;
            t_ok <= 0;
            route_ok <= 0;
            joint_ok <= 0;
            invalid <= 0;
        end else begin
            if (on_head) begin
                head_hold <= measured_step==0 ? head_piece : head_hits;
                if (measured_step==0) t_ok <= 0;
            end
            if (on_route) begin
                narrow_hold <= measured_step==0 ? narrow_piece : narrow_hits;
                if (measured_step==0) route_ok <= 0;
            end
            if (joint_start) begin
                joint_hold <= joint_piece;
                joint_ok <= 0;
            end else if (sample && measured==S) joint_hold <= joint_hits;
            if (head_out) begin
                t_mask <= head_word;
                t_ok <= !head_more;
            end
            if (narrow_out) begin
                route_mask <= narrow_word;
                route_ok <= !narrow_more;
            end
            if (joint_out) begin
                joint_mask <= joint_word;
                joint_ok <= !joint_more;
            end
            if ((sample && outside) || (head_send && !head_in) ||
                (narrow_send && !narrow_in) || (joint_send && !joint_in) ||
                (head_out && head_more) || (narrow_out && narrow_more) ||
                (joint_out && joint_more)) invalid <= 1;
        end
    end

    // Partial T feedback is independent of the future Y comparison.
    // The joint result is needed for two successive +49 commits.
    wire cross_s = retired==T_Y && active==S;
    wire [13:0] delta = retired==NARROW ? route_mask :
                        retired==T_Y ? t_mask ^ (cross_s ? joint_mask[13:0] : 14'b0) :
                        retired==S ? joint_mask[27:14] : 14'b0;
    wire complete = !invalid && (retired!=NARROW || route_ok) &&
                    (retired!=T_Y || t_ok) && (!(cross_s || retired==S) || joint_ok);
    walk_early #(.PACKED_X8(1)) controller(
        .clk(clk),.rst(rst),.din(din),.ce(ce),.bits(bits),
        .flip_lane(3'b0),.flip(98'b0),
        .correction({3{delta}}),.correction_valid({3{complete}}),
        .t_correction({3{t_mask[10]}}),.t_correction_valid({3{t_ok && !invalid}}),
        .active(active),.step(step),.retired(retired),.measured(measured),
        .event_valid(event_valid),.measured_step(measured_step),.events(events),
        .frame_x(frame_x),.frame_z(frame_z),.frame_done(frame_done),
        .commit(commit),.start_j(start_j),.source_j(source_j),
        .raw(raw),.signs(signs),.site_use(site_use),.site_join(site_join),
        .fault(control_fault),.dout(reply));
    assign fault = control_fault || invalid;
    assign dout = reply && !invalid;
endmodule
