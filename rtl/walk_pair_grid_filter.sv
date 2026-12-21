// Build the physical decoder's three input banks directly from the template
// service. Push strict ascending canonical IDs, one per cycle, then assert
// start. Positions are {absolute t, padded x, raw y} in decoder bins.
// All response streams are indexed from zero. Holes (empty) need not be
// trailing, e.g. a truncated inverse page at an early decision cut.
//
// A hash collision costs extra traversal cycles; all matches compare full
// IDs. Capacity failures assert fault. No partial dictionary is accepted.
module walk_pair_grid_filter #(
    parameter integer CAP=8192,
    parameter integer VOTES=4*CAP, LINKS=8*CAP,
    parameter integer INVERSE=512, POSSIBLE=1024
)(
    input wire clk,rst,start,
    input wire [1:0] policy,
    input wire [9:0] width,period,
    input wire push,
    input wire [27:0] hit,
    input wire [47:0] hit_pos,
    input wire [9:0] hit_raw_x,

    output wire req,
    output wire [2:0] op,
    output wire [27:0] vid,
    output wire [15:0] idx,
    input wire ack,
    input wire [133:0] item,
    input wire last,empty,

    output wire [1:0] event_kind,
    output wire [127:0] event_slots,
    output wire [133:0] event_a,event_b,
    output wire packet_valid,
    output wire [7:0] packet,
    output wire [13:0] delta,
    output wire done,fault
);
    localparam IDLE=0, BEGIN_V=1, NEAR=2, LOAD_V=3, CHECK_U=4, FOLLOW_U=5,
               ANCHOR=6, PROBE=7, INSERT=8, KICK=9, RUN=10, REPLY=11;
    reg [3:0] state;
    reg error;
    reg [15:0] count,u,v,cursor;
    reg [31:0] near_count,page_count;
    reg [31:0] anchor_reads,possible_reads,lookups,search_rows;

    // Sparse working set. Slot zero denotes an empty chain.
    reg [73:0] hits [0:CAP];
    reg [32:0] pairs [0:LINKS];
    reg [169:0] votes [0:VOTES];
    wire [73:0] outer=hits[v], inner=hits[u];
    wire [27:0] anchor=outer[27:0];
    wire [15:0] vt=outer[43:28], ut=inner[43:28];
    wire [9:0] vx=outer[53:44], ux=inner[53:44];
    wire [9:0] vy=outer[63:54], uy=inner[63:54];

    // Time buckets have width eight so [t-4,t+4] spans just two buckets.
    // Decoding still tests distance explicitly to reject aliases on wrap.
    reg [15:0] bucket [0:255], older [0:CAP];
    reg [255:0] occupied;
    reg second,have_possible;
    wire [7:0] adjacent=vt[10:3]+(vt[2] ? 8'd1 : 8'hff);
    wire [9:0] dx=vx>ux ? vx-ux : ux-vx;
    wire [9:0] dy=vy>uy ? vy-uy : uy-vy;
    wire [15:0] dt=vt>ut ? vt-ut : ut-vt;
    wire close_pair=dt<=4 && dy<=4 && (dx<=4 || width-dx<=4);

    // Reuse the outer hit's possible endpoints across its entire time
    // neighborhood. Include silent endpoints even if not in the hit bank.
    function automatic [7:0] pkey(input [27:0] a);
        pkey=a[7:0]^a[15:8]^a[23:16]^{a[27:24],4'b0};
    endfunction
    reg [255:0] used;
    reg [15:0] chains [0:255];
    reg [43:0] potential [0:POSSIBLE];
    reg [15:0] size,pos;
    reg [27:0] wanted;
    wire [7:0] key=pkey(item[27:0]);
    wire [43:0] entry=potential[pos];

    // Active endpoint index for anchor membership. Ties are resolved in
    // canonical order after remapping input ports, never by hash order.
    function automatic [9:0] hkey(input [27:0] a);
        hkey=a[9:0]^a[19:10]^{a[27:20],2'b0};
    endfunction
    reg [1023:0] active;
    reg [15:0] heads [0:1023],prev_slot [0:CAP];
    wire [9:0] push_key=hkey(hit);
    wire [27:0] first_id=item[27:0], second_id=item[55:28],
                third_id=item[83:56], fourth_id=item[111:84];
    wire [27:0] tail_id=fourth_id!=0 ? fourth_id : third_id!=0 ? third_id :
                        second_id!=0 ? second_id : first_id;
    wire [9:0] first_key=hkey(first_id);
    wire maybe_active=(second_id==0 || active[first_key]) &&
                      (third_id==0 || active[hkey(second_id)]) &&
                      (fourth_id==0 || active[hkey(third_id)]);
    reg [169:0] candidate;
    reg [1:0] probe_idx;
    reg [31:0] insert_at,base;
    reg end_page;
    wire [27:0] target=candidate[44*probe_idx+:28];
    wire [27:0] next_target=probe_idx==0 ? candidate[71:44] : candidate[115:88];
    // Each anchor is common to all rows in this insertion pass. A longer
    // support sorts first. Lexicographic ties retain physical ROM order.
    function automatic [86:0] rank(input [169:0] row);
        rank={~|row[115:88],~|row[71:44],~|row[27:0],
              row[27:0],row[71:44],row[115:88]};
    endfunction
    wire [169:0] previous=votes[insert_at];

    // Attach both inverse cursors directly to the filter. Keep it in its
    // empty-job HALT state while assembling the first three banks.
    wire [1:0] bank;
    wire [31:0] addr;
    wire query,query_b,inverse_b,finished,invalid;
    wire [27:0] query_id;
    wire [15:0] inverse_addr;
    reg [133:0] a [0:INVERSE-1], b [0:INVERSE-1];
    reg [15:0] fill;
    wire [133:0] inverse_row=inverse_b ? b[inverse_addr] : a[inverse_addr];
    wire [73:0] hit_data=bank==1 ? hits[addr] : 0;
    wire [32:0] near_data=bank==2 ? pairs[addr] : 0;
    wire [169:0] page_data=bank==3 && addr!=0 ? votes[addr] : 0;
    wire [15:0] n=rst ? 0 : count;
    walk_pair_filter #(.CAP(CAP)) filter(
        .reset(rst || state==KICK),.count(n),.reply(state==REPLY),
        .page_size(fill),.done(finished),.*
    );
    assign req=!error && (state==LOAD_V || state==CHECK_U || state==ANCHOR ||
                           (state==RUN && query));
    assign op=state==ANCHOR ? 1 : state==RUN ? 2 : 3;
    assign idx=cursor;
    assign vid=state==RUN ? query_id : state==CHECK_U ? inner[27:0] : anchor;
    assign fault=error || (state==RUN && invalid);
    assign done=fault || (state==RUN && finished);

    task automatic add_pair(input connected);
        begin
            if (near_count>=LINKS) error<=1;
            else begin
                pairs[near_count+1]<={connected,v,u};
                near_count<=near_count+1;
            end
            u<=older[u];
            cursor<=0;
            state<=NEAR;
        end
    endtask

    task automatic next_row(input at_end);
        begin
            if (at_end) begin
                cursor<=0;
                v<=v+1;
                state<=v==count ? KICK : BEGIN_V;
            end else begin
                cursor<=cursor+1;
                state<=ANCHOR;
            end
        end
    endtask

    always @(posedge clk) begin
        if (rst) begin
            state<=IDLE;
            count<=0; near_count<=0; page_count<=0;
            occupied<=0; active<=0;
            cursor<=0; fill<=0; error<=0;
            anchor_reads<=0; possible_reads<=0;
            lookups<=0; search_rows<=0;
        end else if (!error) begin
            if ((state!=IDLE && (push || start)) || (push && start) ||
                (req && ack && !last && cursor==65535)) error<=1;
            case(state)
                IDLE: begin
                    if (push) begin
                        if (count>=CAP || count>=65534 || !hit || hit[19:0]==0 ||
                            (count!=0 && hit<=hits[count][27:0]) ||
                            hit_raw_x>=width || hit_pos[31:16]>=period ||
                            hit_pos[15:0]>=1024) error<=1;
                        else begin
                            hits[count+1]<={hit_pos[25:16],hit_pos[9:0],hit_raw_x,
                                            hit_pos[47:32],hit};
                            prev_slot[count+1]<=active[push_key] ? heads[push_key] : 0;
                            heads[push_key]<=count+1;
                            active[push_key]<=1;
                            count<=count+1;
                        end
                    end else if (start) begin
                        if (!width || period<width || policy>2) error<=1;
                        v<=1;
                        state<=count==0 ? KICK : BEGIN_V;
                    end
                end
                BEGIN_V: begin
                    u<=occupied[vt[10:3]] ? bucket[vt[10:3]] : 0;
                    older[v]<=occupied[vt[10:3]] ? bucket[vt[10:3]] : 0;
                    bucket[vt[10:3]]<=v;
                    occupied[vt[10:3]]<=1;
                    have_possible<=0;
                    second<=0;
                    base<=page_count;
                    state<=NEAR;
                end
                NEAR: begin
                    if (!u) begin
                        if (second) state<=ANCHOR;
                        else begin
                            u<=occupied[adjacent] ? bucket[adjacent] : 0;
                            second<=1;
                        end
                    end else if (!close_pair) u<=older[u];
                    else if (policy==0) add_pair(0);
                    else if (have_possible) state<=CHECK_U;
                    else begin
                        used<=0; size<=0;
                        state<=LOAD_V;
                    end
                end
                LOAD_V: if (ack) begin
                    if (!empty) begin
                        if (size>=POSSIBLE || !item[27:0]) error<=1;
                        else begin
                            potential[size+1]<={used[key] ? chains[key] : 16'd0,item[27:0]};
                            chains[key]<=size+1;
                            used[key]<=1;
                            size<=size+1;
                            possible_reads<=possible_reads+1;
                        end
                    end
                    if (last) begin
                        cursor<=0;
                        have_possible<=1;
                        state<=CHECK_U;
                    end else cursor<=cursor+1;
                end
                CHECK_U: if (ack) begin
                    if (!empty) possible_reads<=possible_reads+1;
                    if (!empty && used[key]) begin
                        wanted<=item[27:0];
                        pos<=chains[key];
                        end_page<=last;
                        state<=FOLLOW_U;
                    end else if (last) add_pair(0);
                    else cursor<=cursor+1;
                end
                FOLLOW_U: begin
                    if (entry[27:0]==wanted) add_pair(1);
                    else if (entry[43:28]!=0) pos<=entry[43:28];
                    else if (end_page) add_pair(0);
                    else begin cursor<=cursor+1; state<=CHECK_U; end
                end
                ANCHOR: if (ack) begin
                    if (!empty) anchor_reads<=anchor_reads+1;
                    if (!empty && (tail_id!=anchor || (!first_id) ||
                        (!second_id && third_id!=0) || (!third_id && fourth_id!=0)))
                        error<=1;
                    if (empty || !maybe_active) next_row(last);
                    else begin
                        // Drop absent signatures only after checking all
                        // hash collisions. They cannot win a vote.
                        candidate<={item[133:112],v,
                                    16'b0,fourth_id!=0 ? third_id : 28'd0,
                                    16'b0,third_id!=0 ? second_id : 28'd0,
                                    16'b0,second_id!=0 ? first_id : 28'd0};
                        end_page<=last;
                        insert_at<=page_count;
                        probe_idx<=0;
                        pos<=heads[first_key];
                        state<=second_id!=0 ? PROBE : INSERT;
                    end
                end
                PROBE: begin
                    if (hits[pos][27:0]!=target) begin
                        if (prev_slot[pos]!=0) pos<=prev_slot[pos];
                        else next_row(end_page);
                    end else begin
                        candidate[44*probe_idx+28+:16]<=pos;
                        if (probe_idx==2 || !next_target) state<=INSERT;
                        else begin
                            probe_idx<=probe_idx+1;
                            pos<=heads[hkey(next_target)];
                        end
                    end
                end
                INSERT: begin
                    if (page_count>=VOTES) error<=1;
                    else if (insert_at>base && rank(candidate)<rank(previous)) begin
                        votes[insert_at+1]<=previous;
                        insert_at<=insert_at-1;
                    end else begin
                        votes[insert_at+1]<=candidate;
                        page_count<=page_count+1;
                        next_row(end_page);
                    end
                end
                KICK: state<=RUN;
                RUN: if (query && ack) begin
                    if (cursor==0) lookups<=lookups+1;
                    if (!empty) begin
                        if (fill>=INVERSE || fill==65535) error<=1;
                        else begin
                            if (query_b) b[fill]<=item;
                            else a[fill]<=item;
                            fill<=fill+1;
                            search_rows<=search_rows+1;
                        end
                    end
                    if (last) begin state<=REPLY; cursor<=0; end
                    else cursor<=cursor+1;
                end
                REPLY: begin state<=RUN; fill<=0; end
                default: error<=1;
            endcase
        end
    end
endmodule
