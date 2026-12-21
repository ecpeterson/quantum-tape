// Streaming physical mechanism proposals. Each hit ID has FAN ROM
// entries. Include each mechanism only at its largest detector ID, using
// copies of that anchor ID to pad short mechanisms. IDs increase across
// rows. After loading an entire row, all earlier members of a mechanism
// anchored in this row are available, including others of the same row.
//
// A reply arrives after LATENCY rising edges. rom_data fields from least significant
// to most significant are label, DEG-1 other IDs, key and present.
// A smaller unique key wins among mechanisms hitting equally many slots.
// SPAN bounds the row difference of any two hits of one mechanism.
// TRIM=1 requires a dense page with all absent entries at the end.
module walk_stream_channels #(
    parameter integer N=24, ID=20, W=42, K=24, SPAN=3, FAN=32, DEG=6, T=12,
    parameter integer TRIM=0, LATENCY=1,
    parameter integer OWNER_LO=0, OWNER_HI=64,
    parameter integer ISOLATE=0, PERIOD=56, C=6,
    localparam integer SHIFT=$clog2(FAN)
)(
    input wire clk, rst,
    input wire in_valid, in_end, in_last,
    input wire [ID-1:0] in_id,
    input wire [C-1:0] in_x, in_y,
    output wire in_ready,
    output wire out_valid, out_end, out_last,
    output wire [ID-1:0] out_id,
    output wire [C-1:0] out_x, out_y,
    input wire out_ready,
    output wire rom_en,
    output wire [ID+SHIFT-1:0] rom_addr,
    input wire [W+(DEG-1)*ID+K:0] rom_data,
    output wire commit,
    output wire [T-1:0] commit_time,
    output wire [W-1:0] delta,
    output wire [N-1:0] selected,
    output wire [N*K-1:0] win_keys,
    output wire [N-1:0] occupied,
    output logic overflow
);
    localparam integer WAIT_ROWS=2*SPAN;
    localparam integer AGE=SPAN>0 ? $clog2(WAIT_ROWS+1) : 1;
    localparam integer CW=FAN>1 ? SHIFT : 1;
    localparam [2:0] LOAD=0, PREP=1, SCAN=2, DRAIN=3, CLOSE=4, SEND=5, NEXT=6, DONE=7;
    logic [2:0] state;
    logic [T-1:0] now_cell;
    logic padding;
    logic [AGE-1:0] tail;
    logic [N-1:0] live, anchors, send_mask;
    logic [CW-1:0] index;
    logic [ID-1:0] ids [0:N-1];
    logic [C-1:0] xs [0:N-1], ys [0:N-1];
    logic [AGE-1:0] age [0:N-1];

    function automatic [N-1:0] first(input [N-1:0] a);
        first = a & -a;
    endfunction
    wire [N-1:0] vacant = first(~live);
    wire [N-1:0] focus = first(anchors);
    wire [N-1:0] sending = first(send_mask);
    wire [N-1:0] recent, expiring, erase, home;
    assign occupied = live;
    assign in_ready = state==LOAD;
    assign out_valid = state==SEND;
    assign out_end = !(|send_mask);
    assign out_last = out_end && padding && tail==0;
    assign commit = state==CLOSE && now_cell>=WAIT_ROWS;
    assign commit_time = now_cell-WAIT_ROWS;
    wire [N-1:0] retire = commit ? expiring : {N{1'b0}};

    // SCAN and SEND never coincide. Use a shared one-hot selector for
    // the address and output ID. Unused ID bits are zero on end tokens.
    wire [N-1:0] read_slot = state==SCAN ? focus : sending;
    wire [ID+2*C-1:0] info [0:N-1];
    wire [ID+2*C-1:0] chosen;
    for (genvar i=0; i<N; i=i+1) begin : taps
        assign home[i]=xs[i]>=OWNER_LO && xs[i]<OWNER_HI;
        assign info[i] = {ids[i],xs[i],ys[i]};
        assign recent[i] = live[i] && age[i]==0;
        assign expiring[i] = live[i] && age[i]==WAIT_ROWS;
    end
    for (genvar j=0; j<ID+2*C; j=j+1) begin : bit_j
        wire [N-1:0] slice;
        for (genvar i=0; i<N; i=i+1) assign slice[i]=info[i][j];
        assign chosen[j] = |(slice & read_slot);
    end
    assign {out_id,out_x,out_y} = chosen;
    assign rom_en = state==SCAN;
    if (FAN==1) assign rom_addr = out_id;
    else assign rom_addr = {out_id,index};

    // The last reply of one anchor can coincide with the first request
    // for the next. Retain the one-hot anchor alongside the ROM data.
    logic [N:0] requests [0:LATENCY-1];
    logic [$clog2(LATENCY+1)-1:0] drain_left;
    wire response;
    wire [N-1:0] anchor;
    assign {response,anchor}=requests[LATENCY-1];
    always_ff @(posedge clk) begin
        requests[0] <= {!rst && rom_en,focus};
        for (integer i=1;i<LATENCY;i=i+1)
            requests[i] <= rst ? 0 : requests[i-1];
    end
    wire [W-1:0] cost = rom_data[W-1:0];
    wire [K-1:0] key = rom_data[W+(DEG-1)*ID+:K];
    wire present = rom_data[W+(DEG-1)*ID+K];
    // The first absent reply overlaps LATENCY extra requests. Ignore
    // late padding for earlier anchors, even across a short page.
    wire page_done = TRIM && response && anchor==focus && index!=0 && !present;
    wire [N-1:0] matches_by_id [0:DEG-1];
    wire [DEG-1:0] found;
    wire [N-1:0] group_mask;
    assign matches_by_id[0] = anchor;
    assign found[0] = |anchor;
    for (genvar j=1; j<DEG; j=j+1) begin : cmp
        wire [ID-1:0] target = rom_data[W+(j-1)*ID+:ID];
        for (genvar i=0; i<N; i=i+1)
            assign matches_by_id[j][i] = live[i] && age[i]<=SPAN && ids[i]==target;
        assign found[j] = |matches_by_id[j];
    end
    for (genvar i=0; i<N; i=i+1) begin : covered
        wire [DEG-1:0] member;
        for (genvar j=0; j<DEG; j=j+1) assign member[j] = matches_by_id[j][i];
        assign group_mask[i] = |member;
    end
    wire propose = response && present && (&found);
    // Optional isolated-singleton policy. A second hit within two comparisons and
    // two lab bins on each axis defers a singleton to the box engine.
    // Mark BOTH on insertion. Older slots may retire before the newer
    // one is decided, so the mark survives reuse of a neighbor's slot.
    wire [N-1:0] defer_single;
    if (ISOLATE) begin : isolation
        wire [N-1:0] neighbor;
        logic [N-1:0] marked;
        for (genvar i=0;i<N;i=i+1) begin : around
            wire [C-1:0] dx=in_x>=xs[i] ? in_x-xs[i] : xs[i]-in_x;
            wire [C-1:0] dy=in_y>=ys[i] ? in_y-ys[i] : ys[i]-in_y;
            assign neighbor[i]=live[i] && age[i]<=2 && dy<=2 && (dx<=2 || dx>=PERIOD-2);
        end
        always_ff @(posedge clk)
            if (rst) marked<=0;
            else if (state==LOAD && in_valid && !in_end && |vacant)
                marked<=(marked & ~vacant) | neighbor | ((|neighbor) ? vacant : 0);
        assign defer_single=marked;
    end else assign defer_single=0;
    // All copies compete, but only the anchor's bank pays the label.
    walk_stream_priority_owned #(.N(N),.W(W),.K(K)) choose(
        .defer_single(defer_single),
        .claim(|(anchor & home)),
        .clk(clk),.rst(rst),.ce(1'b1),.valid(propose),.mask(group_mask),
        .label(cost),.key(key),.retire(retire),.erase(erase),.delta(delta),
        .selected(selected),.win_keys(win_keys));

    // An anchor can be SPAN rows later than the earliest hit. A rival
    // can reach another SPAN rows beyond that. Flush exactly that many
    // padding rows after the final input. Keep invalid jobs draining.
    always_ff @(posedge clk) begin
        if (rst) begin
            state<=LOAD; now_cell<=0; live<=0; padding<=0;
            overflow<=0; tail<=0; send_mask<=0; anchors<=0; index<=0;
        end else case (state)
            LOAD: if (in_valid) begin
                if (in_end) begin
                    if (in_last) begin padding<=1; tail<=WAIT_ROWS; end
                    state<=PREP;
                end else if (|vacant) begin
                    live<=live | vacant;
                    for (integer i=0;i<N;i=i+1) if (vacant[i]) begin
                        ids[i]<=in_id; xs[i]<=in_x; ys[i]<=in_y; age[i]<=0;
                    end
                end else overflow<=1;
            end
            PREP: begin
                anchors<=recent;
                index<=0;
                state<= |recent ? SCAN : CLOSE;
            end
            SCAN: begin
                if (index==FAN-1 || page_done) begin
                    index<=0;
                    anchors<=anchors & ~focus;
                    if (anchors==focus) begin state<=DRAIN; drain_left<=LATENCY; end
                end else index<=index+1'b1;
            end
            DRAIN: begin
                drain_left<=drain_left-1'b1;
                if (drain_left==1) state<=CLOSE;
            end
            CLOSE: begin
                live<=live & ~(retire | erase);
                send_mask<=retire & ~erase & home;
                state<=commit ? SEND : NEXT;
            end
            SEND: if (out_ready) begin
                send_mask<=send_mask & ~sending;
                if (out_end) state<=NEXT;
            end
            NEXT: begin
                for (integer i=0;i<N;i=i+1) if (live[i]) age[i]<=age[i]+1'b1;
                now_cell<=now_cell+1'b1;
                if (padding) begin
                    if (tail!=0) begin tail<=tail-1'b1; state<=PREP; end
                    else state<=DONE;
                end else state<=LOAD;
            end
            default: state<=DONE;
        endcase
    end
endmodule
