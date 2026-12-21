// Three-slice surgery cancellation front. A is oldest, B intermediate,
// C incoming. Site i occupies bit i in A, N+i in B and 2*N+i in C.
// All data routing uses constant geometric offsets. Per-round masks turn
// those links on or off, including at creation and retirement of the seam.
// Use php.walk_surgery_rtl.emit() to bind a schedule and instantiate this.
//
// Clock enable holds ALL state, including out_valid. Sample outputs on
// enabled cycles. Synchronous reset wins over clock enable. Handshake
// in_valid && in_ready accepts a new input slice. Supply NT slices and
// two drain slices. The latter are forced empty by the schedule.
// One output per input (including the first two warmup responses).
// At input t, gauge_delta reflects t, boundary_delta and promote reflect
// t-2. correction accumulates the XOR of both deltas over the run.
module walk_surgery_front #(
    parameter integer N=1,         // sites in one spatial plane
    parameter integer NT=1,        // physical slices
    parameter integer S=1,         // frame bits
    parameter integer H=1,         // distinct boundary labels, sorted
    parameter integer U=1, D=1,    // disjoint colors by path length
    // Color displacement is signed destination minus source in A/B/C.
    parameter [32*(U+D)-1:0] OFFSET=0,
    parameter [U+D-1:0] ACROSS=0,   // select dt>0 by color
    parameter [H*S-1:0] LABEL=0,
    localparam integer L=3*N, K=U+D
) (
    input wire clk, rst, en, in_valid,
    input wire [N-1:0] events,
    output wire in_ready,
    output reg [$clog2(NT+2)-1:0] tick,
    output reg out_valid, done,
    output reg [N-1:0] promote,
    output reg [S-1:0] gauge_delta, boundary_delta, correction,

    // Constant schedule ROM addressed by tick, supplied by the wrapper.
    input wire [N-1:0] present,
    input wire [N*S-1:0] gauge,
    input wire [N*U-1:0] unit_a, unit_b,
    input wire [N*D-1:0] double_a,
    input wire [2*N*H-1:0] boundary,
    input wire [N*H-1:0] paths_out
);
    localparam [2:0] LOAD=0, DEGREE=1, FIRST=2, SECOND=3,
                     LAST=4, DOUBLE=5, RESOLVE=6;
    reg [2:0] phase;
    reg [$clog2(K)-1:0] color;
    reg [L-1:0] q, two, three;
    reg [H*L-1:0] hints, relay;
    reg [S-1:0] input_delta;
    assign in_ready = en && !done && phase == LOAD;

    // Freeze the degree before selecting any unit pair. Each directed
    // orientation contributes at most one neighbor at a site. A B-site
    // may be both a destination from A and a source toward C.
    wire [L-1:0] src [0:U-1];
    wire [L-1:0] neighbor [0:2*U-1];
    wire [L-1:0] ge1 [0:2*U], ge2 [0:2*U], ge3 [0:2*U];
    assign ge1[0] = 0;
    assign ge2[0] = 0;
    assign ge3[0] = 0;
    for (genvar j=0; j<U; j=j+1) begin: units
        localparam integer DX = $signed(OFFSET[32*j+:32]);
        assign src[j] = {{N{1'b0}},unit_b[j*N+:N],unit_a[j*N+:N]};
        assign neighbor[2*j] = src[j] & (DX<0 ? q << -DX : q >> DX);
        assign neighbor[2*j+1] = DX<0 ? (src[j]&q) >> -DX : (src[j]&q) << DX;
    end
    for (genvar j=0; j<2*U; j=j+1) begin: count
        assign ge1[j+1] = ge1[j] | neighbor[j];
        assign ge2[j+1] = ge2[j] | (ge1[j] & neighbor[j]);
        assign ge3[j+1] = ge3[j] | (ge2[j] & neighbor[j]);
    end

    // A selected color is a matching. Simultaneously send occupancy,
    // frozen degree threshold and possible boundary labels both ways.
    // The three passes try min(degrees) <= 1, <= 2 and finally all.
    wire [L-1:0] threshold = phase==FIRST ? two : phase==SECOND ? three : 0;
    wire [(2+H)*L-1:0] local_data, peer;
    assign local_data[0+:L] = q;
    assign local_data[L+:L] = threshold;
    for (genvar h=0; h<H; h=h+1) begin: label_data
        assign local_data[(2+h)*L+:L] = {{N{1'b0}}, boundary[2*N*h+:2*N]};
    end
    wire [K*N-1:0] links = {double_a,unit_a};
    wire [(H+2)*L-1:0] routed [0:K-1];
    for (genvar j=0; j<K; j=j+1) begin: links_by_color
        localparam integer DX = $signed(OFFSET[32*j+:32]);
        wire [L-1:0] mask = {{2*N{1'b0}},links[j*N+:N]};
        for (genvar b=0; b<2+H; b=b+1) begin: planes
            wire [L-1:0] x = local_data[b*L+:L];
            wire [L-1:0] dest = DX<0 ? (x&mask) >> -DX : (x&mask) << DX;
            wire [L-1:0] rev = mask & (DX<0 ? x << -DX : x >> DX);
            assign routed[j][b*L+:L] = dest | rev;
        end
    end
    assign peer = routed[color];
    wire [L-1:0] take = q & peer[0+:L] & ~(threshold & peer[L+:L]);

    // At a two-step link, keep the pair available if its old endpoint
    // has a direct boundary and the partner is younger. Send a hint
    // to that partner. A simultaneous pair in A still cancels normally.
    // ACROSS is a bias-free property of the color, independent of hits.
    wire [L-1:0] keep [0:H];
    wire [H*L-1:0] pending_direct, pending_relay;
    assign keep[0]=0;
    for (genvar h=0; h<H; h=h+1) begin: collect
        wire [L-1:0] mark = take & peer[(2+h)*L+:L];
        wire [L-1:0] direct = {mark[L-1:N],{N{1'b0}}};
        // Determine the old endpoint of each deferred pair. For a
        // two-time color all partners are younger, or none are.
        wire [L-1:0] old = {{2*N{1'b0}},take[0+:N] & boundary[2*N*h+:N]};
        assign keep[h+1] = keep[h] | direct | (ACROSS[color] ? old : 0);
        assign pending_direct[h*L+:L] = direct;
        assign pending_relay[h*L+:L] = mark;
    end

    // A removed unit pair u-v passes u's label through v to every
    // surviving neighbor of v. Relay once at the end of the passes.
    // A hit cannot reappear during these passes, and the relay never
    // affects matching, so only final survivors need to see the hints.
    wire [H*L-1:0] retained;
    wire [N-1:0] hinted [0:H], chosen [0:H];
    wire [S-1:0] delta [0:H];
    wire [N-1:0] label_here [0:H-1];
    assign hinted[0]=0;
    assign chosen[0]=0;
    assign delta[0]=0;
    for (genvar h=0; h<H; h=h+1) begin: send
        wire [L-1:0] fan [0:U];
        wire [L-1:0] x = relay[h*L+:L];
        assign fan[0] = hints[h*L+:L];
        for (genvar j=0; j<U; j=j+1) begin: relay_to_neighbor
            localparam integer DX = $signed(OFFSET[32*j+:32]);
            wire [L-1:0] dest = DX<0 ? (x&src[j]) >> -DX : (x&src[j]) << DX;
            wire [L-1:0] rev = src[j] & (DX<0 ? x << -DX : x >> DX);
            assign fan[j+1] = fan[j] | dest | rev;
        end
        assign retained[h*L+:L] = q & fan[U];
        assign label_here[h] = retained[h*L+:N];
        assign hinted[h+1] = hinted[h] | label_here[h];
        // Select the numerically smallest hint. Where there is no
        // hint, use the precompiled one- or two-hop exit if it exists.
        wire [N-1:0] hit = (label_here[h] & ~hinted[h])
                          | (q[0+:N] & ~hinted[H] & paths_out[h*N+:N]);
        assign chosen[h+1] = chosen[h] | hit;
        assign delta[h+1] = delta[h] ^ ({S{^hit}} & LABEL[h*S+:S]);
    end
    wire [S-1:0] load_delta;
    for (genvar b=0; b<S; b=b+1) begin: sign_input
        assign load_delta[b] = ^(gauge[N*b+:N] & events & present);
    end

    always @(posedge clk) begin
        if (rst) begin
            tick <= 0;
            phase <= LOAD;
            color <= 0;
            out_valid <= 0;
            done <= 0;
            q <= 0;
            two <= 0;
            three <= 0;
            hints <= 0;
            relay <= 0;
            input_delta <= 0;
            correction <= 0;
            promote <= 0;
            boundary_delta <= 0;
            gauge_delta <= 0;
        end else if (en) begin
            out_valid <= 0;
            case (phase)
                LOAD: if (in_valid && !done) begin
                    q <= {events & present, q[L-1:N]};
                    for (integer h=0; h<H; h=h+1)
                        hints[h*L+:L] <= {{N{1'b0}},hints[h*L+N+:2*N]};
                    relay <= 0;
                    input_delta <= load_delta;
                    phase <= DEGREE;
                end
                DEGREE: begin
                    two <= ge2[2*U];
                    three <= ge3[2*U];
                    color <= 0;
                    phase <= FIRST;
                end
                FIRST, SECOND, LAST: begin
                    q <= q & ~take;
                    relay <= relay | pending_relay;
                    if (color == U-1) begin
                        color <= phase==LAST ? U : 0;
                        phase <= phase + 1'b1;
                    end else color <= color + 1'b1;
                end
                DOUBLE: begin
                    q <= q & (~take | keep[H]);
                    hints <= hints | pending_direct;
                    if (color == K-1) phase <= RESOLVE;
                    else color <= color + 1'b1;
                end
                RESOLVE: begin
                    hints <= retained;
                    promote <= q[0+:N] & ~chosen[H];
                    gauge_delta <= input_delta;
                    boundary_delta <= delta[H];
                    correction <= correction ^ input_delta ^ delta[H];
                    out_valid <= 1;
                    phase <= LOAD;
                    if (tick == NT+1) done <= 1;
                    else tick <= tick + 1'b1;
                end
            endcase
        end
    end
endmodule
