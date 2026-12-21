// One prefix of a two-ring job. Install one action per piece, then present
// sparse raw detector IDs in any order. A pulse of start closes the input.
// There is no per-shot geometry port. addr_a/b read a fixed template ROM.
// All outputs are provisional until done without fault.
module walk_pair_decoder #(
    parameter integer D=7, PERIOD=56, LEVELS=3, CAP=16384,
    localparam integer WIDTH=7*(D+1)
)(
    input wire clk,rst,install,choice,push,start,
    input wire [27:0] hit,
    input wire [15:0] through,
    input wire [1:0] policy,
    input wire [7:0] read_owner,
    input wire [127:0] data_a,data_b,
    output wire installed,ready,fault,done,
    output wire [3:0] code,
    output wire [31:0] addr_a,addr_b,
    output wire [13:0] packet_out,
    output wire [15:0] pending,
    output reg [15:0] seen,
    output wire [27:0] report_id,
    output wire [47:0] report_pos,
    output wire report_valid,
    output wire [1:0] event_kind,
    output wire [127:0] event_slots,
    output wire [133:0] event_a,event_b,
    output wire win,
    output wire [15:0] radius,
    output wire [47:0] key,
    output wire [223:0] members,
    output wire [31:0] owners,
    output wire [55:0] masks
);
    localparam LOAD=0, READ=1, CLEAR=2, COUNT=3, PREFIX=4, MOVE=5,
        SORTED=6, FLUSH=7, DRAIN=8, REPORT=9, KICK=10, FILTER=11, BOX=12, STOP=13;
    reg [3:0] state;
    reg bad, started;
    wire grid_error,filter_error,box_error;
    wire [8:0] blocks;
    assign fault=bad || grid_error || filter_error || box_error;
    assign done=state==STOP;
    assign ready=state==LOAD && !installed && !fault;

    // Stable four-pass radix sort of canonical IDs. An entry check can
    // alias a much earlier block (including PORT -> FIX). Sorting the
    // original local IDs before resolving ports would miss cancellations.
    reg [27:0] a [0:CAP-1], b [0:CAP-1], ids [0:CAP];
    reg [15:0] count,cur,prefix;
    reg [1:0] pass;
    reg [15:0] buckets [0:127];
    reg [27:0] raw;
    wire [27:0] value=pass[0] ? b[cur] : a[cur];
    wire [6:0] digit=value[pass*7+:7];
    wire [6:0] slot=(state==COUNT || state==MOVE) ? digit : cur[6:0];
    wire [15:0] offset=buckets[slot];

    wire emit,parity_error;
    wire [31:0] odd;
    walk_pair_ingress parity(.clk(clk),.rst(rst),.valid(state==SORTED),
        .end_prefix(state==FLUSH),.detector({4'd0,a[cur]}),.emit(emit),.hit(odd),.fault(parity_error));

    wire f_req,h_req,ack,last,empty;
    wire [2:0] f_op,h_op;
    wire [15:0] f_idx,h_idx;
    wire [27:0] f_id,h_id,resolved;
    wire [47:0] pos;
    wire [9:0] raw_x;
    wire [133:0] item;
    wire req=state==READ || state==REPORT || (state==FILTER && f_req) || (state==BOX && h_req);
    wire [27:0] vid=state==READ ? raw : state==REPORT ? ids[cur] : state==BOX ? h_id : f_id;
    wire [2:0] op=state==BOX ? h_op : state==FILTER ? f_op : 3'd0;
    wire [15:0] idx=state==BOX ? h_idx : f_idx;
    walk_pair_grid #(.D(D),.PERIOD(PERIOD)) geometry(.fault(grid_error),.*);
    assign report_valid=state==REPORT && ack;
    assign report_id=resolved;
    assign report_pos={pos[47:32],6'b0,raw_x,pos[15:0]};

    wire filter_done,box_done,physical_valid;
    wire [7:0] physical_owner;
    wire [13:0] physical_mask;
    wire [9:0] period=PERIOD;
    walk_pair_grid_filter #(.CAP(CAP)) filt(.start(state==KICK),.push(report_valid),
        .hit(resolved),.hit_pos(pos),.hit_raw_x(raw_x),.req(f_req),.op(f_op),.vid(f_id),
        .width(WIDTH[9:0]),.ack(ack && state==FILTER),.idx(f_idx),
        .packet_valid(physical_valid),.packet(physical_owner),.delta(physical_mask),
        .fault(filter_error),.done(filter_done),.*);
    walk_pair_grid_boxes hier(.start(state==FILTER && filter_done),
        .levels(LEVELS[3:0]),.push(event_kind==3),.hit(ids[event_slots[15:0]]),
        .req(h_req),.op(h_op),.vid(h_id),.idx(h_idx),.ack(ack && state==BOX),
        .done(box_done),.fault(box_error),.*);

    // A winning core can return four distinct packet owners. Serialize
    // them into the same bank as the physical stage before enabling reads.
    reg [2:0] remaining;
    reg [31:0] targets;
    reg [55:0] changes;
    wire write_packet=physical_valid || (remaining!=0 && changes[13:0]!=0);
    walk_pair_packets bank(.clk(clk),.rst(rst),.valid(write_packet),
        .owner(physical_valid ? physical_owner : remaining!=0 ? targets[7:0] : read_owner),
        .delta(physical_valid ? physical_mask : changes[13:0]),.packet(packet_out));

    always @(posedge clk) begin
        if(rst) begin
            state<=LOAD; bad<=0; started<=0; count<=0; cur<=0; seen<=0;
            remaining<=0; pass<=0; prefix<=0; raw<=0;
        end else begin
            if(parity_error || ((push || start || install) && !ready) ||
                    (install && (started || start || push)) || (push && start)) bad<=1;
            if(emit) begin
                ids[seen+1]<=odd[27:0]; seen<=seen+1;
            end
            if(win) begin
                if(remaining!=0 || physical_valid) bad<=1;
                targets<=owners; changes<=masks; remaining<=4;
            end else if(remaining!=0) begin
                targets<=targets>>8; changes<=changes>>14; remaining<=remaining-1'b1;
            end
            case(state)
                LOAD: if(push) begin
                    raw<=hit; started<=1; state<=READ;
                end else if(start) begin
                    if(blocks==0 || policy>2) bad<=1;
                    if(count==0) state<=KICK;
                    else state<=CLEAR;
                end
                READ: if(ack) begin
                    if(pos[47:32]<=through) begin
                        if(count>=CAP) bad<=1;
                        else begin a[count]<=resolved; count<=count+1'b1; end
                    end
                    state<=LOAD;
                end
                CLEAR: begin
                    buckets[slot]<=0; cur<=cur+1'b1;
                    if(slot==127) begin cur<=0; state<=COUNT; end
                end
                COUNT: begin
                    buckets[slot]<=offset+1'b1;
                    cur<=cur+1'b1;
                    if(cur+1==count) begin cur<=0; prefix<=0; state<=PREFIX; end
                end
                PREFIX: begin
                    buckets[slot]<=prefix; prefix<=prefix+offset; cur<=cur+1'b1;
                    if(slot==127) begin cur<=0; state<=MOVE; end
                end
                MOVE: begin
                    if(pass[0]) a[offset]<=value;
                    else b[offset]<=value;
                    buckets[slot]<=offset+1'b1; cur<=cur+1'b1;
                    if(cur+1==count) begin
                        cur<=0; pass<=pass+1'b1;
                        state<=pass==3 ? SORTED : CLEAR;
                    end
                end
                SORTED: if(cur+1==count) begin cur<=0; state<=FLUSH; end
                        else cur<=cur+1'b1;
                FLUSH: state<=DRAIN;
                DRAIN: begin
                    cur<=1;
                    state<=(seen!=0 || emit) ? REPORT : KICK;
                end
                REPORT: if(ack) begin
                    if(resolved!=ids[cur] || pos[47:32]>through) bad<=1;
                    if(cur==seen) state<=KICK;
                    else cur<=cur+1'b1;
                end
                KICK: state<=FILTER;
                FILTER: if(filter_done) state<=BOX;
                BOX: if(box_done && !win && !remaining) state<=STOP;
                STOP: state<=STOP;
                default: bad<=1;
            endcase
        end
    end
endmodule
