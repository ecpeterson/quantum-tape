// Distance-seven streaming parity phase. The only off-board program wire
// is din. Shift {limit,policy} (two bits each) then its complement and
// the length-prefixed computer program (SHARED only) and finally the
// 112-bit CX04 route packet, all MSB first. With SHARED=1 the gate
// lanes acquire physical M/MX bits. SHARED=0 keeps the older detector
// replay port for differential tests. Unused input ports can be tied low.
module walk_pair_stream #(
    parameter integer CAP=128, UPPER=64, STRIDE=16, SHARED=1
)(
    input wire clk,rst,din,sensor_valid,
    input wire [15:0] sensor,
    output wire sense,
    input wire gate_ready,
    input wire [15:0] read_bits,
    output wire [1:0] gate_valid,
    output wire [447:0] gate_words,
    output wire [2:0] gate_layer,
    output wire layer_end,scoring,
    output wire need_meter,
    input wire meter_valid,
    input wire [3:0] meter,
    output wire fault,done,exhausted,
    output wire [9:0] out_frame,physical_frame,
    output wire [6:0] step,
    output wire [5:0] lap,
    output wire [27:0] xx,zz,prep_x,prep_z,read_x,read_z,
    output wire [1:0] launch_y,load_y,
    output wire park_t,
    output wire [97:0] taps,fresh,
    output wire head_valid,check_valid,select_valid,branch,install,
    output wire [3:0] checks,
    output wire compare,
    output reg [15:0] t,
    output wire [15:0] pending
);
    localparam HEADER=0, PROGRAM=2, SETUP=3, MAP=4,
        SCAN=5, SELECT_PLANE=6, LOOK=7, HOME=8, LEFT=9, RIGHT=10,
        SEAL=11, FILTER=12, ROUTE=13, START_BOX=14, BOX=15, COMPLETE=16,
        METER=17, SOURCE=18, REGISTER=19, EARLY=20, SEND=21, WALK=22, STOP=23,
        FETCH_ROW=24, WAIT_ROW=25;
    localparam NEXT_ROW=SHARED ? FETCH_ROW : SCAN;
    reg [4:0] state;
    reg [7:0] config_bits,serial,slot;
    reg [1:0] phase;
    reg [15:0] sensed;
    reg [255:0] plan;
    // Preserve old choices for directory rebuilds. Only one new choice
    // can be awaiting use. Its absolute piece number includes the attempt.
    reg plan_valid;
    reg [7:0] plan_owner;
    reg [7:0] base,pc,last_pc;
    reg [5:0] beat;
    reg [3:0] observation;
    reg [13:0] packet;
    reg [9:0] compute;
    reg early,terminal,error,accepted,prefix_x;
    wire [7:0] limit={6'd0,state==HEADER ? config_bits[6:5] : config_bits[7:6]};
    wire [1:0] policy=config_bits[5:4];
    wire bad_control,running;
    wire t_lap=lap>=2 && lap<=30 && !lap[0];
    wire [6:0] select_step=policy==0 ? 7'd56 : 7'd64;
    wire decision=(t_lap && step==(policy==0 ? 64 : 72)) ||
                  (lap==33 && step==111) || (lap==35 && step==select_step);
    wire [15:0] margin=policy==0 ? 16'd4 : 16'd12;
    wire [15:0] stable=terminal ? t : t-margin;
    wire cap_reached=base+70==limit*70;
    wire [7:0] current_f=base+(lap==36 ? 8'd71 : {1'b0,lap,1'b0});
    wire [7:0] current_c=lap>=35 ? base+8'd72 : current_f+8'd1;
    wire [7:0] write_choice=head_valid ? current_f+8'd2 :
                            check_valid ? base+8'd68 : current_c;
    wire factory_dock=lap>=3 && lap<=31 && lap[0];
    wire [7:0] dock_owner=factory_dock ? current_f : current_c;
    wire dock_value=factory_dock ? branch : install;
    // Validate the selector before rebuilding the common FIX prefix.
    // Its relays need only be ready when the conditional lap starts.
    wire bad_selector=lap==35 && step==select_step+7'd1 &&
        (!plan_valid || plan_owner!=current_c || plan[current_c]!=install);
    wire bad_dock=!plan_valid || plan_owner!=dock_owner || plan[dock_owner]!=dock_value ||
                  !(&fresh) || taps!={98{dock_value}};
    wire bad_exit=!plan_valid || plan_owner!=current_f || plan[current_f]!=accepted ||
                  accepted!=(checks==0);
    wire bad_plan=!terminal && step==0 &&
        ((factory_dock || lap==36) ? bad_dock : lap==34 ? bad_exit : plan_valid);
    wire [7:0] target=current_c+8'd1;
    wire rejected=(beat==34 && !plan[pc]);
    wire [7:0] read_owner=state==REGISTER ? pc+8'd1 :
        (state==EARLY && beat==34) ? pc+8'd4 :
        (state==EARLY || beat==35) ? pc+8'd2 : pc;
    wire [3:0] raw=pc==last_pc && !terminal ? observation : 0;
    wire valid=state==SEND;
    assign sense=!SHARED && state==SCAN && !fault;
    assign need_meter=!SHARED && state==METER;
    assign compare=state==WALK && phase==3;
    // Program fetch and delayed decoder retirement use different PCs.
    // Keep the executed computer opcode in its odd piece slot, alongside
    // the factory choices. The S remap replays these same saved decisions.
    wire [3:0] program_pc, local_bits;
    wire [15:0] program_word;
    wire program_ready, program_fault, execute;
    wire loading=state==PROGRAM && !program_ready;
    wire issue_lap=SHARED && state==SETUP && !terminal && step==0 && lap<36;
    reg run_cx, invert_s;
    wire retire_cx=beat<35 && plan[pc+8'd1];
    if(SHARED) begin : host_program
        walk_pair_program computer(.clk(clk),.rst(rst),.load(loading),.din(din),
            .issue(issue_lap),.lap(lap),.head_valid(head_valid),.branch(branch),
            .check_valid(check_valid),.checks(checks),.loaded(program_ready),
            .execute(execute),.pc(program_pc),.regs(local_bits),.word(program_word),
            .fault(program_fault));
    end else begin : reference_program
        assign program_ready=1;
        assign program_fault=0;
        assign execute=0;
        assign program_pc=0;
        assign local_bits=0;
        assign program_word=0;
    end
    wire ce=compare || (state==PROGRAM && program_ready);
    wire station_reset=rst || state==HEADER;
    walk_pair_issue #(.PROGRAMMED(SHARED)) stations(.rst(station_reset),.fault(bad_control),
        .link_flip(98'd0),.relay_tick(state==WALK),.*);

    // Reload the descriptor directory once on the S branch, preserving
    // all rolling detector, voter and correction state across the switch.
    wire remap=select_valid && install;
    wire [8:0] blocks[0:3];
    wire [3:0] codes[0:3];
    wire [3:0] installed,grid_error;
    wire [7:0] piece=blocks[0][7:0];
    wire load_piece=state==MAP && !installed[0];
    wire choice=plan[piece];
    reg [3:0] templates[0:255];

    // Address the local bundle for a previous output or current input.
    // The two-lap consumer FIX spans the factory's last lap boundary.
    wire [3:0] planes=sensed[3:0]|sensed[7:4]|sensed[11:8]|sensed[15:12];
    wire [1:0] plane=planes[0] ? 0 : planes[1] ? 1 : planes[2] ? 2 : 3;
    wire [15:0] plane_mask=16'h1111<<plane;
    wire [3:0] present={sensed[{2'd3,plane}],sensed[{2'd2,plane}],sensed[{2'd1,plane}],sensed[{2'd0,plane}]};
    wire boundary=t!=0 && step==0;
    wire legal=terminal ? !plane[1] : plane[1] || (boundary && (lap!=36 || !plane[0]));
    wire [7:0] slot_owner=terminal ? current_f+{7'd0,plane[0]} :
        plane[1] ? (plane[0] ? current_c : current_f) :
        lap==36 ? base+8'd70 : current_f-8'd2+{7'd0,plane[0]};
    wire [7:0] dt=plane[1] ? {1'b0,step}+(lap==36 && plane[0] ? 8'd112 : 8'd0) :
        terminal && lap==36 && plane[0] ? 8'd224 : 8'd112;
    wire [19:0] wire_address={templates[slot_owner],dt,slot};
    wire [63:0] issued_ids;
    wire [15:0] incoming;
    wire have_sensor=SHARED || sensor_valid;
    wire [3:0] stencil_error;
    // The instrument and detector comparisons use the same accepted bits.
    // Only one raw outcome can be pending. Its owner, unlike the lap,
    // distinguishes otherwise identical jobs following a rejection.
    wire [27:0] measured_packets;
    wire [3:0] carry;
    wire [9:0] gauge;
    wire front_error,row_ready,bind_row;
    wire acquire=SHARED && state==WAIT_ROW && row_ready && !terminal &&
        ((t_lap && step==8) || (lap==32 && step==6) || (lap==35 && step==0));
    wire [3:0] bare=lap==35 ? {3'd0,measured_packets[24]} :
                   lap==32 ? measured_packets[13:10] : {3'd0,measured_packets[10]};
    wire [7:0] meter_owner=lap==35 ? current_c : lap==33 ? base+8'd64 : current_f;
    reg [7:0] saved_owner;
    reg [3:0] saved_meter;
    reg saved_valid;
    // Negative phase uses S on the complementary dock result. S T = Z T†,
    // so installing S contributes Z4 before the return CX, i.e. Z0 Z4.
    wire [9:0] nominal=(invert_s && install) ? 10'd544 : 10'd0;
    assign physical_frame=out_frame^gauge^nominal;
    wire [11:0] instruction;
    wire [53:0] layout_word;
    wire end_scan=&slot && ((state==SCAN && have_sensor && !incoming) ||
                             (state==RIGHT && !sensed));
    if(SHARED) begin : sequencer
        // Address the two output halves at a lap cut and the two current
        // pieces. The second computer lap continues the same FIX instance.
        wire [11:0] exit_f=terminal ? {templates[current_f],8'd112} :
            !boundary ? 12'd0 : lap==36 ? {templates[base+70],8'd112} :
            {templates[current_f-2],8'd112};
        wire [11:0] exit_c=terminal ? {templates[current_c],lap==36 ? 8'd224 : 8'd112} :
            (!boundary || lap==36) ? 12'd0 : {templates[current_f-1],8'd112};
        wire [11:0] f=terminal ? 12'd0 : {templates[current_f],1'b0,step};
        wire [11:0] c=terminal ? 12'd0 :
            {templates[current_c],{1'b0,step}+(lap==36 ? 8'd112 : 8'd0)};
        walk_pair_front front(.clk(clk),.rst(rst),.start(state==FETCH_ROW),
            .terminal(terminal),.advance(end_scan),.align(boundary && !terminal),
            .addresses({c,f,exit_c,exit_f}),.slot(slot),.plane(plane),
            .measured_packets(measured_packets),
            .sensor(incoming),.ids(issued_ids),.complete(row_ready),.fault(front_error),
            .bind_row(bind_row),.instruction(instruction),.layout_word(layout_word),
            .gate_ready(gate_ready),.read_bits(read_bits),
            .gate_valid(gate_valid),.gate_words(gate_words),.gate_layer(gate_layer),
            .layer_end(layer_end),.scoring(scoring));
        walk_pair_byproducts signs(.clk(clk),.rst(rst),.advance(compare && step==111),
            .lap(lap),.factory_code(templates[current_f]),.computer_code(templates[current_c]),
            .factory_packet(measured_packets[13:0]),.computer_packet(measured_packets[27:14]),
            .carry(carry),.gauge(gauge));
    end else begin : detector_replay
        assign carry=0;
        assign gauge=0;
        assign measured_packets=0;
        assign incoming=sensor;
        assign gate_valid=0;
        assign gate_words=0;
        assign gate_layer=0;
        assign layer_end=0;
        assign scoring=0;
        assign front_error=0;
        assign row_ready=0;
    end
    wire [15:0] local_id[0:3];
    wire [27:0] resolved[0:3];
    wire [47:0] pos[0:3];
    wire [3:0] ack,empty,last;
    wire [133:0] item[0:3];
    wire [3:0] to_left,to_right;
    wire [3:0] f_done,f_error,f_req,report_valid;
    wire [15:0] occupancy[0:3];
    wire [1:0] kind[0:3];
    wire [223:0] members[0:3];
    wire [47:0] first_pos[0:3],report_pos[0:3];
    wire [27:0] report_id[0:3];
    wire [133:0] fa[0:3],fb[0:3];
    wire [2:0] f_op[0:3];
    wire [27:0] f_vid[0:3];
    wire [15:0] f_idx[0:3];
    reg [3:0] finished;
    wire h_req,h_error,h_win,h_done;
    wire [2:0] h_op;
    wire [27:0] h_vid;
    wire [15:0] h_idx,radius,h_occupancy;
    wire [47:0] key;
    wire [223:0] h_members;
    wire [31:0] owners;
    wire [55:0] masks;

    // Registered one-hop copies. At most one report arrives at each lane
    // per tick, even when all four sector links are active at once.
    reg [75:0] captured[0:3];
    reg [3:0] active;
    wire [3:0] wire_error;
    wire [13:0] partial[0:3];
    reg [1:0] lane;
    wire [75:0] survivor[0:3];
    wire [3:0] waiting,queue_error;
    for(genvar g=0;g<4;g=g+1) begin : sectors
        localparam integer L=(g+3)%4, R=(g+1)%4;
        localparam [1:0] SECTOR=g;
        wire [31:0] addr_a,addr_b;
        wire [127:0] data_a,data_b;
        if(SHARED) begin : local_geometry
            assign local_id[g]=issued_ids[g*16+:16];
            walk_pair_stencil geometry(.clk(clk),.rst(rst),.bind_row(bind_row),
                .instruction(instruction),.layout_word(layout_word),
                .addr_a(addr_a),.addr_b(addr_b),.data_a(data_a),.data_b(data_b),
                .fault(stencil_error[g]));
        end else begin : reference
            assign stencil_error[g]=0;
            walk_pair_static_store #(.HOME(g)) rom(.clk(clk),.addr_a(addr_a),.addr_b(addr_b),
                .data_a(data_a),.data_b(data_b),.slot_addr(wire_address),.detector(local_id[g]));
        end
        wire upper=g==0 && state==BOX;
        wire probing=state==LOOK && present[g];
        wire [27:0] query={slot_owner,4'd0,local_id[g]};
        wire [9:0] raw_x;
        walk_pair_grid #(.PROGRAMMED(SHARED)) directory(.clk(clk),.rst(rst || remap),
            .install(load_piece),.choice(choice),.installed(installed[g]),
            .blocks(blocks[g]),.code(codes[g]),.fault(grid_error[g]),.through(t),
            .req(probing || (upper ? h_req : f_req[g])),
            .op(probing ? 3'd0 : upper ? h_op : f_op[g]),
            .vid(probing ? query : upper ? h_vid : f_vid[g]),
            .idx(upper ? h_idx : f_idx[g]),.ack(ack[g]),.last(last[g]),.empty(empty[g]),
            .resolved(resolved[g]),.pos(pos[g]),.raw_x(raw_x),.item(item[g]),
            .addr_a(addr_a),.addr_b(addr_b),.data_a(data_a),.data_b(data_b));
        assign wire_error[g]=probing && ack[g] &&
            (pos[g][47:32]!=t || raw_x<14*g || raw_x>=14*(g+1) || local_id[g]==0);
        wire [15:0] x=captured[g][59:44];
        assign to_left[g]=active[g] && x<14*g+margin;
        assign to_right[g]=active[g] && x>=14*(g+1)-margin;
        wire push=(state==HOME && active[g]) || (state==LEFT && to_left[R]) ||
                  (state==RIGHT && to_right[L]);
        wire [75:0] data=state==HOME ? captured[g] : state==LEFT ? captured[R] : captured[L];
        walk_pair_window_filter #(.CAP(CAP),.HOME(g)) filter(
            .clk(clk),.rst(rst),.push(push),.hit(data[27:0]),.hit_pos(data[75:28]),
            .start(state==SEAL),.terminal(terminal),.through(t),.policy(policy),
            .req(f_req[g]),.op(f_op[g]),.vid(f_vid[g]),.idx(f_idx[g]),
            .ack(ack[g] && state==FILTER),.item(item[g]),.last(last[g]),.empty(empty[g]),
            .done(f_done[g]),.fault(f_error[g]),.occupancy(occupancy[g]),
            .event_kind(kind[g]),.members(members[g]),.first_pos(first_pos[g]),
            .event_a(fa[g]),.event_b(fb[g]),.report_valid(report_valid[g]),
            .report_id(report_id[g]),.report_pos(report_pos[g]));
        walk_pair_home_bank #(.CAP(UPPER)) bank(
            .clk(clk),.rst(rst),.kind(kind[g]),.a(fa[g][133:112]),.b(fb[g][133:112]),
            .id(members[g][27:0]),.pos(first_pos[g]),.read_owner(read_owner),
            .packet(partial[g]),.pop(state==ROUTE && lane==SECTOR && waiting[g]),
            .valid(waiting[g]),.survivor(survivor[g]),.fault(queue_error[g]));
    end
    wire [75:0] front=survivor[lane];
    walk_pair_window_boxes #(.CAP(UPPER)) boxes(
        .clk(clk),.rst(rst),.start(state==START_BOX),.terminal(terminal),
        .through(stable),.blocks(blocks[0]),.push(state==ROUTE && waiting[lane]),
        .hit(front[27:0]),.hit_pos(front[75:28]),
        .req(h_req),.op(h_op),.vid(h_vid),.idx(h_idx),
        .ack(state==BOX && ack[0]),.resolved(resolved[0]),.pos(pos[0]),.item(item[0]),
        .last(last[0]),.empty(empty[0]),.win(h_win),.done(h_done),.fault(h_error),
        .radius(radius),.pending(pending),.key(key),.members(h_members),.owners(owners),
        .masks(masks),.occupancy(h_occupancy));
    reg [2:0] remaining;
    reg [31:0] targets;
    reg [55:0] changes;
    wire [13:0] upper_packet;
    walk_pair_packets upper_bank(.clk(clk),.rst(rst),
        .valid(remaining!=0 && changes[13:0]!=0),
        .owner(remaining!=0 ? targets[7:0] : read_owner),
        .delta(changes[13:0]),.packet(upper_packet));
    wire [13:0] correction=upper_packet^partial[0]^partial[1]^partial[2]^partial[3];
    assign fault=error || program_fault || front_error || |stencil_error || (bad_control && !station_reset) || |grid_error || |f_error ||
                 |queue_error || |wire_error || h_error;

    localparam [111:0] CX04=112'h0818191a13343b140b2221201001;
    // The controller double-checks the early selector at beat 35. Earlier
    // FIX0 output labels change under the conditional S by CNOT(Z4),
    // i.e. Z0 Z4, iff their X4 sign before the return CX is one.
    wire convert=beat==35 && plan[base+72] && prefix_x;
    task automatic advance_slot;
        begin
            slot<=slot+1'b1;
            if(&slot) begin
                if(terminal || decision || ({16'd0,t}+1)%STRIDE==0) state<=SEAL;
                else state<=WALK;
            end else state<=SCAN;
        end
    endtask
    integer i;
    always @(posedge clk) begin
        if(rst) begin
            state<=HEADER; phase<=0; t<=0; plan<=0; base<=0; pc<=0;
            plan_valid<=0; plan_owner<=0;
            run_cx<=0; invert_s<=0;
            saved_valid<=0; saved_owner<=0; saved_meter<=0;
            beat<=0; terminal<=0; error<=0; accepted<=0; slot<=0;
            config_bits<=0; serial<=0; remaining<=0; finished<=0;
            active<=0; sensed<=0; prefix_x<=0; lane<=0;
        end else begin
            if(acquire) begin
                if(saved_valid) error<=1;
                saved_meter<=bare^carry;
                saved_owner<=meter_owner;
                saved_valid<=1;
            end
            if(head_valid || check_valid || select_valid) begin
                if(plan_valid || (head_valid && check_valid) ||
                   (select_valid && (head_valid || check_valid))) error<=1;
                plan_valid<=1;
                plan_owner<=write_choice;
                plan[write_choice]<=head_valid ? branch : check_valid ? checks==0 : install;
                if(check_valid) accepted<=checks==0;
            end
            if(h_win) begin
                if(remaining!=0) error<=1;
                remaining<=4; changes<=masks; targets<=owners;
            end else if(remaining!=0) begin
                remaining<=remaining-1'b1; changes<=changes>>14; targets<=targets>>8;
            end
            case(state)
                HEADER: begin
                    config_bits<={config_bits[6:0],din};
                    serial<=serial+1'b1;
                    if(serial==7) begin
                        if({config_bits[2:0],din}!=~config_bits[6:3] ||
                            limit==0 || config_bits[4:3]==3) error<=1;
                        serial<=0; state<=PROGRAM;
                    end
                end
                PROGRAM: if(program_ready) begin
                    // The current CX template supports exactly this route.
                    // Even a different CRC-valid operand must not select it.
                    if(din!=CX04[111-serial]) error<=1;
                    if(serial==111) state<=SETUP;
                    serial<=serial+1'b1;
                end
                SETUP: begin
                    if((!running && !terminal) || blocks[0]>{1'b0,target} ||
                       program_fault || bad_selector || bad_plan) begin
                        error<=1;
                        state<=STOP;
                    end else begin
                        if(step==0) plan_valid<=0;
                        if(issue_lap) begin
                            if(lap==35) invert_s<=execute;
                            else begin
                                run_cx<=execute;
                                plan[current_c]<=execute;
                            end
                        end
                        state<=piece==target ? NEXT_ROW : MAP;
                    end
                end
                MAP: if(installed[0]) begin
                    for(i=1;i<4;i=i+1)
                        if(!installed[i] || codes[i]!=codes[0] || blocks[i]!=blocks[0]) error<=1;
                    templates[piece]<=codes[0];
                    if(piece+1==target) state<=NEXT_ROW;
                end
                FETCH_ROW: state<=WAIT_ROW;
                WAIT_ROW: if(row_ready) state<=SCAN;
                SCAN: if(have_sensor) begin
                    if(incoming==0) advance_slot();
                    else begin sensed<=incoming; state<=SELECT_PLANE; end
                end
                SELECT_PLANE: begin
                    if(!legal || planes==0) error<=1;
                    state<=LOOK;
                end
                LOOK: if((ack & present)==present) begin
                    for(i=0;i<4;i=i+1) captured[i]<={pos[i],resolved[i]};
                    active<=present;
                    sensed<=sensed & ~plane_mask;
                    state<=HOME;
                end
                HOME: state<=LEFT;
                LEFT: state<=RIGHT;
                RIGHT: if(|sensed) state<=SELECT_PLANE; else advance_slot();
                SEAL: begin finished<=0; state<=FILTER; end
                FILTER: begin
                    finished<=finished|f_done;
                    if(&(finished|f_done)) begin
                        lane<=0; state<=ROUTE;
                    end
                end
                ROUTE: if(!waiting[lane]) begin
                    if(lane==3) state<=(!terminal && t<margin) ? COMPLETE : START_BOX;
                    else lane<=lane+1'b1;
                end
                START_BOX: state<=BOX;
                BOX: if(h_done) state<=COMPLETE;
                COMPLETE: if(remaining==0) begin
                    if(terminal) state<=SOURCE;
                    else state<=decision ? METER : WALK;
                end
                METER: if(SHARED && (!saved_valid || saved_owner!=meter_owner)) begin
                    error<=1; state<=STOP;
                end else if(SHARED || meter_valid) begin
                    observation<=SHARED ? saved_meter : meter;
                    saved_valid<=0;
                    last_pc<=t_lap ? base+{1'b0,lap,1'b0}-8'd2 : lap==33 ? base+64 : base+68;
                    state<=SOURCE;
                end
                SOURCE: begin
                    packet<=rejected ? 0 : correction^(convert ? 14'd544 : 14'd0);
                    state<=REGISTER;
                end
                REGISTER: begin
                    compute<=beat==35 ? 0 : correction[9:0];
                    state<=EARLY;
                end
                EARLY: begin
                    early<=((beat<30 && beat[0]) || (beat==34 && !rejected)) && correction[10];
                    if(beat==34 && !rejected) prefix_x<=correction[4]^correction[0];
                    state<=SEND;
                end
                SEND: begin
                    pc<=pc+2;
                    beat<=rejected ? 0 : beat+1'b1;
                    if(pc!=last_pc) state<=SOURCE;
                    else state<=terminal ? STOP : WALK;
                end
                WALK: begin
                    phase<=phase+1'b1;
                    if(compare) begin
                        t<=t+1'b1; state<=SETUP;
                        if(step==111 && lap==34 && !accepted) begin
                            if(cap_reached) begin terminal<=1; last_pc<=base+68; end
                            else base<=base+70;
                        end
                        if(step==111 && lap==36) begin terminal<=1; last_pc<=base+70; end
                    end
                end
                STOP: state<=STOP;
                default: error<=1;
            endcase
        end
    end
endmodule

// Independent per-sector packet banks. Each physical cover has at most
// two signed masks. Separate banks avoid a multiwrite on contested events.
module walk_pair_home_bank #(parameter integer CAP=64)(
    input wire clk,rst,pop,
    input wire [1:0] kind,
    input wire [21:0] a,b,
    input wire [27:0] id,
    input wire [47:0] pos,
    input wire [7:0] read_owner,
    output wire [13:0] packet,
    output wire valid,
    output wire [75:0] survivor,
    output reg fault
);
    wire [13:0] first,second;
    wire write_a=kind==1 || kind==2;
    wire write_b=kind==2;
    walk_pair_packets primary_bank(.clk(clk),.rst(rst),.valid(write_a),
        .owner(write_a ? a[21:14] : read_owner),.delta(a[13:0]),.packet(first));
    walk_pair_packets second_bank(.clk(clk),.rst(rst),.valid(write_b),
        .owner(write_b ? b[21:14] : read_owner),.delta(b[13:0]),.packet(second));
    assign packet=first^second;
    reg [75:0] queue[0:CAP-1];
    reg [$clog2(CAP+1)-1:0] length;
    assign valid=length!=0;
    assign survivor=queue[length!=0 ? length-1 : 0];
    always @(posedge clk) begin
        if(rst) begin length<=0; fault<=0; end
        else if(pop) begin
            if(!valid || kind!=0) fault<=1;
            else length<=length-1'b1;
        end else if(kind==3) begin
            if(length>=$bits(length)'(CAP) || id==0) fault<=1;
            else begin queue[length[$clog2(CAP)-1:0]]<={pos,id}; length<=length+1'b1; end
        end
    end
endmodule

// Static memory macro boundary, implemented by the simulation store in
// tests/walk_pair_stream_tb.sv. No memory write interface or host reads.
`ifdef SYNTHESIS
(* blackbox *) module walk_pair_static_store #(parameter integer HOME=0)(
    input wire clk,
    input wire [31:0] addr_a,addr_b,
    input wire [19:0] slot_addr,
    output wire [127:0] data_a,data_b,
    output wire [15:0] detector
);
endmodule
`endif
