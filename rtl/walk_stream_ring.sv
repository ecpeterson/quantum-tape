// Horizontally distributed version of one streaming decoder stage.
// PERIOD is split into equal banks. A bank receives all its own hits
// plus HALO columns on either side. For a box, a proposal spanning four
// aligned cells extends by at most three cells beyond the owner's edge.
// Any direct competitor extends three cells farther. Six cells therefore
// suffice at aligned boundaries. Split cells need extra columns up to
// the far edge of the split cell. For physical proposals HALO must
// be at least twice the maximum cyclic X span of a mechanism.
// The input distributor and output barrier are shared by the banks.
// Each bank has independent slot state and one synchronous geometry port.
module walk_stream_ring #(
    parameter integer N=8, ID=20, W=42, BANKS=4, PERIOD=56, HALO=6,
    parameter integer PHYSICAL=0, B=1, GROUP=1, LATENCY=3, PREFER_COUNT=1,
    parameter integer FAN=48, SPAN=2, TRIM=1, DEG=4,
    parameter integer ISOLATE=0, C=6, T=12,
    localparam integer PHKEY=ID>20 ? ID+8 : 28,
    localparam integer LANE=PERIOD/BANKS,
    localparam integer R=PHYSICAL ? W+(DEG-1)*ID+PHKEY+1 : W+16,
    localparam integer A=ID+(PHYSICAL ? $clog2(FAN) : 6),
    localparam integer K=PHYSICAL ? PHKEY : T+2*C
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
    output wire [BANKS-1:0] rom_en,
    output wire [BANKS*A-1:0] rom_addr,
    input wire [BANKS*R-1:0] rom_data,
    output wire commit,
    output wire [T-1:0] commit_time,
    output wire [W-1:0] delta,
    output wire overflow
);
    wire [BANKS-1:0] map, ready, valid, finish, final_row, pop, failed;
    wire [BANKS*(ID+2*C)-1:0] tokens;
    wire [BANKS-1:0] bank_commit;
    wire [BANKS*T-1:0] bank_time;
    wire [BANKS*W-1:0] bank_delta;
    wire [BANKS*N-1:0] bank_selected, occupied;
    wire [BANKS*N*K-1:0] bank_keys;
    assign in_ready = &ready;
    for (genvar b=0;b<BANKS;b=b+1) begin : banks
        localparam integer LO=b*LANE, HI=LO+LANE;
        if (LANE+2*HALO>=PERIOD)
            assign map[b]=1;
        else if (LO<HALO)
            assign map[b]=in_x>=LO+PERIOD-HALO || in_x<HI+HALO;
        else if (HI+HALO>PERIOD)
            assign map[b]=in_x>=LO-HALO || in_x<HI+HALO-PERIOD;
        else
            assign map[b]=in_x>=LO-HALO && in_x<HI+HALO;

        // Every bank receives each interval marker, including empty ones.
        wire take=in_valid && in_ready && (in_end || map[b]);
        wire [ID-1:0] oid;
        wire [C-1:0] ox,oy;
        assign tokens[b*(ID+2*C)+:ID+2*C]={oid,ox,oy};
        if (PHYSICAL) begin : physical
            walk_stream_channels #(.N(N),.ID(ID),.W(W),.K(K),.FAN(FAN),
                .SPAN(SPAN),.DEG(DEG),.TRIM(TRIM),.LATENCY(LATENCY),
                .ISOLATE(ISOLATE),.PERIOD(PERIOD),
                .C(C),.T(T),.OWNER_LO(LO),.OWNER_HI(HI)) engine(
                .clk(clk),.rst(rst),.in_valid(take),.in_ready(ready[b]),
                .in_end(in_end),.in_last(in_last),.in_id(in_id),.in_x(in_x),.in_y(in_y),
                .out_valid(valid[b]),.out_ready(pop[b]),.out_id(oid),.out_x(ox),.out_y(oy),
                .out_end(finish[b]),.out_last(final_row[b]),
                .rom_en(rom_en[b]),.rom_addr(rom_addr[b*A+:A]),.rom_data(rom_data[b*R+:R]),
                .commit(bank_commit[b]),.commit_time(bank_time[b*T+:T]),
                .delta(bank_delta[b*W+:W]),.selected(bank_selected[b*N+:N]),
                .win_keys(bank_keys[b*N*K+:N*K]),.occupied(occupied[b*N+:N]),
                .overflow(failed[b]));
        end else begin : box
            walk_stream_stage #(.N(N),.ID(ID),.W(W),.B(B),.GROUP(GROUP),
                .PERIOD(PERIOD),.LATENCY(LATENCY),.PREFER_COUNT(PREFER_COUNT),
                .C(C),.T(T),.OWNER_LO(LO),.OWNER_HI(HI)) engine(
                .clk(clk),.rst(rst),.in_valid(take),.in_ready(ready[b]),
                .in_end(in_end),.in_last(in_last),.in_id(in_id),.in_x(in_x),.in_y(in_y),
                .out_valid(valid[b]),.out_ready(pop[b]),.out_id(oid),.out_x(ox),.out_y(oy),
                .out_end(finish[b]),.out_last(final_row[b]),
                .rom_en(rom_en[b]),.rom_addr(rom_addr[b*A+:A]),
                .rom_tag(rom_data[b*R+W+:16]),.rom_label(rom_data[b*R+:W]),
                .commit(bank_commit[b]),.commit_time(bank_time[b*T+:T]),
                .delta(bank_delta[b*W+:W]),.selected(bank_selected[b*N+:N]),
                .win_keys(bank_keys[b*N*K+:N*K]),.occupied(occupied[b*N+:N]),
                .overflow(failed[b]));
        end
    end

    // Stages enter SEND on the edge that commits a group. A faster
    // bank waits here, holding its token until every bank is ready.
    // Pop ordinary survivors serially, then every end marker together.
    // This barrier also aligns time groups while flushing the final tail.
    wire [BANKS-1:0] waiting=~finish;
    wire [BANKS-1:0] pick=waiting & -waiting;
    assign out_valid=&valid;
    assign out_end=&finish;
    assign out_last=out_end && (&final_row);
    assign pop=out_valid && out_ready ? (out_end ? {BANKS{1'b1}} : pick) : 0;
    walk_stream_pick #(.N(BANKS),.D(ID+2*C)) mux(pick,tokens,{out_id,out_x,out_y});

    // Combine exactly one delta per bank, including during sink stalls.
    // commit is a pulse in the first cycle that has all bank releases.
    logic [BANKS-1:0] arrived;
    logic [W-1:0] held [0:BANKS-1];
    logic [T-1:0] times [0:BANKS-1];
    wire [BANKS-1:0] skew;
    assign commit=&arrived;
    assign commit_time=times[0];
    for (genvar b=0;b<BANKS;b=b+1) begin : gather
        always_ff @(posedge clk) begin
            if (rst || commit) arrived[b]<=0;
            else if (bank_commit[b]) arrived[b]<=1;
            if (bank_commit[b]) begin
                held[b]<=bank_delta[b*W+:W];
                times[b]<=bank_time[b*T+:T];
            end
        end
        assign skew[b]=times[b]!=times[0];
    end
    for (genvar j=0;j<W;j=j+1) begin : packet
        wire [BANKS-1:0] terms;
        for (genvar b=0;b<BANKS;b=b+1) assign terms[b]=held[b][j];
        assign delta[j]=^terms;
    end
    logic bad;
    always_ff @(posedge clk) begin
        if (rst) bad<=0;
        else if ((commit && |skew) || (out_valid && out_end && (|final_row) && !out_last))
            bad<=1;
    end
    assign overflow=bad || |failed;
endmodule
