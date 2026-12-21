// One substep at one site of the full-resolution Lake stack.
// Neighbors and here have already undergone any scheduled outward drift.
// Each field is absent (0) or has age 1 through T. T=1 is the untimed wall.
// Connect from_east and from_north to the respective neighbors' send ports.
// The ports and promote depend only on the old fields and substep phase.
module walk_lake_cell #(
    parameter integer T = 4,
    localparam integer A = $clog2(T+1), B = 4*A
) (
    input wire [B-1:0] here, west, south, east, north,
    input wire ordinary, fresh, from_east, from_north,
    output wire send_west, send_south, promote,
    output wire [B-1:0] result
);
    localparam [A-1:0] EMPTY = 0, FIRST = 1, LAST = T;

    function automatic [A-1:0] younger(input [A-1:0] u, v);
        younger = (u == EMPTY || (v != EMPTY && v < u)) ? v : u;
    endfunction

    function automatic [A-1:0] advance(input [A-1:0] age, input step);
        if (T == 1 || !step || age == EMPTY) advance = age;
        else advance = age == LAST ? EMPTY : age + FIRST;
    endfunction

    wire [A-1:0] q, a, b, c;
    assign {c, b, a, q} = here;
    wire [A-1:0] wa = west[A+:A], wb = west[2*A+:A];
    wire [A-1:0] sa = south[A+:A], sc = south[3*A+:A];
    wire [A-1:0] nb = north[2*A+:A], ec = east[3*A+:A];
    wire [A-1:0] pull_x = younger(wa, wb);
    wire [A-1:0] pull_y = younger(sa, sc);
    assign promote = T > 1 && ordinary && q == LAST;
    wire mover = (q != EMPTY) && !promote;
    assign send_west = mover && (pull_x != EMPTY) && (pull_y == EMPTY || pull_x <= pull_y);
    assign send_south = mover && (pull_y != EMPTY) && !send_west;

    // Only an odd number of arrivals leaves a charge, of the youngest age.
    wire hold = mover && !send_west && !send_south;
    wire load = ordinary && fresh;
    wire odd = load ^ hold ^ from_east ^ from_north;
    wire [A-1:0] incoming = younger(from_east ? east[0+:A] : EMPTY,
                                  from_north ? north[0+:A] : EMPTY);
    wire [A-1:0] old_q = younger(hold ? q : EMPTY, incoming);
    wire [A-1:0] new_q = !odd ? EMPTY : (load ? FIRST : advance(old_q, ordinary));

    // Channel a backs both b and c in the erasure vote. Even on an extra
    // movement, a timed message at its last age cannot persist by this vote.
    wire pa = |a && (|wa || |sa);
    wire pb = |b && (|wb || |nb || pa);
    wire pc = |c && (|ec || |sc || pa);
    wire [A-1:0] keep_a = pa && (T == 1 || a != LAST) ? a : EMPTY;
    wire [A-1:0] keep_b = pb && (T == 1 || b != LAST) ? b : EMPTY;
    wire [A-1:0] keep_c = pc && (T == 1 || c != LAST) ? c : EMPTY;

    // The ordinary substep grows signals from the old charge and its
    // neighbors. Every substep also seeds signals from the surviving charge.
    wire [A-1:0] source = younger(new_q, ordinary ? advance(q, ordinary) : EMPTY);
    wire [A-1:0] old_a = younger(keep_a, ordinary ? younger(wa, sa) : EMPTY);
    wire [A-1:0] old_b = younger(keep_b, ordinary ? younger(wb, nb) : EMPTY);
    wire [A-1:0] old_c = younger(keep_c, ordinary ? younger(ec, sc) : EMPTY);
    assign result = {younger(source, advance(old_c, ordinary)),
                     younger(source, advance(old_b, ordinary)),
                     younger(source, advance(old_a, ordinary)), new_q};
endmodule
