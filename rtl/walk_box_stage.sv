// Each transfer is one complete detector window. Every stage advances
// together. A blocked output freezes the data, arbiter and token pipeline.
module walk_box_flow #(parameter integer LATENCY=5)(
    input wire clk, rst, in_valid, out_ready,
    output wire in_ready, out_valid, advance
);
    reg [LATENCY-1:0] tokens;
    assign out_valid = tokens[LATENCY-1];
    assign advance = !out_valid || out_ready;
    assign in_ready = advance && !rst;
    always @(posedge clk)
        if (rst) tokens <= 0;
        else if (advance) tokens <= {tokens[LATENCY-2:0], in_valid};
endmodule

// Five enabled edges per scale. Edge 1 forms the cell summaries in the
// generated wiring. Edges 2..4 arbitrate all proposals simultaneously.
// Edge 5 commits all winners and forwards only surviving summaries.
// par_bit belongs to the cell specified by OWNER[par_bit*CW+:CW].
// path_mask[k] is the XOR on paths from the tentative roots (excluding
// labels already accumulated within the cells) through proposal k.
module walk_box_stage #(
    parameter integer N=1, R=1, K=1, W=14,
    parameter integer CW=N>1 ? $clog2(N) : 1,
    parameter [N*K-1:0] COV=0,
    parameter [CW*R-1:0] OWNER=0
)(
    input wire clk, rst, ce,
    input wire [N-1:0] live,
    input wire [R-1:0] parity,
    input wire [N*W-1:0] labels,
    input wire [W-1:0] packet,
    // The only external logic between these ports is static wiring.
    output wire [R-1:0] test_parity, route_parity,
    input wire [K-1:0] feasible,
    input wire [W*K-1:0] path_mask,
    output reg [N-1:0] next_live,
    output reg [R-1:0] next_parity,
    output reg [N*W-1:0] next_labels,
    output reg [W-1:0] next_packet
);
    localparam integer B=N+R+N*W+W;
    reg [B-1:0] summary, d1, d2, d3;
    wire [N-1:0] test_live, delayed_live, erase;
    wire [N*W-1:0] delayed_labels;
    wire [W-1:0] delayed_packet;
    assign test_live = summary[N-1:0];
    assign test_parity = summary[N+:R];
    assign {delayed_packet,delayed_labels,route_parity,delayed_live} = d3;

    wire [K-1:0] win;
    walk_box_arbiter #(.N(N),.K(K),.COV(COV)) arbitrate (
        .clk(clk),.rst(rst),.ce(ce),.live(test_live),.feasible(feasible),
        .win(win),.erase(erase)
    );

    // Disjoint winners allow each erased cell's tentative label to be
    // charged exactly once, irrespective of its residual root parity.
    for (genvar j=0; j<W; j=j+1) begin : commit_bit
        wire [N-1:0] paid;
        wire [K-1:0] paths;
        for (genvar i=0; i<N; i=i+1)
            assign paid[i] = erase[i] & delayed_labels[i*W+j];
        for (genvar k=0; k<K; k=k+1)
            assign paths[k] = win[k] & path_mask[k*W+j];
        always @(posedge clk)
            if (ce) next_packet[j] <= delayed_packet[j] ^ ^paid ^ ^paths;
    end

    for (genvar r=0; r<R; r=r+1) begin : forward_root
        always @(posedge clk)
            if (ce) next_parity[r] <= route_parity[r] & ~erase[OWNER[r*CW+:CW]];
    end
    for (genvar i=0; i<N; i=i+1) begin : forward_label
        always @(posedge clk)
            if (ce) next_labels[i*W+:W] <= erase[i] ? 0 : delayed_labels[i*W+:W];
    end
    // Only the token pipeline needs flushing on reset.
    always @(posedge clk) if (ce) begin
        summary <= {packet,labels,parity,live};
        d1 <= summary;
        d2 <= d1;
        d3 <= d2;
        next_live <= delayed_live & ~erase;
    end
endmodule

