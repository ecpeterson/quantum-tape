// d=7 resident graph, generated with python -m php.walk_signed_rtl.
// The large tables each have one synchronous read port. The ten-word
// signed mask dictionary is a combinational lookup. For a logic-only
// estimate define WALK_ROM_MACROS and count the memories separately.
`ifdef WALK_ROM_MACROS
(* blackbox *)
`endif
module walk_signed_tables (
    input wire clk,
    input wire [10:0] row_at,
    input wire [14:0] label_at,
    input wire [16:0] map_at,
    input wire [17:0] arc_at,
    output reg [74:0] page,
    output reg [8:0] label,
    output reg [33:0] descriptor,
    output reg [47:0] rule,
    output reg [24:0] port,
    output wire [27:0] sign
);
`ifndef WALK_ROM_MACROS
    `include "signed_sizes.svh"
    reg [74:0] rows [0:N_ROWS-1];
    reg [8:0] labels [0:N_LABELS-1];
    reg [14:0] mapping [0:N_MAPPING-1], arcs [0:N_ARCS-1];
    reg [33:0] descriptors [0:N_DESCRIPTORS-1];
    reg [47:0] rules [0:N_RULES-1];
    reg [24:0] ports [0:N_PORTS-1];
    reg [27:0] masks [0:N_MASKS-1];
    initial begin
        $readmemh("rows.hex", rows);
        $readmemh("labels.hex", labels);
        $readmemh("mapping.hex", mapping);
        $readmemh("descriptors.hex", descriptors);
        $readmemh("rules.hex", rules);
        $readmemh("arcs.hex", arcs);
        $readmemh("ports.hex", ports);
        $readmemh("masks.hex", masks);
    end
    reg [14:0] mapped, arc;
    always @(posedge clk) begin
        page <= rows[row_at];
        label <= labels[label_at];
        mapped <= mapping[map_at];
        descriptor <= descriptors[mapped];
        rule <= rules[descriptor[9:0]];
        arc <= arcs[arc_at];
        port <= ports[arc];
    end
    assign sign = masks[port[3:0]];
