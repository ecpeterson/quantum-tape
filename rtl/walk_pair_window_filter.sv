// One sector of the distance-seven physical filter. Accept canonical reports,
// in arbitrary order within the next sweep, including duplicate reports of a
// shared check. The upstream router supplies a halo of 4 (guard) or 12
// (pairs/defer) columns on each side of the sector. Coordinates are lab bins.
//
// start seals 'through' inclusively. No subsequent reports may precede or
// coincide with that watermark. Hold the geometry and policy fixed from
// start to the one-clock done pulse. Terminal seals the scoring boundary.
// Storage includes the retained overlap and all raw arrivals since last
// start. A capacity/protocol fault poisons the job until reset.
module walk_pair_window_filter #(
    parameter integer CAP=128, HOME=0
)(
    input wire clk,rst,push,start,terminal,
    input wire [27:0] hit,
    input wire [47:0] hit_pos,
    input wire [15:0] through,
    input wire [1:0] policy,

    output wire req,
    output wire [2:0] op,
    output wire [27:0] vid,
    output wire [15:0] idx,
    input wire ack,
    input wire [133:0] item,
    input wire last,empty,

    output reg done,
    output wire fault,
    output wire [15:0] occupancy,
    output wire [1:0] event_kind,
    output reg [223:0] members,
    output wire [47:0] first_pos,
    output wire [133:0] event_a,event_b,
    output wire report_valid,
    output wire [27:0] report_id,
    output wire [47:0] report_pos
);
    localparam LOAD=0, TAKE=1, INSERT=2, REDUCE=3, KICK=4, RUN=5, KEEP=6;
    reg [2:0] state;
    reg error, ended, draining, odd, work;
    reg [1:0] rule;
    reg [16:0] sealed_until, matured, retire_end, keep_from;
    reg [15:0] sorted, count, cursor, insert_at, kept;
    reg [75:0] rows [1:CAP];
    reg [75:0] entry;
    wire [75:0] current=rows[cursor];
    wire [75:0] previous=rows[insert_at>1 ? insert_at-1 : 1];
    wire [75:0] following=rows[cursor<count ? cursor+1 : cursor];
    wire more=cursor<count && following[27:0]==current[27:0];
    wire [16:0] stop={1'b0,through}+17'd1;
    wire [16:0] delay_rows=policy==0 ? 17'd4 : 17'd12;
    // Half-open intervals avoid underflow during initial lookahead and
    // permit the last row to be 65535 without wrapping to the start.
    wire [16:0] retire_to=terminal ? stop :
        stop>=delay_rows ? stop-delay_rows : 17'd0;
    assign occupancy=count;

    // Each hit owns its own report and survivor notification. Only the
    // sector of the lexicographically first (t,x,y,id) hit in a winning
    // group emits its packet signs. Overlap copies still vote on all hits.
    function automatic owned(input [47:0] p,input [16:0] lo,hi);
        owned=p[31:16]>=14*HOME && p[31:16]<14*(HOME+1) &&
              {1'b0,p[47:32]}>=lo && {1'b0,p[47:32]}<hi;
    endfunction

    // odd counts the parity *before* the current row. Deliver the last
    // entry of each odd run, writing it back at the next dense slot.
    wire emit=state==REDUCE && !more && !odd;
    assign report_valid=emit && owned(current[75:28],matured,retire_end);
    assign report_pos=current[75:28];
    assign report_id=current[27:0];

    wire [1:0] kind;
    wire [127:0] slots;
    wire [133:0] a,b;
    wire complete,invalid,reading;
    wire active=state==REDUCE || state==KICK || state==RUN;
    wire kick=state==KICK && work;
    assign req=state==RUN && reading;
    assign fault=error || (active && invalid);
    walk_pair_grid_filter #(.CAP(CAP)) core(
        .clk(clk),.rst(rst || !active),.start(kick),.policy(rule),
        .width(10'd56),.period(10'd56),
        .push(emit),.hit(report_id),.hit_pos(report_pos),.hit_raw_x(report_pos[25:16]),
        .req(reading),.op(op),.vid(vid),.idx(idx),.ack(ack && state==RUN),
        .item(item),.last(last),.empty(empty),
        .event_kind(kind),.event_slots(slots),.event_a(a),.event_b(b),
        .packet_valid(),.packet(),.delta(),.done(complete),.fault(invalid)
    );

    reg [75:0] first;
    reg invalid_slot;
    always @* begin : unpack
        integer i;
        reg [15:0] slot;
        reg [75:0] row;
        members=0;
        first={76{1'b1}};
        invalid_slot=0;
        row=0;
        for (i=0;i<8;i=i+1) begin
            slot=slots[16*i+:16];
            if (slot!=0) begin
                if (slot>count) invalid_slot=1;
                else begin
                    row=rows[slot];
                    if (row<first) first=row;
                    members[28*i+:28]=row[27:0];
                end
            end
        end
    end
    assign first_pos=first[75:28];
    assign event_kind=state==RUN && kind!=0 && owned(first_pos,matured,retire_end) ? kind : 2'd0;
    assign event_a=event_kind==1 || event_kind==2 ? a : 134'd0;
    assign event_b=event_kind==2 ? b : 134'd0;

    always @(posedge clk) begin
        done<=0;
        if (rst) begin
            state<=LOAD;
            error<=0; ended<=0; draining<=0;
            count<=0; sorted<=0; cursor<=1; insert_at<=1;
            sealed_until<=0; matured<=0; retire_end<=0; keep_from<=0;
            rule<=0;
        end else if (fault || ((push || start) && (state!=LOAD || ended)) ||
                     (push && start)) error<=1;
        else case(state)
            LOAD: begin
                if (push) begin
                    if (count>=CAP || count>=65534 || !hit[19:0] ||
                        hit_pos[31:16]>=56 || hit_pos[15:0]>=1024 ||
                        {1'b0,hit_pos[47:32]}<sealed_until) error<=1;
                    else begin
                        rows[count+1]<={hit_pos,hit};
                        count<=count+1'b1;
                    end
                end else if (start) begin
                    if (policy>2 || (sealed_until!=0 && policy!=rule) ||
                        stop<sealed_until) error<=1;
                    rule<=policy;
                    sealed_until<=stop;
                    retire_end<=retire_to;
                    keep_from<=retire_to>=delay_rows ? retire_to-delay_rows : 17'd0;
                    draining<=terminal;
                    cursor<=sorted+1'b1;
                    kept<=0; odd<=0; work<=0;
                    state<=TAKE;
                end
            end
            // The compacted prefix remains sorted. Insert only the suffix
            // of new arrivals, including reports from the other side of a cut.
            TAKE: begin
                if (cursor>count) begin
                    cursor<=1;
                    state<=count==0 ? KICK : REDUCE;
                end else begin
                    entry<=current;
                    insert_at<=cursor;
                    state<=INSERT;
                end
            end
            INSERT: begin
                if (insert_at>1 && previous[27:0]>entry[27:0]) begin
                    rows[insert_at]<=previous;
                    insert_at<=insert_at-1'b1;
                end else begin
                    rows[insert_at]<=entry;
                    cursor<=cursor+1'b1;
                    state<=TAKE;
                end
            end
            REDUCE: begin
                if ({1'b0,current[75:60]}>=sealed_until ||
                    (more && current!=following)) error<=1;
                odd<=more && !odd;
                if (emit) begin
                    rows[kept+1]<=current;
                    kept<=kept+1'b1;
                    if (report_valid) work<=1;
                end
                if (cursor==count) state<=KICK;
                else cursor<=cursor+1'b1;
            end
            KICK: begin
                count<=kept;
                kept<=0;
                cursor<=1;
                state<=work ? RUN : KEEP;
            end
            RUN: begin
                if (kind!=0 && (invalid_slot || !slots)) error<=1;
                if (complete) state<=KEEP;
            end
            KEEP: begin
                // A previously claimed hit remains visible as a competitor
                // until even the oldest open home hit can no longer see it.
                if (draining || cursor>count) begin
                    count<=kept;
                    sorted<=kept;
                    matured<=retire_end;
                    ended<=draining;
                    done<=1;
                    state<=LOAD;
                end else begin
                    if ({1'b0,current[75:60]}>=keep_from) begin
                        rows[kept+1]<=current;
                        kept<=kept+1'b1;
                    end
                    cursor<=cursor+1'b1;
                end
            end
            default: error<=1;
        endcase
    end
endmodule
