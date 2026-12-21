// Integrated distance-seven replay. Load one off-board CX packet and the
// raw, *unstitched* detector log of a recorded shot. Roll out the program
// against that read-only log. Only the controller picks the schedule.
// A report is invisible until both its owner is installed and the decoder's
// time cut includes it. Classical work stalls the comparison clock enable.
module walk_pair_machine #(
    parameter integer CAP=16384
)(
    input wire clk,rst,program_valid,din,load_hit,launch,
    input wire [27:0] hit,
    input wire [1:0] policy,
    input wire [7:0] limit,
    output wire need_meter,
    input wire meter_valid,
    input wire [3:0] meter,
    output wire [31:0] addr_a,addr_b,
    input wire [127:0] data_a,data_b,
    output wire fault,done,exhausted,
    output wire [9:0] out_frame,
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
    localparam LOAD=0, ARRIVE=1, WALK=2, RESET=3, MAP=4, FEED=5, DECODE=6,
        SOURCE=7, REGISTER=8, EARLY=9, SEND=10, STOP=11;
    reg [3:0] state;
    reg [1:0] phase;
    reg [27:0] reports [0:CAP-1];
    reg [15:0] length,cursor;
    reg [255:0] plan;
    reg [7:0] base,pc,last_pc,pieces,piece;
    reg [5:0] beat;
    reg [3:0] observation;
    reg [13:0] packet;
    reg [9:0] compute;
    reg early,terminal,error,accepted;
    wire [27:0] candidate=reports[cursor];
    wire bad_control,bad_decoder,running;
    wire t_lap=lap>=2 && lap<=30 && !lap[0];
    wire decision=(t_lap && step==(policy==0 ? 64 : 72)) ||
                  (lap==33 && step==111) || (lap==35 && step==(policy==0 ? 56 : 64));
    assign need_meter=state==ARRIVE && decision;
    assign compare=state==WALK && phase==3;
    wire ce=compare || (state==LOAD && program_valid);
    wire valid=state==SEND;
    wire [3:0] raw=pc==last_pc && !terminal ? observation : 0;
    wire rejected=(beat==34 && !plan[pc]);
    wire [15:0] through=terminal ? 16'hffff : t;
    wire [7:0] read_owner=state==REGISTER ? pc+8'd1 :
        (state==EARLY && beat==34) ? pc+8'd4 :
        (state==EARLY || beat==35) ? pc+8'd2 : pc;
    wire ready,installed,decoded;
    wire [13:0] correction;
    wire push=state==FEED && ready && cursor<length && candidate[27:20]<pieces;
    wire start=state==FEED && ready && cursor==length;
    wire load_piece=state==MAP && !installed;
    // Both consumer arms have the same ordered prefix. The longer table
    // admits the full range of local IDs in a preloaded log while the
    // through register hides the as-yet unchosen suffix. On retirement
    // use the real controller bit and range-check the complete log again.
    wire common_prefix=lap==35 && !terminal && piece==base+72;
    wire resetting=rst || state==RESET || state==LOAD;
    assign fault=error || bad_control || (!resetting && bad_decoder);
    walk_pair_decoder #(.CAP(CAP)) decoder(
        .clk(clk),.rst(resetting),.install(load_piece),.choice(common_prefix || plan[piece]),
        .push(push),.start(start),.hit(candidate),.through(through),.policy(policy),
        .read_owner(read_owner),.data_a(data_a),.data_b(data_b),.addr_a(addr_a),
        .addr_b(addr_b),.installed(installed),.ready(ready),.fault(bad_decoder),
        .done(decoded),.packet_out(correction),.pending(pending));
    walk_pair_issue stations(.fault(bad_control),.link_flip(98'd0),
        .run_cx(1'b0),.retire_cx(1'b0),.invert_s(1'b0),
        .relay_tick(state==WALK),.*);

    wire cap_reached=base+70==limit*70;
    always @(posedge clk) begin
        if(rst) begin
            state<=LOAD; phase<=0; length<=0; t<=0; plan<=0; base<=0; pc<=0;
            beat<=0; terminal<=0; error<=0; accepted<=0;
        end else begin
            if((program_valid || load_hit || launch) && state!=LOAD) error<=1;
            if(head_valid) plan[base+2*(lap+1)]<=branch;
            if(check_valid) begin
                plan[base+68]<=checks==0;
                accepted<=checks==0;
            end
            if(select_valid) plan[base+72]<=install;
            case(state)
                LOAD: begin
                    if(load_hit) begin
                        if(length>=CAP) error<=1;
                        else begin reports[length]<=hit; length<=length+1'b1; end
                    end
                    if(launch) begin
                        if(!running || limit==0 || limit>3 || policy>2) error<=1;
                        state<=ARRIVE;
                    end
                end
                ARRIVE: begin
                    if(!running) error<=1;
                    if(!decision) state<=WALK;
                    else if(meter_valid) begin
                        observation<=meter;
                        if(t_lap) begin
                            pieces<=base+2*(lap+1);
                            last_pc<=base+2*(lap-1);
                        end else if(lap==33) begin
                            pieces<=base+68; last_pc<=base+64;
                        end else begin
                            pieces<=base+73; last_pc<=base+68;
                        end
                        state<=RESET;
                    end
                end
                WALK: begin
                    phase<=phase+1'b1;
                    if(compare) begin
                        t<=t+1'b1;
                        state<=ARRIVE;
                        if(step==111 && lap==34 && !accepted) begin
                            if(cap_reached) begin
                                terminal<=1; pieces<=base+70; last_pc<=base+68; state<=RESET;
                            end else base<=base+70;
                        end
                        if(step==111 && lap==36) begin
                            terminal<=1; pieces<=base+73; last_pc<=base+70; state<=RESET;
                        end
                    end
                end
                RESET: begin piece<=0; cursor<=0; state<=MAP; end
                MAP: if(installed) begin
                    piece<=piece+1'b1;
                    if(piece+1==pieces) state<=FEED;
                end
                FEED: if(ready) begin
                    if(start) state<=DECODE;
                    else begin
                        if(terminal && candidate[27:20]>=pieces) error<=1;
                        cursor<=cursor+1'b1;
                    end
                end
                DECODE: if(decoded) state<=SOURCE;
                SOURCE: begin
                    packet<=rejected ? 0 : correction;
                    state<=REGISTER;
                end
                REGISTER: begin
                    compute<=beat==35 ? 0 : correction[9:0];
                    state<=EARLY;
                end
                EARLY: begin
                    early<=((beat<30 && beat[0]) || (beat==34 && !rejected)) && correction[10];
                    state<=SEND;
                end
                SEND: begin
                    pc<=pc+2;
                    beat<=rejected ? 0 : beat+1'b1;
                    if(pc!=last_pc) state<=SOURCE;
                    else state<=terminal ? STOP : WALK;
                end
                STOP: state<=STOP;
                default: error<=1;
            endcase
        end
    end
endmodule