`endif
endmodule

// One ordered stream per reset. Sample a 416-bit site-meter frame on
// start && ready, length in [415:400]. The last seven rows are either
// PARK reports (23) or a local REJECT drain (63). All words refer to
// detector order at the physical pins. There is no future opcode input.
// done strobes partial after each update, *before* the two banks shift.
// An overflow or a protocol error invalidates the job until reset.
module walk_signed_decoder #(
    parameter integer CAP=40, PAIRS=128, SLOTS=8
) (
    input wire clk, rst, start,
    input wire [5:0] op,
    input wire [7:0] row,
    input wire [415:0] frame,
    output wire ready,
    output reg done,
    output wire failed,
    output reg [13:0] correction,
    output reg retire, early, decision,
    output reg [13:0] partial
);
    `include "signed_sizes.svh"
    localparam integer P=CAP>1 ? $clog2(CAP) : 1, A=PAIRS>1 ? $clog2(PAIRS) : 1;
    localparam [4:0] IDLE=0, HEADER=1, PIN=2, FLUSH=3, SEED=4, BEGIN_ROW=5,
        PICK=6, LOOKUP=7, DESC=8, WARM=9, SCAN=10, SELECT=11, SCORE=12,
        WIN=13, EMIT=14, FINISH=15, ADVANCE=16;
    localparam [1:0] GRAPH=0, HINT=1, EXIT=2;
    reg [4:0] phase;
    reg [1:0] mode;
    reg bad, initialized, upper, terminal;
    reg [5:0] action, previous;
    reg [7:0] step, expected_row;
    reg [15:0] width;
    reg [27:0] packet;
    wire tail = row < 7 && op != 14;
    wire [11:0] base = row_page({tail ? previous : 6'd63, op});
    wire [74:0] page;
    wire [8:0] label;
    wire [33:0] descriptor;
    wire [47:0] rule;
    wire [24:0] port;
    wire [27:0] sign;
    wire [5:0] length = descriptor[15:10];
    wire bound = rule[47];
    wire [27:0] direct = rule[46:19];  // boundary, or aligned base
    wire [13:0] tag = rule[18:5];
    wire [4:0] site = rule[4:0];

    // Reuse a priority encoder for the lab bitmap and the canonical
    // bitmap. Allocating in ascending order preserves the reference
    // promotion order even when older hits leave holes in the store.
    reg [399:0] pins, sorted;
    reg pending;
    reg [14:0] labels_base;
    reg [16:0] pages [0:2];
    wire [399:0] bits = phase==SEED ? sorted : pins;
    wire [399:0] first = bits & -bits;
    reg [8:0] ordinal;
    integer i;
    always @* begin
        ordinal = 0;
        for (i=0; i<400; i=i+1) ordinal = ordinal | (i[8:0] & {9{first[i]}});
    end

    // Age is implicit in two bit planes. At most three physical rows
    // coexist. No charge is silently overwritten when CAP is reached.
    reg [CAP-1:0] live, oldest, middle, todo, bounded, hinted, shifted;
    reg [8:0] index [0:CAP-1];
    reg [1:0] degree [0:CAP-1];
    reg [27:0] boundary [0:CAP-1], hints [0:CAP-1];
    reg [P-1:0] src;
    reg [17:0] cursor;
    reg [5:0] left;
    wire [CAP-1:0] select_set = phase==SEED ? ~live : todo;
    wire [CAP-1:0] one = select_set & -select_set;
    function automatic [P-1:0] slot(input [CAP-1:0] hit);
        integer k;
        begin
            slot = 0;
            for (k=0; k<CAP; k=k+1) slot = slot | (k[P-1:0] & {P{hit[k]}});
        end
    endfunction
    wire [P-1:0] pick = slot(one);
    wire [P-1:0] lookup = phase==PICK ? pick : src;
    wire [1:0] age = {oldest[lookup],middle[lookup]};
    wire [16:0] address = pages[age] + index[lookup];
    walk_signed_tables rom (
        .clk(clk), .row_at(base[10:0]+row), .label_at(labels_base+ordinal),
        .map_at(address), .arc_at(phase==DESC ? descriptor[33:16] : cursor),
        .page(page), .label(label), .descriptor(descriptor),
        .rule(rule), .port(port), .sign(sign)
    );

    // For each active source, stream its incident edges and search the
    // sparse window in parallel. Degree-only arcs are essential, including
    // the edges of younger endpoints. The degree saturates at three.
    wire [8:0] target = index[src] + port[22:14];
    wire [1:0] kind = port[13:12];  // degree only, forward unit, double
    wire [CAP-1:0] hit;
    genvar j;
    generate for (j=0; j<CAP; j=j+1) begin: cam
        assign hit[j] = live[j] && {oldest[j],middle[j],index[j]}=={port[24:23],target};
    end endgenerate
    wire [P-1:0] dst = slot(hit);
    wire [25:0] rank_key = {port[11:4],index[src],target};

    // A monotone greedy pass over *present* pairs only. Since eligibility
    // depends on frozen degrees, each unit pair belongs to its first
    // eligible pass. Removing endpoints can only disable later pairs.
    localparam integer CW=2*P+55;
    reg [CW-1:0] pairs [0:PAIRS-1], candidate;
    reg [A:0] n, at;
    wire [P-1:0] a, b;
    wire two;
    wire [25:0] rank_bits;
    wire [27:0] pair_sign;
    assign {a,b,two,rank_bits,pair_sign} = candidate;
    wire [1:0] pass = two ? 3 : (degree[a]<2 || degree[b]<2) ? 0 :
                      (degree[a]<3 || degree[b]<3) ? 1 : 2;
    wire [27:0] score = {pass,rank_bits};
    reg [P-1:0] u, v;
    reg found, deferred;
    reg [27:0] best, floor_key, chosen;
    wire store = phase==SCAN && mode==GRAPH && |hit && kind!=0;
    always @(posedge clk) begin
        if (store && n<PAIRS) pairs[n[A-1:0]] <= {src,dst,kind[1],rank_key,sign};
        candidate <= pairs[phase==SELECT ? 0 : at[A-1:0]];
    end
    wire postpone = best[27:26]==3 && bounded[u] && !oldest[v];
    wire unit_pair = best[27:26]!=3;
    wire [CAP-1:0] one_u = {{(CAP-1){1'b0}},1'b1} << u;
    wire [CAP-1:0] one_v = {{(CAP-1){1'b0}},1'b1} << v;

    // The minimum unsigned hint wins. A hint surviving row 6 can only
    // have been generated in rows 5 or 6. The compiler verifies that
    // *all* terms there live entirely in the upper bank. Lazily shift
    // the hint on access, avoiding a bulk rewrite at every handoff.
    wire [P-1:0] h = phase==WIN ? v : dst;
    wire [27:0] proposal = chosen ^ boundary[(phase==WIN || src==v) ? u : v]
                               ^ (phase==WIN ? 28'd0 : sign);
    wire [27:0] prior_hint = shifted[h] ? {14'd0,hints[h][27:14]} : hints[h];
    wire [27:0] exit_hint = shifted[src] ? {14'd0,hints[src][27:14]} : hints[src];
    wire offer = (phase==WIN && found && postpone) ||
                 (phase==SCAN && mode==HINT && !kind[1] && |hit);
    wire update_hint = offer && (!hinted[h] || proposal < prior_hint);
    wire [27:0] exit_word = hinted[src] ? exit_hint : direct;

    wire bank_ready, bank_done, bank_failed, occupied;
    wire [7:0] count;
    wire [6:0] tick;
    wire [13:0] delta;
    wire transfer = tail && row==2 && op!=63;
    wire promote = !hinted[src] && !bound && tag!=0;
    wire retiring = step==6 && action!=14;
    wire [27:0] result = packet ^ (upper ? {delta,14'd0} : {14'd0,delta});
    // Return just bit 10 as soon as the compiler's support bound,
    // two rows of hint retirement and an empty chart bank allow it.
    // Always emit the original +92 checkpoint as well. No early clearing
    // of charts or packets. Keep checking the sign until the T commit.
    reg delivered, promised;
    wire release_sign = action==22 && !delivered &&
                        ((step>=T_RELEASE && count==0) || step==92);
    assign failed = bad || bank_failed;
    assign ready = !rst && !failed && phase==IDLE && bank_ready;
    walk_chart_bank #(.SLOTS(SLOTS)) bank (
        .clk(clk), .rst(rst), .start(start && ready), .op(op), .transfer(transfer),
        .add(phase==EMIT && bank_ready && promote), .mask(tag), .site(site),
        .finish(phase==FINISH && bank_ready), .ready(bank_ready), .done(bank_done),
        .failed(bank_failed), .correction(delta), .count(count), .tick(tick),
        .occupied(occupied)
    );

    always @(posedge clk) begin
        if (rst) begin
            phase <= IDLE;
            bad <= 0;
            initialized <= 0;
            terminal <= 0;
            expected_row <= 0;
            previous <= 63;
            done <= 0;
            retire <= 0;
            early <= 0;
            decision <= 0;
            delivered <= 0;
            correction <= 0;
            partial <= 0;
            live <= 0;
            oldest <= 0;
            middle <= 0;
            hinted <= 0;
            shifted <= 0;
            packet <= 0;
        end else begin
            done <= 0;
            if (start && !ready) bad <= 1;
            if (update_hint) begin
                hinted[h] <= 1;
                shifted[h] <= 0;
                hints[h] <= proposal;
            end
            case (phase)
                IDLE: if (start && ready) begin
                    if (!base[11] || row>=112 || row!=expected_row || terminal ||
                        (!initialized && op!=14) || (initialized && row==0 && op==14) ||
                        (row!=0 && op!=action)) bad <= 1;
                    initialized <= 1;
                    step <= row;
                    action <= op;
                    upper <= tail && row>=2 && op!=63;
                    if (row==111) previous <= op;
                    expected_row <= row==111 ? 0 : row+1'b1;
                    terminal <= (op==23 || op==63) && row==6;
                    width <= frame[415:400];
                    pins <= frame[399:0];
                    sorted <= 0;
                    pending <= 0;
                    oldest <= live & middle;
                    middle <= live & ~middle;
                    n <= 0;
                    deferred <= 0;
                    phase <= HEADER;
                end
                HEADER: begin
                    if (width!=page[74:66] || |(pins >> width[8:0])) bad <= 1;
                    {labels_base,pages[2],pages[1],pages[0]} <= page[65:0];
                    phase <= |pins ? PIN : BEGIN_ROW;
                end
                PIN: begin
                    if (pending) sorted[label] <= 1;
                    pending <= 1;
                    pins <= pins ^ first;
                    if (pins==first) phase <= FLUSH;
                end
                FLUSH: begin
                    sorted[label] <= 1;
                    phase <= SEED;
                end
                SEED: begin
                    if (&live) bad <= 1;
                    live[pick] <= 1;
                    index[pick] <= ordinal;
                    hinted[pick] <= 0;
                    shifted[pick] <= 0;
                    sorted <= sorted ^ first;
                    if (sorted==first) phase <= BEGIN_ROW;
                end
                BEGIN_ROW: begin
                    mode <= |(live & (live-1'b1)) ? GRAPH : EXIT;
                    todo <= live;
                    phase <= |oldest ? PICK : FINISH;
                end
                PICK: begin
                    if (|todo) begin
                        src <= pick;
                        todo <= todo ^ one;
                        phase <= LOOKUP;
                    end else phase <= mode==EXIT ? FINISH : SELECT;
                end
                LOOKUP: phase <= DESC;
                DESC: begin
                    cursor <= descriptor[33:16]+1'b1;
                    left <= length;
                    phase <= mode==EXIT ? EMIT : WARM;
                end
                WARM: begin
                    if (mode==GRAPH) begin
                        bounded[src] <= bound;
                        boundary[src] <= direct;
                        degree[src] <= 0;
                    end
                    cursor <= cursor+1'b1;
                    phase <= left==0 ? PICK : SCAN;
                end
                SCAN: begin
                    if (mode==GRAPH && |hit && !kind[1] && degree[src]!=3)
                        degree[src] <= degree[src]+1'b1;
                    if (store) begin
                        if (n==PAIRS) bad <= 1;
                        else n <= n+1'b1;
                    end
                    cursor <= cursor+1'b1;
                    left <= left-1'b1;
                    if (left==1) phase <= PICK;
                end
                SELECT: begin
                    at <= 1;
                    found <= 0;
                    phase <= n==0 ? WIN : SCORE;
                end
                SCORE: begin
                    if (live[a] && live[b] && (!deferred || score>floor_key) &&
                        (!found || score<best)) begin
                        u <= a;
                        v <= b;
                        best <= score;
                        chosen <= pair_sign;
                        found <= 1;
                    end
                    at <= at+1'b1;
                    if (at==n) phase <= WIN;
                end
                WIN: begin
                    if (!found) begin
                        mode <= EXIT;
                        todo <= oldest & live;
                        phase <= PICK;
                    end else if (postpone) begin
                        deferred <= 1;
                        floor_key <= best;
                        phase <= SELECT;
                    end else begin
                        live <= live & ~(one_u | one_v);
                        packet <= packet ^ chosen;
                        if (unit_pair && (bounded[u] || bounded[v])) begin
                            mode <= HINT;
                            todo <= (bounded[u] ? one_v : 0) | (bounded[v] ? one_u : 0);
                            phase <= PICK;
                        end else phase <= SELECT;
                    end
                end
                EMIT: if (bank_ready) begin
                    packet <= packet ^ exit_word;
                    live[src] <= 0;
                    phase <= PICK;
                end
                FINISH: if (bank_ready) phase <= ADVANCE;
                ADVANCE: if (bank_done) begin
                    packet <= retiring ? {14'd0,result[27:14]} : result;
                    if (retiring) shifted <= hinted & live;
                    partial <= result[13:0];
                    correction <= retiring ? result[13:0] : 0;
                    early <= action==22 && step==92;
                    decision <= release_sign;
                    if (delivered && result[10]!=promised) bad <= 1;
                    if (retiring) delivered <= 0;
                    else if (release_sign) begin
                        delivered <= 1;
                        promised <= result[10];
                    end
                    retire <= retiring;
                    if (action==63 && retiring && (occupied || |live || |result[27:14])) bad <= 1;
                    done <= 1;
                    phase <= IDLE;
                end
                default: bad <= 1;
            endcase
        end
    end
endmodule
