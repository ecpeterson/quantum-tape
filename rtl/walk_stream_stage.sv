// One rolling scale of the walking box decoder. A row is zero or more
// original detector tokens and one end token. GROUP child intervals form
// a time cell; B is the absolute cell width. Coordinates are lab bins.
// Every hit gets a slot, even if two hits occupy the same cell. They
// always travel together. The ROM folds all tentative paths into each
// original hit's linear contribution, including any eventual free exit.
//
// Geometry ROM reads have fixed LATENCY clocks. For the original
// detector u and a center offset from {-1,0,1,2}^3, return a closed
// component tag (zero for free) and the signed path contribution. The
// contents are independent of which other hits have arrived.
module walk_stream_stage #(
    parameter integer N=16, ID=16, W=14, TAG=16,
    parameter integer B=1, GROUP=1, PERIOD=56, T=12, LATENCY=1, PREFER_COUNT=0,
    parameter integer OWNER_LO=0, OWNER_HI=64, C=6,
    localparam integer K=T+2*C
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
    output wire [ID+5:0] rom_addr,
    input wire [TAG-1:0] rom_tag,
    input wire [W-1:0] rom_label,
    // Sample once, on the commit edge. Time is in this level's cells.
    output wire commit,
    output wire [T-1:0] commit_time,
    output wire [W-1:0] delta,
    output wire [N-1:0] selected,
    output wire [N*K-1:0] win_keys,
    output wire [N-1:0] occupied,
    output logic overflow
);
    localparam integer P=PERIOD/B;
    localparam integer CW=GROUP>1 ? $clog2(GROUP) : 1;
    localparam [2:0] LOAD=0, PREP=1, SCAN=2, DRAIN=3, CLOSE=4, SEND=5, NEXT=6, DONE=7;
    logic [2:0] state;
    logic [T-1:0] now_cell;
    logic [CW-1:0] subrow;
    logic padding;
    logic [2:0] tail;
    logic [N-1:0] live, anchors, rest, send_mask;
    logic [3:0] shift;
    logic [$clog2(LATENCY+1)-1:0] drain_left;
    logic [ID-1:0] ids [0:N-1];
    logic [C-1:0] xs [0:N-1], ys [0:N-1];
    logic [2:0] age [0:N-1];
    function automatic [N-1:0] first(input [N-1:0] a);
        first = a & -a;
    endfunction
    wire [N-1:0] vacant = first(~live);
    wire [N-1:0] focus = first(anchors);
    wire [N-1:0] sending = first(send_mask);
    wire [N-1:0] recent, expiring, cover_mask;
    wire [N-1:0] erase, home, lower_bank;
    assign occupied = live;
    assign in_ready = state==LOAD;
    assign out_valid = state==SEND;
    assign out_end = !(|send_mask);
    assign out_last = out_end && padding && tail==0;
    assign commit = state==CLOSE && now_cell>=6;
    assign commit_time = now_cell-6;
    wire [N-1:0] retire = commit ? expiring : {N{1'b0}};

    // One occurrence of every nonempty center. At cell n the newest
    // proposals have time center n-1. An anchor enumerates the 16 spatial
    // centers containing it. Skip the center if a lower slot also covers it.
    logic [C-1:0] fx, fy;
    wire [C-1:0] nx, ny, ox, oy;
    wire [ID-1:0] oid;
    wire [N-1:0] prefetch = first(state==PREP ? recent : anchors & ~focus);
    wire [N*2*C-1:0] positions;
    wire [N*ID-1:0] names;
    for (genvar i=0;i<N;i=i+1) begin : taps
        assign lower_bank[i]=xs[i]<OWNER_LO;
        assign home[i]=!lower_bank[i] && xs[i]<OWNER_HI;
        assign positions[2*C*i+:2*C]={xs[i],ys[i]};
        assign names[ID*i+:ID]=ids[i];
    end
    walk_stream_pick #(.N(N),.D(2*C)) pre(prefetch,positions,{nx,ny});
    walk_stream_pick #(.N(N),.D(2*C)) loc(sending,positions,{ox,oy});
    walk_stream_pick #(.N(N),.D(ID)) name_mux(sending,names,oid);
    assign out_id = oid;
    assign out_x = ox;
    assign out_y = oy;
    wire [C:0] plus = {1'b0,fx}+shift[3:2];
    wire [C-1:0] cx = plus==0 ? P-1 : plus>P ? plus-1-P : plus-1;
    wire [C-1:0] cy1 = fy+shift[1:0];
    wire [K-1:0] center_key = {now_cell,cx,cy1};
    wire [5:0] offsets [0:N-1];
    for (genvar i=0;i<N;i=i+1) begin : cells
        wire [C-1:0] x=xs[i]/B, y=ys[i]/B;
        wire [C:0] x1={1'b0,cx}+1'b1;
        wire [C:0] dx0=x1<x ? x1+P-x : x1-x;
        wire [C:0] dx=dx0==P ? 0 : dx0;
        wire [C-1:0] dy=cy1-y;
        assign recent[i]=live[i] && age[i]<=3;
        assign expiring[i]=live[i] && age[i]==6;
        assign cover_mask[i]=recent[i] && dx<4 && cy1>=y && dy<4;
        assign offsets[i]={age[i][1:0],dx[1:0],dy[1:0]};
    end
    wire duplicate = |(cover_mask & (focus-1'b1));
    wire [N-1:0] todo = |rest ? rest : cover_mask;
    // The first read of a unique center is necessarily its anchor.
    // Compute the memory address independently of the coverage test.
    wire [N-1:0] slot = |rest ? first(rest) : focus;
    wire [N-1:0] after_slot = todo & ~slot;
    assign rom_en = state==SCAN && !duplicate;
    wire [N*6-1:0] indices;
    for (genvar i=0;i<N;i=i+1)
        assign indices[i*6+:6]=offsets[i];
    walk_stream_pick #(.N(N),.D(ID)) pin_mux(slot,names,rom_addr[ID+5:6]);
    walk_stream_pick #(.N(N),.D(6)) offset_mux(slot,indices,rom_addr[5:0]);
    // Stage the one-hot reduction ahead of the spatial arithmetic.
    always_ff @(posedge clk)
        if (state==PREP || (state==SCAN && shift==15 && (duplicate || !(|after_slot)))) begin
            fx<=nx/B;
            fy<=ny/B;
        end

    // Pair equal closed component tags as the replies arrive. There is
    // at most one unmatched occurrence of a tag. Open paths only pay XOR.
    wire response, start_map, end_map;
    wire [N-1:0] reading, group_mask;
    logic [N-1:0] unmatched;
    wire [K-1:0] key;
    logic [2*N+K+2:0] requests [0:LATENCY-1];
    assign {response,start_map,end_map,reading,group_mask,key}=requests[LATENCY-1];
    logic [W-1:0] path;
    logic [TAG-1:0] tags [0:N-1];
    wire [N-1:0] equal_tag;
    for (genvar i=0;i<N;i=i+1)
        assign equal_tag[i]=tags[i]==rom_tag;
    wire [N-1:0] prior = start_map ? 0 : unmatched;
    wire [N-1:0] paired = prior & equal_tag;
    wire [N-1:0] left = rom_tag==0 ? prior : (|paired ? prior & ~paired : prior | reading);
    wire [W-1:0] cost = start_map ? rom_label : path ^ rom_label;
    wire propose = response && end_map && !(|left);
    always_ff @(posedge clk) begin
        if (rst) begin
            for (integer r=0;r<LATENCY;r=r+1) requests[r]<=0;
        end else begin
            requests[0]<={rom_en,!(|rest),!(|after_slot),slot,cover_mask,center_key};
            for (integer r=1;r<LATENCY;r=r+1) requests[r]<=requests[r-1];
        end
        if (response) begin
            path <= cost;
            unmatched <= left;
            for (integer i=0;i<N;i=i+1)
                if (reading[i]) tags[i] <= rom_tag;
        end
    end
    // The smallest absolute x of a member identifies one bank, even
    // for a winning proposal across the horizontal seam.
    wire claim = |(group_mask & home) && !(|(group_mask & lower_bank));
    if (PREFER_COUNT) begin : priority_rule
        walk_stream_priority_owned #(.N(N),.W(W),.K(K)) choose(
            .claim(claim),.defer_single({N{1'b0}}),
            .clk(clk),.rst(rst),.ce(1'b1),.valid(propose),.mask(group_mask),
            .label(cost),.key(key),.retire(retire),.erase(erase),.delta(delta),
            .selected(selected),.win_keys(win_keys));
    end else begin : containment_rule
        walk_stream_arbiter_owned #(.N(N),.W(W),.K(K)) choose(
            .claim(claim),
            .clk(clk),.rst(rst),.ce(1'b1),.valid(propose),.mask(group_mask),
            .label(cost),.key(key),.retire(retire),.erase(erase),.delta(delta),
            .selected(selected),.win_keys(win_keys));
    end

    // No proposal later than n can touch a cell at n-3. A competitor
    // can extend three cells further. Hence retirement at age six.
    // An exhausted table is a hard failure, never a reason to deadlock.
    always_ff @(posedge clk) begin
        if (rst) begin
            state<=LOAD; now_cell<=0; subrow<=0; live<=0; padding<=0;
            overflow<=0; tail<=0; send_mask<=0; anchors<=0; rest<=0; shift<=0;
        end else case (state)
            LOAD: if (in_valid) begin
                if (in_end) begin
                    if (in_last) begin padding<=1; tail<=6; end
                    if (in_last || subrow==GROUP-1) begin
                        subrow<=0;
                        state<=PREP;
                    end else subrow<=subrow+1'b1;
                end else if (|vacant) begin
                    live<=live | vacant;
                    for (integer i=0;i<N;i=i+1) if (vacant[i]) begin
                        ids[i]<=in_id; xs[i]<=in_x; ys[i]<=in_y; age[i]<=0;
                    end
                end else overflow<=1;
            end
            PREP: begin
                anchors<=recent;
                drain_left<=LATENCY;
                state<= |recent ? SCAN : CLOSE;
            end
            SCAN: begin
                rest<=duplicate ? 0 : after_slot;
                if (duplicate || !(|after_slot)) begin
                    shift<=shift+1'b1;
                    if (shift==15) begin
                        anchors<=anchors & ~focus;
                        if (anchors==focus) state<=DRAIN;
                    end
                end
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

// Explicit per-bit reductions avoid synthesizing N serial priority muxes.
module walk_stream_pick #(parameter integer N=16, D=12)(
    input wire [N-1:0] onehot,
    input wire [N*D-1:0] words,
    output wire [D-1:0] result
);
    for (genvar j=0;j<D;j=j+1) begin : bit_j
        wire [N-1:0] slice;
        for (genvar i=0;i<N;i=i+1) assign slice[i]=words[i*D+j];
        assign result[j]=|(slice & onehot);
    end
endmodule
