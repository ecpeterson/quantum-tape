// One bounded sparse detector bank for the physical stage. Addresses refer
// to already stitched checks. ID zero and slot zero are padding. Slots are
// allocated in increasing canonical address order. The anchor ROM enumerates
// ALL signatures on those anchors in physical page order. A slot hint for
// a non-anchor detector is a candidate only: its full address must match.
//
// Each RAM read here is combinational. The inverse index has a request
// interface so a large shared dictionary can stall this unit. Entries with
// more than four endpoints require a wider physical book. The local queue
// and diameter limits are the measured arity and diameter bounds doubled
// and quadrupled respectively. Overflow of either bound falls back to the
// guarded votes; it is not a hardware error.
module walk_pair_filter #(
    parameter integer CAP = 8192
)(
    input  wire clk, reset,
    input  wire [1:0] policy, // 0 guard, 1 pairs, 2 defer
    input  wire [15:0] count,
    input  wire [31:0] near_count, page_count,
    input  wire [9:0] width, period,

    // Dense ROMs are read from 1. One row per enabled clock.
    output wire [31:0] addr,
    output wire [1:0] bank, // 1 hit, 2 unordered nearby pair, 3 anchor page
    input  wire [73:0] hit_data, // {padded x, y, x, time, ID}
    input  wire [32:0] near_data, // {possible shared check, j, i}
    input  wire [169:0] page_data, // {mask, anchor, 3x{slot hint, ID}}

    // Query the inverse physical dictionary for a vertex, including
    // unobserved vertices. A and B have separate cursors.
    output wire query, query_b,
    output wire [27:0] query_id,
    input  wire reply, // high for a complete page (may be empty)
    input  wire [15:0] page_size,
    output wire [15:0] inverse_addr, // zero-based
    output wire inverse_b,
    input  wire [133:0] inverse_row, // {packet address and mask, four IDs}

    // event_kind pulses: 1 surviving provisional claim, 2 replacement,
    // 3 unclaimed detector to boxes. Output sink accepts one per clock.
    output reg [1:0] event_kind,
    output reg [127:0] event_slots,
    output reg [133:0] event_a, event_b,
    output reg packet_valid,
    output reg [7:0] packet,
    output reg [13:0] delta,
    output reg done, invalid
);
    localparam LOAD=1, NEAR=2, VOTE=3, CONFIRM=4, SEED=5, GROW=6,
        ASSESS=7, QUERY_A=8, SCAN_A=9, TRY_A=10, QUERY_B=11,
        SCAN_B=12, INSTALL=13, OFFER=14, SEND=15, DRAIN=16, HALT=17;
    reg [4:0] state;
    reg [31:0] ptr;
    reg [15:0] seed;
    reg [27:0] id [0:CAP];
    reg [15:0] when_seen [0:CAP];
    reg [9:0] x [0:CAP], y [0:CAP], px [0:CAP];
    reg [3:0] degree [0:CAP];
    reg [15:0] neighbor [0:8*CAP+7];
    reg veto [0:CAP], seen [0:CAP], claimed [0:CAP], keep [0:CAP];
    reg [2:0] arity [0:CAP];
    reg [31:0] best [0:CAP];
    reg [15:0] owner [0:CAP];
    reg [15:0] fifo [0:7];
    reg [3:0] length, head, edge_idx;
    reg [15:0] a_count, b_count, a_idx, b_idx;
    reg [111:0] complement;
    reg [27:0] b_min;
    reg [133:0] chosen_a, chosen_b;
    reg replace_group, keep_group;
    reg [13:0] accum [0:255];
    reg [7:0] last_packet, drain_index;

    assign bank = state==LOAD ? 1 : state==NEAR ? 2 :
        state==VOTE || state==CONFIRM || state==SEND ? 3 : 0;
    assign addr = state==CONFIRM || state==SEND ? best[seed] : ptr;
    assign query = state==QUERY_A || state==QUERY_B;
    assign query_b = state==QUERY_B;
    assign query_id = query_b ? b_min : id[seed];
    assign inverse_b = state==SCAN_B;
    assign inverse_addr = inverse_b ? b_idx : a_idx;
    // Use explicit ports for degree reads used as RAM write addresses.
    wire [3:0] degree_u = degree[near_data[15:0]];
    wire [3:0] degree_v = degree[near_data[31:16]];

    function automatic [15:0] diff(input [15:0] a, b);
        diff = a>b ? a-b : b-a;
    endfunction

    function automatic [15:0] wrap(input [9:0] a,b,w);
        reg [15:0] dist0;
        begin
            dist0 = diff(a,b);
            wrap = dist0 < w-dist0 ? dist0 : w-dist0;
        end
    endfunction

    // Pair search compares detector sets, independent of endpoint order.
    function automatic contains(input [111:0] row, input [27:0] v);
        begin
            contains = v!=0 && (v==row[27:0] || v==row[55:28] ||
                v==row[83:56] || v==row[111:84]);
        end
    endfunction

    task automatic charge(input [21:0] a,b);
        reg [7:0] k,l;
        begin
            k = a[21:14];
            l = b[21:14];
            if (k==l) accum[k] <= accum[k] ^ a[13:0] ^ b[13:0];
            else begin
                accum[k] <= accum[k] ^ a[13:0];
                accum[l] <= accum[l] ^ b[13:0];
            end
            if (k>last_packet || l>last_packet) last_packet <= k>l ? k : l;
        end
    endtask

    // The only variable-length loops in the algorithm are FSM transitions.
    // Local temporary values below are blocking combinational expressions.
    always @(posedge clk) begin : update
        integer i,k;
        reg [15:0] u,v,w,anchor;
        reg [2:0] size;
        reg [15:0] slots [0:3];
        reg valid, duplicate, oversize, complete;
        reg [3:0] tally;
        reg [111:0] other;
        reg [27:0] vertex, least;
        reg [127:0] all_slots;

        event_kind <= 0;
        packet_valid <= 0;
        if (reset) begin
            state <= count==0 ? HALT : LOAD;
            invalid <= count>CAP || count==65535 || policy>2;
            ptr <= 1;
            seed <= 1;
            done <= 0;
            id[0] <= 0;
            best[0] <= 0;
            last_packet <= 0;
            drain_index <= 0;
            for (i=0;i<256;i=i+1) accum[i] <= 0;
        end else if (invalid) done <= 1;
        else case (state)
            LOAD: begin
                {px[ptr],y[ptr],x[ptr],when_seen[ptr],id[ptr]} <= hit_data;
                if (hit_data[27:0]==0 || (ptr>1 && hit_data[27:0]<=id[ptr-1]))
                    invalid <= 1;
                arity[ptr] <= 0;
                best[ptr] <= 0;
                owner[ptr] <= 0;
                veto[ptr] <= 0;
                degree[ptr] <= 0;
                seen[ptr] <= 0;
                claimed[ptr] <= 0;
                keep[ptr] <= 0;
                ptr <= ptr+1;
                if (ptr==count) begin
                    ptr <= 1;
                    state <= near_count!=0 ? NEAR : page_count!=0 ? VOTE : CONFIRM;
                end
            end
            NEAR: begin
                u = near_data[15:0];
                v = near_data[31:16];
                if (!u || !v || u==v || u>count || v>count) invalid <= 1;
                if (diff(when_seen[u],when_seen[v])<=2 && diff(y[u],y[v])<=2 &&
                    wrap(px[u],px[v],period)<=2) begin
                    veto[u] <= 1;
                    veto[v] <= 1;
                end
                if (policy!=0 && near_data[32] && diff(when_seen[u],when_seen[v])<=4 &&
                        diff(y[u],y[v])<=4 && wrap(x[u],x[v],width)<=4) begin
                    if (degree_u<8) begin
                        neighbor[8*u+degree_u] <= v;
                        degree[u] <= degree_u+1;
                    end
                    if (degree_v<8) begin
                        neighbor[8*v+degree_v] <= u;
                        degree[v] <= degree_v+1;
                    end
                end
                ptr <= ptr+1;
                if (ptr==near_count) begin
                    ptr <= 1;
                    state <= page_count!=0 ? VOTE : CONFIRM;
                end
            end
            VOTE,CONFIRM,SEND: begin
                anchor = page_data[147:132];
                size = 1;
                valid = anchor!=0 && anchor<=count;
                slots[3] = anchor;
                for (i=0;i<3;i=i+1) begin
                    vertex = page_data[44*i+:28];
                    u = page_data[44*i+28+:16];
                    slots[i] = vertex==0 ? 0 : u;
                    if (vertex!=0) begin
                        size = size+1;
                        if (u==0 || u>count || id[u]!=vertex) valid = 0;
                    end
                end
                if (state==VOTE) begin
                    // Equal-size ties retain the first physical ROM address.
                    if (valid) for (i=0;i<4;i=i+1) begin
                        u = slots[i];
                        if (u!=0 && size>arity[u]) begin
                            arity[u] <= size;
                            best[u] <= ptr;
                        end
                    end
                    ptr <= ptr+1;
                    if (ptr==page_count) state <= CONFIRM;
                end else begin
                    seed <= seed+1;
                    if (state==CONFIRM) begin
                        if (best[seed]==0 || seed!=anchor || (size==1 && veto[seed])) valid = 0;
                        for (i=0;i<4;i=i+1)
                            if (slots[i]!=0 && best[slots[i]]!=best[seed]) valid = 0;
                        if (valid) begin
                            keep[seed] <= policy!=2;
                            for (i=0;i<4;i=i+1)
                                if (slots[i]!=0) owner[slots[i]] <= seed;
                        end
                        if (seed==count) begin
                            seed <= 1;
                            state <= policy==0 ? SEND : SEED;
                        end
                    end else begin
                        if (keep[seed]) begin
                            event_kind <= 1;
                            event_slots <= {64'b0,seed,slots[2],slots[1],slots[0]};
                            event_a <= {page_data[169:148],112'b0};
                            event_b <= 0;
                            charge(page_data[169:148],0);
                        end else if (!claimed[seed] && (owner[seed]==0 || !keep[owner[seed]])) begin
                            event_kind <= 3;
                            event_slots <= seed;
                        end
                        if (seed==count) state <= DRAIN;
                    end
                end
            end
            SEED: begin
                if (seed>count) begin
                    seed <= 1;
                    state <= SEND;
                end else if (seen[seed]) seed <= seed+1;
                else begin
                    fifo[0] <= seed;
                    length <= 1;
                    head <= 0;
                    edge_idx <= 0;
                    state <= GROW;
                end
            end
            GROW: begin
                u = fifo[head[2:0]];
                oversize = degree[u]>=8;
                if (edge_idx<degree[u]) begin
                    v = neighbor[8*u+edge_idx];
                    duplicate = 0;
                    for (i=0;i<8;i=i+1) if (i<length) begin
                        w = fifo[i];
                        if (w==v) duplicate = 1;
                        if (diff(when_seen[w],when_seen[v])>8 || diff(y[w],y[v])>8 ||
                            wrap(x[w],x[v],width)>8) oversize = 1;
                    end
                    if (!duplicate) begin
                        if (length==8) oversize = 1;
                        else begin
                            fifo[length[2:0]] <= v;
                            length <= length+1;
                        end
                    end
                    edge_idx <= edge_idx+1;
                end else if (head+1==length) state <= ASSESS;
                else begin head <= head+1; edge_idx <= 0; end
                // Every seed in an oversized component gets the same bounded
                // test. No partial component is ever installed.
                if (oversize) begin seed <= seed+1; state <= SEED; end
            end
            ASSESS: begin
                complete = 1;
                tally = 0;
                for (i=0;i<8;i=i+1) if (i<length) begin
                    u = fifo[i];
                    seen[u] <= 1;
                    if (owner[u]==0) complete = 0;
                    if (owner[u]==u) tally = tally+1;
                end
                keep_group <= complete && tally<=2;
                replace_group <= 0;
                state <= complete && tally<=2 ? INSTALL : QUERY_A;
            end
            QUERY_A: if (reply) begin
                a_idx <= 0;
                a_count <= page_size;
                state <= page_size==0 ? INSTALL : SCAN_A;
            end
            SCAN_A, TRY_A: begin
                // The observed pivot belongs to A alone. Any B must equal
                // A XOR the observed group, even when B is entirely hidden.
                tally = 0;
                other = 0;
                least = {28{1'b1}};
                for (i=0;i<8;i=i+1) if (i<length) begin
                    vertex = id[fifo[i]];
                    if (!contains(inverse_row[111:0],vertex)) begin
                        if (tally<4) other[tally*28+:28] = vertex;
                        if (vertex<least) least = vertex;
                        tally = tally+1;
                    end
                end
                for (i=0;i<4;i=i+1) begin
                    vertex = inverse_row[28*i+:28];
                    duplicate = vertex==0;
                    for (k=0;k<8;k=k+1)
                        if (k<length && vertex==id[fifo[k]]) duplicate = 1;
                    if (!duplicate) begin
                        if (tally<4) other[tally*28+:28] = vertex;
                        if (vertex<least) least = vertex;
                        tally = tally+1;
                    end
                end
                if (tally==0) begin
                    chosen_a <= inverse_row;
                    chosen_b <= 0;
                    replace_group <= 1;
                    state <= INSTALL;
                end else if (state==TRY_A && tally<=4) begin
                    b_min <= least;
                    complement <= other;
                    state <= QUERY_B;
                end else if (a_idx+1<a_count) a_idx <= a_idx+1;
                else if (state==SCAN_A) begin a_idx <= 0; state <= TRY_A; end
                else state <= INSTALL;
            end
            QUERY_B: if (reply) begin
                b_count <= page_size;
                b_idx <= 0;
                if (page_size!=0) state <= SCAN_B;
                else if (a_idx+1<a_count) begin a_idx <= a_idx+1; state <= TRY_A; end
                else state <= INSTALL;
            end
            SCAN_B: begin
                valid = 1;
                for (i=0;i<4;i=i+1) begin
                    vertex = inverse_row[28*i+:28];
                    if (vertex!=0 && !contains(complement,vertex)) valid = 0;
                    vertex = complement[28*i+:28];
                    if (vertex!=0 && !contains(inverse_row[111:0],vertex)) valid = 0;
                end
                if (valid) begin
                    // Store B here and retrieve the held A cursor in OFFER.
                    chosen_b <= inverse_row;
                    replace_group <= 1;
                    state <= OFFER;
                end else if (b_idx+1<b_count) b_idx <= b_idx+1;
                else if (a_idx+1<a_count) begin a_idx <= a_idx+1; state <= TRY_A; end
                else state <= INSTALL;
            end
            OFFER: begin chosen_a <= inverse_row; state <= INSTALL; end
            INSTALL: begin
                all_slots = 0;
                for (i=0;i<8;i=i+1) if (i<length) begin
                    u = fifo[i];
                    all_slots[16*i+:16] = u;
                    // Every provisional proposal lies entirely within one
                    // component. Update its anchor exactly once.
                    if (owner[u]==u) keep[u] <= keep_group || (!replace_group && policy!=2);
                    if (replace_group) claimed[u] <= 1;
                end
                if (replace_group) begin
                    event_kind <= 2;
                    event_slots <= all_slots;
                    event_a <= chosen_a;
                    event_b <= chosen_b;
                    charge(chosen_a[133:112],chosen_b[133:112]);
                end
                seed <= seed+1;
                state <= SEED;
            end
            DRAIN: begin
                if (accum[drain_index]!=0) begin
                    packet_valid <= 1;
                    packet <= drain_index;
                    delta <= accum[drain_index];
                end
                drain_index <= drain_index+1;
                if (drain_index==last_packet) state <= HALT;
            end
            HALT: done <= 1;
            default: invalid <= 1;
        endcase
    end
endmodule
