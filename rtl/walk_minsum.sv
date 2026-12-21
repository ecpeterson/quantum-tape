// One local, clocked min-sum decoder cell per detector. A lane is
// WIDTH bits of two's-complement fixed-point data, lane zero at the LSB.
//
// Wire incoming[i] directly to the adjacent cell's registered outgoing
// message on the reverse edge. At a boundary tie incoming[i] to weight[i].
// Valid weights are in [1, MAX], MAX = 2^(WIDTH-1)-1. Use identical
// weights and simultaneous clocks for the two ends of an internal edge.
// Padded lanes are ignored. Hold hit, valid and weight for the window.
//
// Initialize on one edge with init high. Each step performs one synchronous
// iteration. When paused, selected and residual describe the current state.
// An edge with zero belief is left out. Both ends agree by construction.
// DAMP=1 uses floor((old + clipped proposal)/2), including for negatives.
// A nonzero residual still needs repair before committing any answer.
module walk_minsum #(
    parameter integer DEG = 16,
    parameter integer WIDTH = 12,
    parameter integer DAMP = 0
) (
    input wire clk, init, step, hit,
    input wire [DEG-1:0] valid,
    input wire [DEG*WIDTH-1:0] weight, incoming,
    output logic [DEG*WIDTH-1:0] outgoing,
    output wire [DEG-1:0] selected,
    output wire residual
);
    localparam integer N = 1 << $clog2(DEG);
    localparam [WIDTH-2:0] MAX = {WIDTH-1{1'b1}};

    // A binary tree shares the minima excluding each lane. The upward
    // pass finds each subtree's minimum. The downward pass combines
    // everything outside the parent with the sibling's minimum.
    wire [WIDTH-2:0] below [1:2*N-1];
    wire [WIDTH-2:0] outside_min [1:2*N-1];
    assign outside_min[1] = MAX;
    for (genvar node = 1; node < N; node = node + 1) begin : tree
        wire [WIDTH-2:0] l = below[2*node];
        wire [WIDTH-2:0] r = below[2*node+1];
        wire [WIDTH-2:0] a = outside_min[node];
        assign below[node] = l < r ? l : r;
        assign outside_min[2*node] = a < r ? a : r;
        assign outside_min[2*node+1] = a < l ? a : l;
    end
    for (genvar i = DEG; i < N; i = i + 1) begin : pad
        assign below[N+i] = MAX;
    end

    wire [DEG-1:0] negative;
    wire parity = hit ^ (^negative);
    for (genvar i = 0; i < DEG; i = i + 1) begin : port
        wire signed [WIDTH-1:0] m = incoming[i*WIDTH+:WIDTH];
        wire signed [WIDTH-1:0] old = outgoing[i*WIDTH+:WIDTH];
        wire signed [WIDTH-1:0] w = weight[i*WIDTH+:WIDTH];
        assign negative[i] = valid[i] && m[WIDTH-1];
        assign below[N+i] = !valid[i] ? MAX : (m[WIDTH-1] ? -m : m);

        // The minimum of an empty set is MAX, giving the leaf rule.
        wire signed [WIDTH-1:0] mag = {1'b0,outside_min[N+i]};
        wire signed [WIDTH-1:0] h = parity ^ negative[i] ? -mag : mag;
        wire signed [WIDTH:0] proposal = h + w;
        // The lower endpoint cannot overflow because w is positive.
        wire signed [WIDTH-1:0] clipped =
            proposal > $signed({1'b0,MAX}) ? {1'b0,MAX} : proposal[WIDTH-1:0];
        wire signed [WIDTH:0] sum = old + clipped;
        wire signed [WIDTH-1:0] updated = DAMP ? sum[WIDTH:1] : clipped;
        always_ff @(posedge clk) begin
            if (init) outgoing[i*WIDTH+:WIDTH] <= valid[i] ? w : 0;
            else if (step) outgoing[i*WIDTH+:WIDTH] <= valid[i] ? updated : 0;
        end

        wire signed [WIDTH:0] total = m + old;
        assign selected[i] = valid[i] && total < w;
    end
    assign residual = hit ^ (^selected);
endmodule
