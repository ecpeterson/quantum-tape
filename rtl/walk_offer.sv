// Sparse decoder. Each active detector holds a stably ordered list of
// mutually wired candidate peers. Gain and messages are unsigned. Tie each
// incoming lane to the corresponding reverse outgoing lane, and remote_vote
// to the peer's vote on that reverse lane. Only outgoing is registered.
//
// init loads the gains, then step performs a synchronous max-sum update.
// DAMP=1 uses floor((old + proposal)/2). While init=step=0 outgoing holds,
// so the caller can commit selected pairs, mask all their incident ports
// at both ends, and vote again on the remaining graph. Commit each pair
// only once. Present valid=0 on all ports for a detector that is absent.
//
// vote is one-hot if any port is valid, including when the largest incoming
// offer is zero. A tie always picks the least significant valid lane.
// selected is one-hot only for a mutual choice.
module walk_offer #(
    parameter integer DEG = 8,
    parameter integer WIDTH = 12,
    parameter integer DAMP = 0
) (
    input wire clk, init, step,
    input wire [DEG-1:0] valid,
    input wire [DEG*WIDTH-1:0] gain, incoming,
    input wire [DEG-1:0] remote_vote,
    output logic [DEG*WIDTH-1:0] outgoing,
    output wire [DEG-1:0] vote, selected
);
    localparam integer N = 1 << $clog2(DEG);
    // MSB distinguishes valid zero from no candidate. The upward maximum
    // chooses a winner. The downward maximum excludes the current subtree.
    wire [WIDTH:0] below [1:2*N-1];
    wire [WIDTH-1:0] outside_max [1:2*N-1];
    wire winner [1:2*N-1];
    assign outside_max[1] = 0;
    assign winner[1] = below[1][WIDTH];
    for (genvar node = 1; node < N; node = node + 1) begin : tree
        wire [WIDTH:0] l = below[2*node];
        wire [WIDTH:0] r = below[2*node+1];
        wire [WIDTH-1:0] a = outside_max[node];
        wire left = l >= r;
        assign winner[2*node] = winner[node] && left;
        assign winner[2*node+1] = winner[node] && !left;
        assign below[node] = left ? l : r;
        assign outside_max[2*node] = a > r[WIDTH-1:0] ? a : r[WIDTH-1:0];
        assign outside_max[2*node+1] = a > l[WIDTH-1:0] ? a : l[WIDTH-1:0];
    end
    for (genvar i = DEG; i < N; i = i + 1) begin : pad
        assign below[N+i] = 0;
    end
    for (genvar i = 0; i < DEG; i = i + 1) begin : port
        assign below[N+i] = valid[i] ? {1'b1,incoming[i*WIDTH+:WIDTH]} : 0;
        assign vote[i] = winner[N+i];
        wire [WIDTH-1:0] w = gain[i*WIDTH+:WIDTH];
        wire [WIDTH-1:0] other = outside_max[N+i];
        wire [WIDTH-1:0] proposal = w > other ? w - other : 0;
        wire [WIDTH:0] sum = outgoing[i*WIDTH+:WIDTH] + proposal;
        wire [WIDTH-1:0] updated = DAMP ? sum[WIDTH:1] : proposal;
        always_ff @(posedge clk) begin
            if (init) outgoing[i*WIDTH+:WIDTH] <= valid[i] ? w : 0;
            else if (step) outgoing[i*WIDTH+:WIDTH] <= valid[i] ? updated : 0;
        end
    end
    assign selected = vote & remote_vote;
endmodule
