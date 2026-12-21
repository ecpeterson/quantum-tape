// One bounded local two-pair exchange cell per hit. Hold the current
// mate relation fixed and symmetric during a sweep. NONE is a singleton.
//
//  1. clear for one clock.
//  2. scan the candidate lanes, one clock per lane. Use gain=0 for
//     an absent or non-reciprocal edge. If v and peer have mates p and q,
//     cross_gain is the p-q edge gain, or zero if absent. Supply the two
//     previous pair gains (ignored on singles). All gains are unsigned.
//  3. vote with the old mate's rank. Tie order is greatest improvement,
//     greatest new primary gain, smallest ordered primary endpoint IDs.
//  4. decide with the requested neighbor's request. Only mutual proposals
//     proceed. If committed, send replacement to the former mate.
//  5. Latch next_mate simultaneously on the whole graph, then repeat.
//
// No vertex storage, neighborhood lookup, routing or packet reduction in
// this cell. Caller must supply stable inputs at each phase. If routing
// needs extra time leave clear, scan, vote and decide all low.
module walk_exchange #(
    parameter integer WIDTH = 12,
    parameter integer ID = 16,
    localparam integer KEY = 2*WIDTH + 1 + 2*ID
) (
    input wire clk, clear, scan, vote, decide,
    input wire [ID-1:0] vertex, mate, peer, peer_mate,
    input wire [WIDTH-1:0] gain, old_gain, peer_old_gain, cross_gain,
    input wire [KEY-1:0] mate_rank,
    input wire [ID-1:0] peer_request, mate_replacement,
    input wire mate_commit,
    output logic [KEY-1:0] rank,
    output logic [ID-1:0] request, replacement,
    output logic commit,
    output wire [ID-1:0] next_mate
);
    localparam [ID-1:0] NONE = {ID{1'b1}};
    wire reconnect = mate != NONE && peer_mate != NONE && cross_gain != 0;
    wire [WIDTH:0] offered = gain + (reconnect ? cross_gain : {WIDTH{1'b0}});
    wire [WIDTH:0] previous = (mate == NONE ? {WIDTH{1'b0}} : old_gain)
                           + (peer_mate == NONE ? {WIDTH{1'b0}} : peer_old_gain);
    wire [WIDTH:0] delta = offered - previous;
    wire [ID-1:0] lo = vertex < peer ? vertex : peer;
    wire [ID-1:0] hi = vertex < peer ? peer : vertex;
    wire [KEY-1:0] key = {delta,gain,~lo,~hi};
    wire eligible = gain != 0 && peer != mate && offered > previous;
    logic [ID-1:0] best, other;
    always_ff @(posedge clk) begin
        if (clear) begin
            rank <= 0;
            best <= NONE;
            other <= NONE;
            request <= NONE;
            replacement <= NONE;
            commit <= 0;
        end else if (scan) begin
            if (eligible && key > rank) begin
                rank <= key;
                best <= peer;
                other <= reconnect ? peer_mate : NONE;
            end
        end else if (vote) begin
            if (rank != 0 && (mate == NONE || rank > mate_rank)) begin
                request <= best;
                replacement <= other;
            end
        end else if (decide) begin
            commit <= request != NONE && peer_request == vertex;
        end
    end
    assign next_mate = commit ? request :
                       (mate != NONE && mate_commit) ? mate_replacement : mate;
endmodule
