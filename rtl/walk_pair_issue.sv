// Distance-seven execution of one parity-phase request. Load one 112-bit
// host-compiled CX packet MSB first on ce. Replay it on each selected lap.
// The controller port takes settled decoder fragments (folded into packets)
// and raw parity taps, never a branch instruction. A valid beat can arrive
// while ce is low. The two 14-site rows of each strip use bits F,W,D,V.
module walk_pair_issue #(
    parameter bit PROGRAMMED=0
)(
    input wire clk, rst, ce, din, valid, relay_tick,
    input wire run_cx, retire_cx, invert_s,
    input wire [7:0] limit,
    input wire [5:0] beat,
    input wire [13:0] packet,
    input wire [9:0] compute,
    input wire [3:0] raw,
    input wire early,
    input wire [97:0] link_flip,
    output wire running, fault, done, exhausted,
    output wire [9:0] out_frame,
    output wire [6:0] step,
    output logic [5:0] lap,
    output logic [27:0] xx, zz, prep_x, prep_z, read_x, read_z,
    output wire [1:0] launch_y, load_y,
    output wire park_t,
    output wire [97:0] taps, fresh,
    output wire head_valid, check_valid, select_valid, branch, install,
    output wire [3:0] checks
);
    wire control_fault, bad_packet, play, send_port, retry, start_cx;
    walk_pair_control #(.PROGRAMMED(PROGRAMMED)) control(
        .clk(clk),.rst(rst),.limit(limit),.valid(valid),.beat(beat),
        .retire_cx(retire_cx),.invert_s(invert_s),
        .packet({3{packet}}),.compute({3{compute}}),.raw(raw),.zz({3{early}}),.flip(3'd0),
        .head_valid(head_valid),.branch(branch),.check_valid(check_valid),.checks(checks),
        .select_valid(select_valid),.install(install),.start_cx(start_cx),
        .retry(retry),.send_port(send_port),.out_frame(out_frame),.fault(control_fault),
        .done(done),.exhausted(exhausted));

    logic [111:0] program_bits;
    wire serial = play ? program_bits[111] : din;
    wire [6:0] cx_xx;
    wire [13:0] cx_zz, cx_px, cx_pz, cx_rx, cx_rz;
    walk_address_replay address(
        .clk(clk),.rst(rst),.ce(ce),.bit_valid(ce),.din(serial),
        .play_valid(play),.fault(bad_packet),.step(step),
        .xx(cx_xx),.zz(cx_zz),.prep_x(cx_px),.prep_z(cx_pz),.read_x(cx_rx),.read_z(cx_rz));
    always_ff @(posedge clk)
        if (rst) program_bits<=0;
        else if (ce) program_bits<={program_bits[110:0],serial};

    // The two dock windows never overlap. Use the protected tree for
    // successive decisions and retain the fresh value until consumption.
    wire send = head_valid || select_valid;
    wire j = select_valid ? install : branch;
    walk_dock_tree tree(.clk(clk),.rst(rst),.start(send),.tick_enable(relay_tick | send),
                        .source_j({3{j}}),.flip(link_flip),.tap_j(taps),.tap_valid(fresh));
    logic fired, port, restart, first_cx, checked, invalid, stopped;
    wire t_lap = lap>=2 && lap<=30 && !lap[0];
    wire fix_lap = lap>=3 && lap<=31 && lap[0];
    wire need_dock = fix_lap || lap==36;
    wire exit_lap = lap==34;
    // The issued operation and the frame beat may refer to different laps.
    // The second FIX window always includes the return CX.
    wire do_cx = lap==36 || (PROGRAMMED ? (lap<35 && run_cx) : (exit_lap && first_cx));
    wire bad_taps = !fired || !(&fresh) || (|taps && !(&taps));
    wire unready = (need_dock && step<7 && bad_taps) || (exit_lap && !checked);
    assign fault = control_fault || bad_packet || invalid || (play && !stopped && unready);
    assign running = play && !stopped && !fault;
    always_ff @(posedge clk) begin
        if (rst) begin
            lap<=0; fired<=0; port<=0; restart<=0; first_cx<=0;
            checked<=0; invalid<=0; stopped<=0;
        end else begin
            if (send) begin
                if (fired || (head_valid && !t_lap) || (select_valid && lap!=35)) invalid<=1;
                fired<=1;
            end
            if (check_valid) begin
                if (checked || lap!=33) invalid<=1;
                checked<=1; first_cx<=start_cx; port<=send_port; restart<=retry;
            end
            if (play && ce && !stopped) begin
                if (unready) invalid<=1;
                if (step==111) begin
                    if (need_dock) fired<=0;
                    if (exit_lap) begin
                        checked<=0;
                        if (port) lap<=35;
                        else if (restart) lap<=0;
                        else stopped<=1;
                    end else if (lap==36) stopped<=1;
                    else lap<=lap+1'b1;
                end
            end
        end
    end

    wire [5:0] active = (lap==1 || lap==36) ? 25 :
                        (lap==31) ? (taps[0] ? 16 : 17) :
                        fix_lap ? (taps[0] ? 31 : 29) : 0;
    wire [6:0] fxx;
    wire [13:0] fzz, fpx, fpz, frx, frz;
    walk_route_controls factory(.active(active),.step(step),.xx(fxx),.zz(fzz),
                    .prep_x(fpx),.prep_z(fpz),.read_x(frx),.read_z(frz));

    assign park_t = running && t_lap && step<8;
    assign launch_y = running && step>=96 ? {lap==35,t_lap} : 2'b00;
    assign load_y = running && step==0 ? {lap==36,fix_lap} : 2'b00;
    always @* begin
        xx=0; zz=0; prep_x=0; prep_z=0; read_x=0; read_z=0;
        if (running) begin
            xx[6:0]=fxx; zz[13:0]=fzz; prep_x[13:0]=fpx; prep_z[13:0]=fpz;
            read_x[13:0]=frx; read_z[13:0]=frz;
            if (do_cx) begin
                xx[20:14]=cx_xx; zz[27:14]=cx_zz;
                prep_x[27:14]=cx_px; prep_z[27:14]=cx_pz;
                read_x[27:14]=cx_rx; read_z[27:14]=cx_rz;
            end
            if ((lap==0 || lap==35) && step==0) prep_x[4:0]=31;
            if (lap==32 && step==6) read_x[4:1]=15;
            if (t_lap && step>=8 && step<15) begin
                zz[4]=1;
                if (step==14) read_x[5]=1;
            end
            if (exit_lap && !port && step==6) read_x[0]=1;
            if (exit_lap && port && step>=96 && step<103) begin
                // W6-W0 spans the wrap. W5-D5 crosses between strips.
                zz[13]=1; xx[12]=1;
                if (step==96) begin
                    prep_x[13]=1; prep_x[7]=1;
                    prep_z[12]=1; prep_z[19]=1;
                end
            end
            if (exit_lap && port && step>=103 && step<110) begin
                xx[0]=1; zz[12]=1;
                if (step==109) begin
                    read_z[0]=1; read_z[7]=1;
                    read_x[12]=1; read_x[13]=1;
                end
            end
            if ((lap==35 || lap==36) && step<7) begin
                zz[18]=(lap==35) || taps[0];
                if (step==6) read_x[19]=1;
            end
        end
    end
endmodule
