// Serial controller for a detector graph with XOR-labelled edges.
// Assert rst synchronously. On any idle edge with start high, sample the
// packed hit vector. Supply combinational ROM outputs at address vertex
// every busy cycle. done holds correction and reject until the next start.
//
// Vertex IDs are zero-based. B bits must fit V (the all-ones ID is padding).
// Slot i has ID neighbors[i*B+:B] and XOR labels[i*L+:L]. Lower slots win.
// Set boundary for a direct edge to the boundary, reachable for any known
// path. Unused labels are ignored. Missing endpoints set reject.
//
// GUARD=1 checks the original hit graph before any removal. Each hit must
// have a unique hit neighbor on a pair_safe slot, or a single_safe direct
// boundary with no other hit within distance two. Each endpoint of every
// pair is tested in its own row. Failure sets fallback until the next
// start. The four decoding passes still run and produce the same results.
//
// Each pass scans remaining hits by ascending vertex ID. Passes 1 and 2
// remove adjacent pairs and direct terminations. Pass 3 tries two-hop
// pairs in nested slot order, even through an inactive middle vertex.
// Pass 4 takes a precomputed path to the nearest boundary for each survivor.
// There is no run-time graph search beyond the two-hop neighborhood.
// The hit registers, first-set encoder and shared ROM port are global.
module walk_graph #(
    parameter integer V = 32,
    parameter integer B = $clog2(V+1),
    parameter integer L = 14,
    parameter integer K = 12,
    parameter integer GUARD = 0
) (
    input wire clk, rst, start,
    input wire [V-1:0] hits,
    output wire [B-1:0] vertex,
    input wire [K*B-1:0] neighbors,
    input wire [K*L-1:0] labels,
    input wire boundary,
    input wire [L-1:0] boundary_label,
    input wire reachable,
    input wire [L-1:0] path_label,
    output wire busy,
    output logic done, reject,
    output logic [L-1:0] correction,
    input wire [K-1:0] pair_safe,
    input wire single_safe,
    output logic fallback
);
    localparam [2:0] IDLE = 0, PAIR = 1, ENDPOINT = 2, HOP = 3, VIA = 4, PATH = 5;
    localparam [2:0] CHECK = 6, CHECK_VIA = 7;
    localparam integer I = K == 1 ? 1 : $clog2(K);

    logic [2:0] state;
    logic [V-1:0] live, todo;
    logic [K*B-1:0] first_ids;
    logic [K*L-1:0] first_labels;
    logic [K-1:0] untried;

    // Binary search on a zero-padded bit vector, preferring the low half.
    // Skip any number of empty vertices without scanning the ROM.
    wire [B-1:0] root;
    wire pending = |todo;
    for (genvar j=0; j<B; j=j+1) begin : priority_level
        localparam integer HALF = 1 << (B-1-j);
        wire [2*HALF-1:0] group_bits;
        if (j == 0)
            assign group_bits = todo;
        else
            assign group_bits = priority_level[j-1].remaining;
        wire take_high = ~|group_bits[HALF-1:0];
        wire [HALF-1:0] remaining = take_high ? group_bits[2*HALF-1:HALF] :
                                             group_bits[HALF-1:0];
        assign root[B-1-j] = take_high;
    end

    // One ROM lookup per cycle. During a two-hop scan the root remains
    // pending until all intermediaries fail or a live endpoint is found.
    logic [I-1:0] via_index;
    integer i;
    always @* begin
        via_index = 0;
        for (i=K-1; i>=0; i=i-1)
            if (untried[i]) via_index = i;
    end
    assign busy = state != IDLE;
    assign vertex = (state == VIA || state == CHECK_VIA) ? first_ids[via_index*B+:B] :
                    (pending ? root : {B{1'b0}});
    wire [L-1:0] first_label = first_labels[via_index*L+:L];
    wire last_via = (untried & (untried - 1'b1)) == 0;

    wire [K-1:0] connected, candidate;
    for (genvar k=0; k<K; k=k+1) begin : lookup
        wire [B-1:0] dest = neighbors[k*B+:B];
        assign connected[k] = dest < V;
        assign candidate[k] = connected[k] && dest != root && live[dest];
    end
    wire multiple_hits = |(live & (live - 1'b1));
    wire safe_pair = (|(candidate & pair_safe)) && !(|(candidate & (candidate - 1'b1)));
    wire safe_row = (|candidate) ? safe_pair : (boundary && single_safe);
    logic [B-1:0] mate;
    logic [L-1:0] edge_label;
    integer s;
    always @* begin
        mate = 0;
        edge_label = 0;
        for (s=K-1; s>=0; s=s-1) begin
            if (candidate[s]) begin
                mate = neighbors[s*B+:B];
                edge_label = labels[s*L+:L];
            end
        end
    end

    always_ff @(posedge clk) begin
        if (rst) begin
            state <= IDLE;
            live <= 0;
            todo <= 0;
            untried <= 0;
            first_ids <= 0;
            first_labels <= 0;
            correction <= 0;
            reject <= 0;
            fallback <= 0;
            done <= 0;
        end else if (!busy) begin
            if (start) begin
                state <= GUARD ? CHECK : PAIR;
                live <= hits;
                todo <= hits;
                correction <= 0;
                reject <= 0;
                fallback <= 0;
                done <= 0;
            end
        end else if (!pending) begin
            todo <= live;
            case (state)
                CHECK: state <= PAIR;
                PAIR: state <= ENDPOINT;
                ENDPOINT: state <= HOP;
                HOP: state <= PATH;
                default: begin
                    state <= IDLE;
                    done <= 1;
                end
            endcase
        end else begin
            case (state)
                CHECK, CHECK_VIA: begin
                    // Only todo changes during the prepass. live retains
                    // the original vector, including already checked hits.
                    if (state == CHECK ? !safe_row : |candidate) begin
                        fallback <= 1;
                        todo <= live;
                        state <= PAIR;
                    end else if (state == CHECK && !(|candidate) &&
                                 (|connected) && multiple_hits) begin
                        first_ids <= neighbors;
                        untried <= connected;
                        state <= CHECK_VIA;
                    end else if (state == CHECK_VIA && !last_via) begin
                        untried[via_index] <= 0;
                    end else begin
                        todo[root] <= 0;
                        state <= CHECK;
                    end
                end
                PAIR, VIA: begin
                    if (|candidate) begin
                        live[root] <= 0;
                        live[mate] <= 0;
                        todo[root] <= 0;
                        todo[mate] <= 0;
                        correction <= correction ^ edge_label ^
                                      (state == VIA ? first_label : {L{1'b0}});
                        if (state == VIA) state <= HOP;
                    end else if (state == VIA && !last_via) begin
                        untried[via_index] <= 0;
                    end else begin
                        todo[root] <= 0;
                        if (state == VIA) state <= HOP;
                    end
                end
                ENDPOINT: begin
                    todo[root] <= 0;
                    if (boundary) begin
                        live[root] <= 0;
                        correction <= correction ^ boundary_label;
                    end
                end
                HOP: begin
                    if ((|connected) && multiple_hits) begin
                        first_ids <= neighbors;
                        first_labels <= labels;
                        untried <= connected;
                        state <= VIA;
                    end else todo[root] <= 0;
                end
                PATH: begin
                    todo[root] <= 0;
                    live[root] <= 0;
                    if (reachable) correction <= correction ^ path_label;
                    else reject <= 1;
                end
                default: state <= IDLE;
            endcase
        end
    end
endmodule
