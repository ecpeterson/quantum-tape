"""Emit the two-tick walking filter as a fixed-cadence physical ring.

    python -m php.walk_hierarchy_front -d 9 > build/front9.sv

All displacement arguments are compile-time constants. The phase ROM
contains only masks selecting which local links are active at each step.
"""

import argparse
from collections import defaultdict

from .walk_hierarchy import levels, stencil


def cycles(d=9):
    """Clocks per comparison including acceptance, voting and retirement."""
    counts = [
        3 * len(one) + len(two) for _, one, two, _ in (stencil(d, "walk", p) for p in range(2))
    ]
    return 3 + max(counts)


def emit(d=9):
    sites = levels(d)[0].sites
    n, h, p = len(sites), (d + 1) // 2, 2 * d + 2
    size = h * p
    # For each bank and displacement, collect the origin bits enabling
    # this tap. Index by gait parity and, for cancellation, color number.
    degree, hints, colors = (defaultdict(lambda: defaultdict(int)) for _ in range(3))

    def add(table, i, j, phase, step=None):
        a, u = divmod(i, n)
        b, v = divmod(j, n)
        x, y = sites[u]
        xx, yy = sites[v]
        assert abs(xx - x) <= 2 and abs(yy - y) <= 2
        table[a, b, xx - x, yy - y][phase, step] |= 1 << u

    for phase in (0, 1):
        deg, one, two, rim = stencil(d, "walk", phase)
        for i, neighbors in enumerate(deg):
            for j in neighbors:
                add(degree, i, j, phase)
        for i, j in rim:
            add(hints, j, i, phase)
        for step, group in enumerate(one * 3 + two, 2):
            ends = {i for edge in group for i in edge}
            assert len(ends) == 2 * len(group)
            for i, j in group:
                add(colors, i, j, phase, step)

    num_one = {len(stencil(d, "walk", a)[1]) for a in (0, 1)}
    assert len(num_one) == 1
    votes = num_one.pop()
    masks = {}

    def mask(even, odd):
        key = even, odd
        if not any(key):
            return "'0"
        return f"masks[{masks.setdefault(key, len(masks))}*N+:N]"

    def select(test):
        bits = sum(1 << i for i, (x, _) in enumerate(sites) if test(x))
        return mask(bits, bits)

    live = select(lambda x: True)
    outside = select(lambda x: x == 1 or x == d - 1)
    right = select(lambda x: x == d - 1)
    right_hint = select(lambda x: x == d - 3)
    logic = []
    put = logic.append
    for bank in (0, 1):
        taps = []
        for (a, b, dx, dy), lookup in sorted(degree.items()):
            if a != bank:
                continue
            name = mask(lookup[0, None], lookup[1, None])
            taps.append(f"tap(q[{b}*N+:N],{dx},{dy}) & {name}")
        # A balanced tree of unary, saturated-at-three adders. Leaf taps
        # are individual occupancies. Its height depends on local degree.
        nodes = [f"{{{{2*N{{1'b0}}}}, {v}}}" for v in taps]
        serial = 0
        while len(nodes) > 1:
            merged = []
            for j in range(0, len(nodes) - 1, 2):
                name = f"sum_{bank}_{serial}"
                serial += 1
                put(f"    wire [3*N-1:0] {name} = tally({nodes[j]}, {nodes[j + 1]});")
                merged.append(name)
            nodes = merged + nodes[len(nodes) // 2 * 2 :]
        put(f"    wire [2*N-1:0] limits{bank} = ~{nodes[0]}[N+:2*N];")

    updates = [[] for _ in range(3)]
    for (a, b, dx, dy), lookup in sorted(hints.items()):
        name = mask(lookup[0, None], lookup[1, None])
        updates[a].append(f"(tap(q[{b}*N+:N],{dx},{dy}) & {name})")
    for bank, items in enumerate(updates):
        put(f"    wire [N-1:0] hints{bank} = {' | '.join(items)};")

    removed = [[] for _ in range(3)]
    for k, ((a, b, dx, dy), lookup) in enumerate(sorted(colors.items())):
        assert a == 0
        # One physical pair of endpoints can be visited by multiple colors.
        # Share the tap, selecting the subset enabled on the current clock.
        steps = sorted({s for _, s in lookup})
        controls = defaultdict(list)
        for step in steps:
            controls[mask(lookup[0, step], lookup[1, step])].append(step)
        enables = []
        for name, group in controls.items():
            cond = " || ".join(f"step=={s}" for s in group)
            enables.append(f"({cond} ? {name} : {{N{{1'b0}}}})")
        put(f"    wire [N-1:0] en{k} = {' | '.join(enables)};")
        pair = f"    wire [N-1:0] pair{k} = en{k} & q[0+:N] & tap(q[{b}*N+:N],{dx},{dy})"
        if b < 2:
            pair += f"\n            & (votes[0+:N] | tap(votes[{b}*N+:N],{dx},{dy}))"
        put(pair + ";")
        removed[a].append(f"pair{k}")
        removed[b].append(f"tap(pair{k},{-dx},{-dy})")
    for bank, items in enumerate(removed):
        put(f"    wire [N-1:0] kill{bank} = {' | '.join(items)};")

    rom = []
    for phase in range(p):
        word = 0
        for key, offset in masks.items():
            bits = key[phase % 2]
            for i, (x, y) in enumerate(sites):
                if bits >> i & 1:
                    word |= 1 << (offset * size + y * p + (2 * (d - x) + phase) % p)
        rom.append(f"            {phase}: masks = {size * len(masks)}'h{word:x};")
    return f"""// Generated by python -m php.walk_hierarchy_front -d {d}
// Accept hits at edge 0, valid after edge {cycles(d) - 1}. Only start when !busy.
// Ring address y*P + ((2*(d-x)+t) mod P). Exit width 1, gait walk.
module walk_hierarchy_front(
    input wire clk, rst, start,
    input wire [{size - 1}:0] hits,
    output reg [{size - 1}:0] promotions,
    output reg cut,
    output wire busy,
    output reg valid
);
    localparam integer N={size}, P={p}, H={h}, LAST={cycles(d) - 1};
    reg [$clog2(P)-1:0] phase;
    reg [$clog2(LAST+1)-1:0] step;
    assign busy = step != 0;
    reg [3*N-1:0] q, rim;
    reg [2*N-1:0] single, few;
    wire [2*N-1:0] votes = step<{2 + votes} ? single :
                            step<{2 + 2 * votes} ? few : {{2*N{{1'b1}}}};

    // Resolve the neighbor's fixed relative displacement on the ring.
    function automatic [N-1:0] tap(input [N-1:0] v, input integer dx, dy);
        integer y, s;
        reg [N-1:0] spun;
        begin
            s = (P+2*dx)%P;
            for (y=0; y<H; y=y+1)
                spun[y*P+:P] = (v[y*P+:P]<<s) | (v[y*P+:P]>>(P-s));
            tap = dy<0 ? (spun<<(-dy*P)) : (spun>>(dy*P));
        end
    endfunction
    function automatic [N-1:0] slide(input [N-1:0] v);
        integer y;
        begin
            for (y=0; y<H; y=y+1)
                slide[y*P+:P] = {{v[y*P+:P-1], v[y*P+P-1]}};
        end
    endfunction
    function automatic [3*N-1:0] tally(input [3*N-1:0] u,v);
        reg [N-1:0] a,b,c,i,j,k;
        begin
            {{c,b,a}}=u;
            {{k,j,i}}=v;
            tally={{c|k|(b&i)|(a&j), b|j|(a&i), a|i}};
        end
    endfunction

    reg [{len(masks)}*N-1:0] masks;
    always @* begin
        case (phase)
{chr(10).join(rom)}
            default: masks = 0;
        endcase
    end
{chr(10).join(logic)}
    wire [N-1:0] direct = q[0+:N] & ~rim[0+:N];
    wire [N-1:0] marked = q[0+:N] & rim[0+:N];
    always @(posedge clk) begin
        if (rst) begin
            step<=0; phase<=0; q<=0; rim<=0; single<=0; few<=0;
            promotions<=0; cut<=0; valid<=0;
        end else begin
            valid<=0;
            if (step==0) begin
                if (start) begin
                    q[2*N+:N]<=hits & {live};
                    step<=1;
                end
            end else if (step==1) begin
                single<={{limits1[0+:N],limits0[0+:N]}};
                few<={{limits1[N+:N],limits0[N+:N]}};
                rim<=rim|(q & {{hints2,hints1,hints0}});
                step<=step+1'b1;
            end else if (step==LAST) begin
                promotions<=direct & ~{outside};
                cut<=^( (direct & {right}) | (marked & {right_hint}) );
                q<={{{{N{{1'b0}}}},slide(q[2*N+:N]),slide(q[N+:N])}};
                rim<={{{{N{{1'b0}}}},slide(q[2*N+:N]&rim[2*N+:N]),slide(q[N+:N]&rim[N+:N])}};
                phase<=phase==P-1 ? 0 : phase+1'b1;
                step<=0; valid<=1;
            end else begin
                q<=q ^ {{kill2,kill1,kill0}};
                step<=step+1'b1;
            end
        end
    end
endmodule
"""


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-d", type=int, default=9)
    print(emit(parser.parse_args().d))
