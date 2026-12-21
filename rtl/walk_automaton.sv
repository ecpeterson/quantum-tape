// Finite two-level decoder for one moving ZZ prefix. This implements the
// default SeamCA in php/walk_ca.py, including the two extra moves, priority
// for leftward motion, timers 2 and 4, and delayed closure at the seam.
// It consumes Z detector events AFTER the optional local filter.
//
// The bus represents a grid of independent inputs, one per co-moving cell.
// Bit (2D-1)*y + x-1 has 1 <= x < 2D and 0 <= y <= floor(D/2).
// The two lips are XORed into x=D upstream. Cell indices are relative to
// the walking patches. The event source must follow their SE/NE motion.
//
// Apply synchronous rst, then send BEFORE+12 valid slices. If the data
// stream ends earlier, send explicit zero slices to drain the hierarchy.
// A stall holds all fields, timers, drift and results. done latches until
// the next reset. XOR sign with the raw lip-gauge parity. If reject is
// set, a promoted defect escaped the modeled seam, so flag the result.
//
// Each accepted clock unrolls a drift, a movement/vote pass and two
// movement-only passes. Each pass uses nearest neighbors within a level
// and promotions at the same site. The clock, schedule and XOR/OR
// reductions are shared. This RTL models logic, not wire delays or the
// physical transport of registers across a chip.
module walk_automaton #(
    parameter integer D = 5,
    parameter integer BEFORE = 2*D+2
) (
    input  wire clk, rst, valid,
    input  wire [(2*D-1)*(D/2+1)-1:0] events,
    output logic sign, reject, done
);
    localparam integer W = 2*D-1;
    localparam integer N = W*(D/2+1);
    localparam integer STOP = BEFORE+12;
    localparam [W-1:0] MID = 1 << (D-1);
    localparam [N-1:0] SEAM = {(D/2+1){MID}};

    // Field order from the low end is charge, then channels 00, 01, 10.
    // Each field has one N-bit plane per age, youngest first.
    logic [8*N-1:0] low;
    logic [16*N-1:0] high;
    logic [$clog2(STOP)-1:0] t;
    logic [3:0] drift_phase;
    wire [8*N-1:0] lower [0:3];
    wire [16*N-1:0] upper [0:3];
    wire [2:0] flips, flags;
    assign lower[0] = low;
    assign upper[0] = high;

    for (genvar k=0; k<3; k=k+1) begin: pass
        wire drift = (k == 0) && (drift_phase == 0);
        wire [N-1:0] slice = k == 0 ? events : {N{1'b0}};
        wire [N-1:0] promote, escaped, bottom_sign, top_sign;
        walk_ca_step #(.D(D), .A(2), .EXTRA(k != 0)) bottom (
            .old(lower[k]), .arrivals(slice), .joined(t >= BEFORE),
            .timed(1'b1), .drift(drift),
            .updated(lower[k+1]), .promote(promote), .absorbed(bottom_sign)
        );
        walk_ca_step #(.D(D), .A(4), .EXTRA(k != 0)) top (
            .old(upper[k]), .arrivals(promote), .joined(t >= BEFORE+4),
            .timed(t >= BEFORE && t < BEFORE+11), .drift(drift),
            .updated(upper[k+1]), .promote(escaped), .absorbed(top_sign)
        );
        assign flips[k] = ^(bottom_sign ^ top_sign ^ (escaped & SEAM));
        assign flags[k] = |(escaped & ~SEAM);
    end

    always_ff @(posedge clk) begin
        if (rst) begin
            low <= 0;
            high <= 0;
            t <= 0;
            drift_phase <= 0;
            sign <= 0;
            reject <= 0;
            done <= 0;
        end else if (valid && !done) begin
            low <= lower[3];
            high <= upper[3];
            sign <= sign ^ (^flips);
            reject <= reject | (|flags);
            done <= t == STOP-1;
            t <= t + 1'b1;
            drift_phase <= drift_phase == 9 ? 0 : drift_phase + 1'b1;
        end
    end
endmodule

// A level has A age planes of N sites in each of four fields.
// Shifts operate on site coordinates and never wrap at row edges.
module walk_ca_step #(
    parameter integer D = 5,
    parameter integer A = 2,
    parameter integer EXTRA = 0,
    localparam integer W = 2*D-1,
    localparam integer H = D/2+1,
    localparam integer N = W*H,
    localparam integer F = N*A
) (
    input  wire [4*F-1:0] old,
    input  wire [N-1:0] arrivals,
    input  wire joined, timed, drift,
    output wire [4*F-1:0] updated,
    output wire [N-1:0] promote, absorbed
);
    function automatic [N-1:0] column(input integer x);
        reg [W-1:0] row;
        begin
            row = 1 << (x-1);
            column = {H{row}};
        end
    endfunction

    function automatic [N-1:0] drift_left();
        integer x;
        begin
            drift_left = 0;
            for (x=1; x<2*D; x=x+1)
                if (x <= D/2 || (x > D && x <= D+D/2))
                    drift_left = drift_left | column(x);
        end
    endfunction

    localparam [N-1:0] SEAM = column(D);
    localparam [N-1:0] WEST = drift_left();
    localparam [N-1:0] EAST = ~(WEST | SEAM);
    localparam [N-1:0] COPY = column(D/2) | column(D/2+1)
                                | column(D+D/2) | column(D+D/2+1);
    localparam [N-1:0] FIRST = column(1);
    localparam [N-1:0] LAST = column(W);
    localparam [N-1:0] ROW = {{(N-W){1'b0}}, {W{1'b1}}};
    wire [N-1:0] blocked = {N{!joined}} & SEAM;

    function automatic [N-1:0] occupied(input [F-1:0] field);
        integer a;
        begin
            occupied = 0;
            for (a=0; a<A; a=a+1)
                occupied = occupied | field[a*N+:N];
        end
    endfunction

    function automatic [F-1:0] youngest(input [F-1:0] field);
        integer a;
        reg [N-1:0] seen;
        begin
            seen = 0;
            for (a=0; a<A; a=a+1) begin
                youngest[a*N+:N] = field[a*N+:N] & ~seen;
                seen = seen | field[a*N+:N];
            end
        end
    endfunction

    function automatic [F-1:0] xplus(input [F-1:0] v);
        xplus = (v & ~{A{LAST}}) << 1;
    endfunction
    function automatic [F-1:0] xminus(input [F-1:0] v);
        xminus = (v & ~{A{FIRST}}) >> 1;
    endfunction
    function automatic [F-1:0] yplus(input [F-1:0] v);
        yplus = (v << W) & ~{A{ROW}};
    endfunction
    function automatic [F-1:0] yminus(input [F-1:0] v);
        yminus = (v & ~{A{ROW}}) >> W;
    endfunction

    // Drift pushes away from the two midpoints. At the seam three
    // charges can coincide. Compute parity before choosing the age.
    wire [N-1:0] charge = occupied(old[0+:F]);
    wire [N-1:0] drift_parity = ((charge & WEST & ~FIRST) >> 1)
                               ^ ((charge & EAST & ~LAST) << 1)
                               ^ (charge & SEAM);
    wire [F-1:0] prior [0:3];
    wire [F-1:0] aged [0:3];
    wire [N-1:0] present [0:3];
    for (genvar j=0; j<4; j=j+1) begin: fields
        wire [F-1:0] start = old[j*F+:F];
        wire [N-1:0] keep = j == 0 ? SEAM : SEAM | COPY;
        wire [F-1:0] moved = xminus(start & {A{WEST}})
                           | xplus(start & {A{EAST}}) | (start & {A{keep}});
        wire [N-1:0] allowed = j == 0 ? drift_parity & ~blocked : ~blocked;
        assign prior[j] = drift ? youngest(moved) & {A{allowed}} : start;
        assign present[j] = occupied(prior[j]);
        // In an extra move the oldest messages expire even though a
        // charge does not age. Untimed fields always restart at age 0.
        wire [F-1:0] extra_age = j == 0 ? prior[j] :
                                  {{N{1'b0}}, prior[j][0+:(F-N)]};
        assign aged[j] = !timed ? {{(F-N){1'b0}}, present[j]} :
                         EXTRA ? extra_age : prior[j] << N;
    end
    assign promote = (timed && !EXTRA) ? prior[0][F-N+:N] : {N{1'b0}};

    // Left has priority over decreasing y. A defect and up to three
    // moving contributions meet at a cell. Even parity annihilates.
    wire [N-1:0] left = ((present[1] | present[2]) << 1) & ~FIRST;
    wire [N-1:0] down = ((present[1] | present[3]) << W) & ~left;
    wire [F-1:0] from_right = xminus(aged[0] & {A{left}});
    wire [F-1:0] from_above = yminus(aged[0] & {A{down}});
    wire [F-1:0] staying = aged[0] & ~{A{left | down}};
    wire [F-1:0] possible = from_right | from_above | staying
                           | {{(F-N){1'b0}}, arrivals};
    // The contributions may have different ages. XOR their occupancies
    // so an equal-age pair cancels in the same way as a different-age pair.
    wire [N-1:0] parity = occupied(from_right) ^ occupied(from_above)
                          ^ occupied(staying) ^ arrivals;
    wire [F-1:0] survivors = youngest(possible) & {A{parity & ~blocked}};
    assign absorbed = blocked & (parity ^ (drift ? drift_parity : {N{1'b0}}));
    assign updated[0+:F] = survivors;

    // Channel 00 goes (+x,+y), 01 goes (+x,-y) and 10 goes (-x,+y).
    // A neighbor vote keeps a message alive. A retained 00 also votes
    // for the two coupled channels. New charges seed all three channels.
    wire [F-1:0] sources = EXTRA ? survivors : survivors | aged[0];
    wire [N-1:0] coupling;
    for (genvar j=1; j<4; j=j+1) begin: messages
        wire [N-1:0] horizontal = j == 3 ? (present[j] >> 1) & ~LAST
                                           : (present[j] << 1) & ~FIRST;
        wire [N-1:0] vertical = j == 2 ? present[j] >> W : present[j] << W;
        wire [N-1:0] votes = horizontal | vertical;
        if (j == 1) assign coupling = present[1] & votes;
        wire [F-1:0] forwards = (j == 3 ? xminus(aged[j]) : xplus(aged[j]))
                               | (j == 2 ? yminus(aged[j]) : yplus(aged[j]));
        wire [F-1:0] retain = aged[j] & {A{votes | coupling}};
        wire [F-1:0] choices = sources | retain | (EXTRA ? {F{1'b0}} : forwards);
        assign updated[j*F+:F] = youngest(choices) & ~{A{blocked}};
    end
endmodule
