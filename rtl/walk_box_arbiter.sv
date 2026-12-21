// One box scale. Proposal i covers COV[i*N+:N], in increasing priority
// index (zero wins ties). Outputs appear on the third enabled edge,
// counting the edge that samples live and feasible as the first.
module walk_box_arbiter #(
    parameter integer N=4, K=5,
    parameter [N*K-1:0] COV=0
) (
    input wire clk, rst, ce,
    input wire [N-1:0] live,
    input wire [K-1:0] feasible,
    output wire [K-1:0] win,
    output wire [N-1:0] erase
);
    logic [N-1:0] live1, live2, erase3;
    logic [K-1:0] valid1, maximal2, win3;
    logic [N*N-1:0] pairs1;
    wire [N*N-1:0] pairs;
    wire [K-1:0] valid, maximal, selected;
    wire [N-1:0] removed;
    wire [K-1:0] coverers [0:N-1];
    wire [K-1:0] grant [0:N-1];

    // 1. Row c is the union of hits in feasible proposals hitting c,
    // omitting c itself. Each distinct pair needs only one OR reduction.
    for (genvar c=0; c<N; c=c+1) begin : row
        for (genvar i=0; i<K; i=i+1) begin : incidence
            assign coverers[c][i] = COV[i*N+c];
        end
        assign pairs[c*N+c] = 1'b0;
        for (genvar d=c+1; d<N; d=d+1) begin : pair
            wire both = live[c] && live[d] && |(feasible & coverers[c] & coverers[d]);
            assign pairs[c*N+d] = both;
            assign pairs[d*N+c] = both;
        end
    end

    // 2. An overlapping competitor escapes proposal i iff some pair
    // connects a cell inside its mask to a cell outside.
    for (genvar i=0; i<K; i=i+1) begin : proposal
        localparam [N-1:0] MASK = COV[i*N+:N];
        wire [N-1:0] escapes;
        assign valid[i] = feasible[i] && |(live & MASK);
        for (genvar c=0; c<N; c=c+1) begin : check
            assign escapes[c] = MASK[c] && |(pairs1[c*N+:N] & ~MASK);
        end
        assign maximal[i] = valid1[i] && !(|escapes);
    end

    // 3. Surviving proposals sharing a hit contain one another, so all
    // their live cells grant the same lowest-index proposal.
    for (genvar c=0; c<N; c=c+1) begin : priority_at
        wire [K-1:0] requests = maximal2 & coverers[c];
        assign grant[c] = {K{live2[c]}} & requests & -requests;
        assign removed[c] = live2[c] && |requests;
    end
    for (genvar i=0; i<K; i=i+1) begin : collect
        wire [N-1:0] grants;
        for (genvar c=0; c<N; c=c+1) begin : site
            assign grants[c] = grant[c][i];
        end
        assign selected[i] = |grants;
    end

    always_ff @(posedge clk) begin
        if (rst) begin
            live1 <= 0;
            valid1 <= 0;
            pairs1 <= 0;
            live2 <= 0;
            maximal2 <= 0;
            win3 <= 0;
            erase3 <= 0;
        end else if (ce) begin
            live1 <= live;
            valid1 <= valid;
            pairs1 <= pairs;
            live2 <= live1;
            maximal2 <= maximal;
            win3 <= selected;
            erase3 <= removed;
        end
    end
    assign win = win3;
    assign erase = erase3;
endmodule
