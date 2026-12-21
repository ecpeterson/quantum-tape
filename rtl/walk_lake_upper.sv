// One timed receiver layer, one CSS sector of slots A and B. Pulse start
// for the first of four clocks (clean/drift, ordinary, extra, extra).
// Inputs are sampled on start. Read results when done pulses after clock 4.
// Each site is {c,b,a,q}, four bytes encoding absent=0, age+1 otherwise.
// Site index is slot*N + (u-1)*H + v. Only A can have an open u=D seam.
// D is odd, 2 <= T <= 255. Bit 0..3 of lips is low A, high A, low B, high B.
module walk_lake_upper #(
    parameter integer D = 7, T = 12,
    localparam integer H = (D+1)/2, N = D*H, W = 2*N*32
) (
    input wire clk, start, drift, seam, link, block_a, block_b,
    input wire [W-1:0] state_in,
    input wire [2*N-1:0] arrivals,
    output reg done,
    output wire [W-1:0] state_out,
    output wire [2*N-1:0] promotions,
    output reg [3:0] lips
);
    // Run the same logic on all sites in parallel. Internally count down
    // from T to 1 so the youngest of two fields is simply their maximum.
    // The high bit of each lane stops carry/borrow at the site boundary.
    localparam integer A = $clog2(T+2)+1, L = 2*N*A, COL = H*A;
    localparam [A-1:0] UNIT = 1, LIMIT = T, BIAS = T+1;
    localparam [L-1:0] ONE = {2*N{UNIT}}, GUARD = ONE << (A-1), DATA = ~GUARD;
    localparam [L-1:0] ZERO = 0;

    // A set guard bit minus one in its lane gives a full payload mask.
    // Addition to DATA carries into that bit for nonzero fields, and a
    // subtraction from GUARD|x keeps the guard exactly when x >= y.
    function automatic [L-1:0] expand(input [L-1:0] flags);
        expand = flags - (flags >> (A-1));
    endfunction
    function automatic [L-1:0] occupied(input [L-1:0] x);
        occupied = expand((DATA + x) & GUARD);
    endfunction
    function automatic [L-1:0] ge(input [L-1:0] x, y);
        ge = expand(((GUARD | x) - y) & GUARD);
    endfunction
    function automatic [L-1:0] youngest(input [L-1:0] x, y);
        reg [L-1:0] pick_x;
        begin
            pick_x = ge(x,y);
            youngest = (x & pick_x) | (y & ~pick_x);
        end
    endfunction
    function automatic [L-1:0] reverse_age(input [L-1:0] x);
        reverse_age = ((GUARD | {2*N{BIAS}}) - x) & occupied(x);
    endfunction
    function automatic [L-1:0] advance(input [L-1:0] x);
        advance = x - (((DATA + x) >> (A-1)) & ONE);
    endfunction

    // The seam is contiguous in u. The two central columns copy their
    // messages while drifting. Up to three columns can hit the seam.
    localparam integer HALF = (H-1)*COL;
    localparam [L-1:0] LEFT = {2{{(HALF+COL){1'b0}}, {HALF{1'b1}}}};
    localparam [L-1:0] RIGHT = LEFT << HALF;
    localparam [L-1:0] SEAM = {{N*A{1'b0}}, {COL{1'b1}}, {2*HALF{1'b0}}};
    localparam [L-1:0] CENTER = {2{{HALF{1'b0}}, {2*COL{1'b1}}, {(HALF-COL){1'b0}}}};
    function automatic [L-1:0] shift_out(input [L-1:0] x, input charge);
        reg [L-1:0] low, high, stay;
        begin
            low = (x & LEFT) >> COL;
            high = (x & RIGHT) << COL;
            stay = x & (charge ? SEAM : (SEAM | CENTER));
            shift_out = youngest(stay, youngest(low,high));
            if (charge) shift_out = shift_out & (occupied(stay) ^ occupied(low) ^ occupied(high));
        end
    endfunction

    reg [1:0] phase = 0;
    reg linked;
    reg [L-1:0] active, incoming, q, a, b, c, up;
    wire [L-1:0] valid = (block_a ? ZERO : (LEFT | RIGHT) >> (N*A)) |
                         (block_b ? ZERO : (LEFT | RIGHT) << (N*A)) |
                         (seam ? SEAM : ZERO);
    function automatic [L-1:0] prepare(input [L-1:0] raw, input charge);
        reg [L-1:0] clean;
        begin
            clean = reverse_age(raw & valid);
            prepare = drift ? (shift_out(clean,charge) & valid) : clean;
        end
    endfunction

    // Transverse links wrap v from the last row of A to row zero of B.
    localparam [L-1:0] BOTTOM = {2*D{{(COL-A){1'b0}}, {A{1'b1}}}};
    localparam [L-1:0] TOP = BOTTOM << (COL-A);
    localparam integer WRAP = (N-H+1)*A;
    function automatic [L-1:0] south(input [L-1:0] x);
        south = ((x << A) & ~BOTTOM) | (linked ? ((x & TOP) << WRAP) : ZERO);
    endfunction
    function automatic [L-1:0] north(input [L-1:0] x);
        north = ((x >> A) & ~TOP) | (linked ? ((x & BOTTOM) >> WRAP) : ZERO);
    endfunction

    function automatic [L-1:0] message(
        input [L-1:0] here, x, y, protect_a, source, input ordinary
    );
        reg [L-1:0] keep, trail;
        begin
            // Even an expiring message gets to vote. It cannot persist.
            keep = here & (occupied(x | y) | protect_a);
            trail = ordinary ? advance(youngest(keep,youngest(x,y))) :
                               (keep & ge(keep, ONE << 1));
            message = active & youngest(source,trail);
        end
    endfunction
    function automatic [4*L-1:0] motion(input ordinary);
        reg [L-1:0] wa, wb, sa, sc, pull_x, pull_y, west, down;
        reg [L-1:0] mover, hold, east_q, north_q, fresh, odd, next_q, source, protect_a;
        begin
            wa = a << COL;
            wb = b << COL;
            sa = south(a);
            sc = south(c);
            pull_x = youngest(wa,wb);
            pull_y = youngest(sa,sc);
            // Shorter age wins, with ties going west. A timer expiring
            // during this ordinary pass promotes before any motion.
            west = ge(pull_x,pull_y) & occupied(pull_x);
            down = ~west & occupied(pull_y);
            mover = ordinary ? advance(q) : q;
            hold = mover & ~(west | down);
            east_q = (mover & west) >> COL;
            north_q = north(mover & down);
            fresh = ordinary ? incoming : ZERO;
            odd = occupied(hold) ^ occupied(east_q) ^ occupied(north_q) ^ occupied(fresh);
            next_q = odd & youngest(fresh,youngest(hold,youngest(east_q,north_q)));
            source = youngest(mover,next_q); // retain departures on all three passes
            protect_a = occupied(a) & occupied(wa | sa);
            motion = {message(c,c >> COL,sc,protect_a,source,ordinary),
                      message(b,wb,north(b),protect_a,source,ordinary),
                      message(a,wa,sa,ZERO,source,ordinary), next_q};
        end
    endfunction

    wire [L-1:0] in_q, in_a, in_b, in_c, arrivals_wide;
    wire [L-1:0] out_q = reverse_age(q), out_a = reverse_age(a);
    wire [L-1:0] out_b = reverse_age(b), out_c = reverse_age(c);
    wire [2*N-1:0] raw_charges;
    for (genvar i=0; i<2*N; i=i+1) begin : site
        assign in_q[i*A+:A] = state_in[i*32+:8];
        assign in_a[i*A+:A] = state_in[i*32+8+:8];
        assign in_b[i*A+:A] = state_in[i*32+16+:8];
        assign in_c[i*A+:A] = state_in[i*32+24+:8];
        assign raw_charges[i] = |state_in[i*32+:8];
        assign arrivals_wide[i*A+:A] = arrivals[i] ? LIMIT : 0;
        assign promotions[i] = up[i*A];
        assign state_out[i*32+:8] = out_q[i*A+:A];
        assign state_out[i*32+8+:8] = out_a[i*A+:A];
        assign state_out[i*32+16+:8] = out_b[i*A+:A];
        assign state_out[i*32+24+:8] = out_c[i*A+:A];
    end

    // Closed seams pay even without a drift. Temporal walls delete all
    // four fields and arrivals without paying a lip.
    wire low_a = drift && !block_a && ^raw_charges[0+:H];
    wire low_b = drift && !block_b && !seam && ^raw_charges[N+:H];
    wire high_a = !seam && (^(raw_charges[N-H+:H] ^ arrivals[N-H+:H]) ^
                            (drift && !block_a && ^raw_charges[N-2*H+:H]));
    wire high_b = ^(raw_charges[2*N-H+:H] ^ arrivals[2*N-H+:H]) ^
                  (drift && !block_b && ^raw_charges[2*N-2*H+:H]);

    always @(posedge clk) begin
        done <= !start && phase == 3;
        if (start) begin
            phase <= 1;
            linked <= link;
            active <= valid;
            incoming <= arrivals_wide & valid;
            lips <= {high_b, low_b, high_a, low_a};
            q <= prepare(in_q,1);
            a <= prepare(in_a,0);
            b <= prepare(in_b,0);
            c <= prepare(in_c,0);
        end else if (phase != 0) begin
            phase <= phase + 1'b1;
            if (phase == 1) up <= occupied(q) & ~ge(q,ONE << 1);
            {c,b,a,q} <= motion(phase == 1);
        end
    end
endmodule
