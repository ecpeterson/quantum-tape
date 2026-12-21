// One stream of valid box proposals. A mask names occupied cell slots.
// Slot indices remain stable until the caller frees them. Each enabled
// edge presents either a valid nonempty proposal, a retirement, or a bubble.
// Lower key wins ties on equal masks, in any arrival order.
//
// Retire a cell only after every proposal touching that cell AND all
// competitors of those proposals have arrived. Sample results BEFORE the
// enabled retirement edge. Free retire | erase, forward retire & ~erase,
// and XOR delta into the packet. A younger slot won by a retiring peer is
// included in erase too. That slot's old cell can no longer receive proposals.
module walk_stream_arbiter #(
    parameter integer N=16, W=14, K=24
) (
    input wire clk, rst, ce, valid,
    input wire [N-1:0] mask,
    input wire [W-1:0] label,
    input wire [K-1:0] key,
    input wire [N-1:0] retire,
    output wire [N-1:0] erase,
    output wire [W-1:0] delta,
    output wire [N-1:0] selected,
    output wire [N*K-1:0] win_keys
);
    walk_stream_arbiter_owned #(.N(N),.W(W),.K(K)) engine(.claim(1'b1),.*);
endmodule

// A ghost copy participates in exactly the same arbitration, including
// erasure and later conflicts. Only the claiming bank pays the packet
// and reports the selected key.
module walk_stream_arbiter_owned #(
    parameter integer N=16, W=14, K=24
) (
    input wire clk, rst, ce, valid, claim,
    input wire [N-1:0] mask,
    input wire [W-1:0] label,
    input wire [K-1:0] key,
    input wire [N-1:0] retire,
    output wire [N-1:0] erase,
    output wire [W-1:0] delta,
    output wire [N-1:0] selected,
    output wire [N*K-1:0] win_keys
);
    // At a live slot i, peers holds the union of all valid masks touching
    // i, restricted to slots still in the buffer. escaped records a peer
    // that already retired. A future proposal cannot contain such a peer.
    logic [N-1:0] won, escaped;
    wire [N-1:0] rejects;
    wire accepted = !(|rejects);
    wire [N-1:0] freed = retire | erase;
    wire [W-1:0] paid [0:N-1];
    for (genvar i=0; i<N; i=i+1) begin : slot
        logic [N-1:0] peers;
        logic [W-1:0] cost;
        logic owner;
        logic [K-1:0] rank_key;

        // A new mask is a winner precisely when no earlier overlapping
        // proposal has a cell outside it. A current winner has peers equal
        // to its own mask. Any new overlap escaping that mask defeats it,
        // even on the slots outside the new proposal.
        assign rejects[i] = mask[i] && (escaped[i] || |(peers & ~mask));
        wire extra = |(mask & ~peers);
        wire defeated = |(peers & mask) && extra;

        // All cells of a winner agree on its peers. Pay only at its
        // least slot, even when that slot itself is younger than retire.
        localparam [N-1:0] LOWER = {N{1'b1}} >> (N-i);
        assign erase[i] = won[i] && |(peers & retire);
        assign selected[i] = erase[i] && owner && !(|(peers & LOWER));
        assign paid[i] = selected[i] ? cost : 0;
        assign win_keys[i*K+:K] = selected[i] ? rank_key : 0;

        always_ff @(posedge clk) begin
            if (rst || (ce && freed[i])) begin
                peers <= 0;
                escaped[i] <= 0;
                won[i] <= 0;
            end else if (ce && valid) begin
                if (mask[i]) peers <= peers | mask;
                if (mask[i] && accepted) begin
                    owner <= claim;
                    won[i] <= 1;
                    if (!won[i] || extra || key < rank_key) begin
                        rank_key <= key;
                        cost <= label;
                    end
                end else if (defeated) won[i] <= 0;
            end else if (ce && |retire) begin
                peers <= peers & ~freed;
                if (|(peers & freed)) escaped[i] <= 1;
            end
        end
    end

    for (genvar j=0; j<W; j=j+1) begin : packet
        wire [N-1:0] terms;
        for (genvar i=0; i<N; i=i+1) assign terms[i] = paid[i][j];
        assign delta[j] = ^terms;
    end
endmodule
