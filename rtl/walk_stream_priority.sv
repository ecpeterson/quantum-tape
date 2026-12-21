// Cardinality variant of walk_stream_arbiter. Rank all valid, nonempty
// masks by greater number of active slots, then lower unique key.
// A mask wins if it ranks first on every one of its slots. In particular,
// a losing mask continues competing at all slots where it ranks first.
//
// Present one proposal or one retirement per enabled edge. Retire only
// after every proposal on those slots and all its competitors have arrived.
// Sample erase, selected, win_keys and delta before the retirement edge.
// Free retire | erase, and forward retire & ~erase to the next scale.
module walk_stream_priority #(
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
    walk_stream_priority_owned #(.N(N),.W(W),.K(K)) engine(.claim(1'b1),.defer_single({N{1'b0}}),.*);
endmodule

// A ghost copy participates in exactly the same arbitration, including
// erasure and later conflicts. Only the claiming bank pays the packet
// and reports the selected key.
module walk_stream_priority_owned #(
    parameter integer N=16, W=14, K=24
) (
    input wire clk, rst, ce, valid, claim,
    input wire [N-1:0] defer_single,
    input wire [N-1:0] mask,
    input wire [W-1:0] label,
    input wire [K-1:0] key,
    input wire [N-1:0] retire,
    output wire [N-1:0] erase,
    output wire [W-1:0] delta,
    output wire [N-1:0] selected,
    output wire [N*K-1:0] win_keys
);
    localparam integer C=$clog2(N+1), P=1 << $clog2(N);
    wire [C-1:0] count [1:2*P-1];
    for (genvar i=0; i<P; i=i+1) begin : leaf
        if (i<N) assign count[P+i] = mask[i];
        else assign count[P+i] = 0;
    end
    for (genvar i=1; i<P; i=i+1)
        assign count[i] = count[2*i] + count[2*i+1];

    wire [N-1:0] better;
    wire accepted = !(|(mask & ~better));
    wire [N-1:0] freed = retire | erase;
    wire [W-1:0] paid [0:N-1];
    for (genvar i=0; i<N; i=i+1) begin : slot
        logic [C-1:0] size;
        logic [K-1:0] rank_key;
        logic won;
        logic [N-1:0] peers;
        logic [W-1:0] cost;
        logic owner;
        assign better[i] = count[1]>size || (count[1]==size && key<rank_key);

        // All members of a winner hold its same rank. Compare even
        // outside the new mask, so one overlapping hit defeats it in full.
        wire defeated = better[i] && |(peers & mask);
        localparam [N-1:0] LOWER = {N{1'b1}} >> (N-i);
        // Singletons rank below every other proposal. Vetoing one
        // at retirement leaves all larger winners unchanged.
        assign erase[i] = won && |(peers & retire) && !(defer_single[i] && size==1);
        assign selected[i] = erase[i] && owner && !(|(peers & LOWER));
        assign paid[i] = selected[i] ? cost : 0;
        assign win_keys[i*K+:K] = selected[i] ? rank_key : 0;

        always_ff @(posedge clk) begin
            if (rst || (ce && freed[i])) begin
                size <= 0;
                won <= 0;
            end else if (ce && valid) begin
                // The local rank persists even if its proposal loses
                // elsewhere or a peer retires and its slot is reused.
                if (mask[i] && better[i]) begin
                    size <= count[1];
                    rank_key <= key;
                end
                if (mask[i] && accepted) begin
                    owner <= claim;
                    peers <= mask;
                    cost <= label;
                    won <= 1;
                end else if (defeated) won <= 0;
            end
        end
    end

    for (genvar j=0; j<W; j=j+1) begin : packet
        wire [N-1:0] terms;
        for (genvar i=0; i<N; i=i+1) assign terms[i] = paid[i][j];
        assign delta[j] = ^terms;
    end
endmodule
