"""Generate a streaming Z filter and walking automaton for a ZZ prefix.

    python -m php.walk_filter_rtl -d 5 --out build/walk_filter.sv
    iverilog -g2012 -s walk_filter -o build/filter build/walk_filter.sv rtl/walk_automaton.sv

The graph comes from the actual circuit's elementary fault signatures.
The compiler translates the radius-four Stream rule to parallel tests
on the induced graph of hit vertices. Each site reads from a constant
spacetime neighborhood. A degree and a few flags replace a search over
all connected groups. No actual syndrome enters code generation.

Each stage uses one round of lookahead and one register. After the first
eight clocks, one slice per clock enters the two-level automaton. For a
short merge the remaining automaton steps drain the frozen record with
zeros. This is a decoder for one incoming ZZ sign with Z inputs.
"""
import argparse
from collections import defaultdict
from pathlib import Path

from .walk_inline import Wiring
from .walk_ring import Ring


def _or(terms):
    terms = list(terms)
    if not terms:
        return "1'b0"
    return terms[0] if len(terms) == 1 else "(|{" + ",".join(terms) + "})"


def _xor(terms):
    terms = list(terms)
    return " ^ ".join(terms) if terms else "1'b0"


def _select(paths, default="1'b0"):
    # Different rounds commonly have the very same wiring. Emit once.
    phases = defaultdict(list)
    for t, expression in paths:
        if expression != default:
            phases[expression].append(t)
    return "".join(_or(f"phase[{t}]" for t in ts) + " ? (" + exp + ") :\n        "
                   for exp, ts in phases.items()) + default


class _Compiler:
    """Static stencil indexed by detector position in the moving patches."""

    # Stage outputs at clock t+latency for a detector born at t.
    delays = dict(hit=0, zero=2, one=2, two=2, three=2,
                  sole=4, endpair=4, solved=4, triple_flip=4, broadcast=6)

    def __init__(self, w):
        self.w = w
        self.d = d = w.ring.distance
        self.m = max(map(len, w.records))
        self.n = d*(d+1)
        self.rounds = len(w.records)
        self.total = w.ring.before+12+8
        if w.hold > 12:
            raise ValueError("automaton has only twelve merge steps")
        if max(map(len, w.neighbors.values())) > 15:
            raise ValueError("need more than four degree bits")
        self.idx = {}
        slots = set()
        for v, (x, y, t) in w.loc.items():
            # Keep both seam columns separate until after local filtering.
            i = self.idx[v] = 2*d*(y//2) + x-1
            if not 0 <= i < self.n or (t, i) in slots:
                raise ValueError("bad detector slot")
            slots.add((t, i))
        self.measurements = {m: (t, i) for t, ms in enumerate(w.records)
                             for i, m in enumerate(ms)}
        self.paths = defaultdict(list)
        self.history = defaultdict(int, hit=8, triple_flip=4)
        self.clock = 0

    def put(self, name, v, expr):
        self.paths[name, self.idx[v]].append((self.clock, expr))

    def at(self, field, v):
        lag = self.clock - self.w.loc[v][2] - self.delays[field]
        if lag < 1 or lag > 8:
            raise ValueError("stage needs future or stale data")
        self.history[field] = max(lag, self.history[field])
        return f"{field}_{lag}[{self.idx[v]}]"

    def any(self, field, group):
        return _or(self.at(field, v) for v in sorted(group))

    def meter(self, v):
        inputs = []
        for m in sorted(self.w.dec.checks[v]):
            t, i = self.measurements[m]
            if self.clock-t not in (0, 1):
                raise ValueError("check needs more than one old round")
            inputs.append(("prev" if t < self.clock else "bits") + f"[{i}]")
        self.put("hit", v, _xor(inputs))

    def degree(self, v):
        # Degree in the induced graph, counting only immediate hit neighbors.
        count = "4'd0" + "".join(" + " + self.at("hit", u)
                                for u in sorted(self.w.neighbors[v]))
        self.put("degree", v, count)

    def small(self, v):
        w = self.w
        adj = w.neighbors[v]
        # An isolated pair at distance two requires mutual uniqueness.
        near = [self.at("hit", u) for u in sorted(w.near[v])]
        packed = "{" + ",".join(near) + "}"
        self.put("sole", v, f"{self.at('zero', v)} & exactly_one({packed})")

        # N[v] is a complete hit component iff no active neighbor touches
        # another active site outside N[v]. Radius two suffices.
        exterior = []
        for u in sorted(adj):
            outside = w.neighbors[u] - adj - {v}
            if outside:
                exterior.append(f"({self.at('hit', u)} & {self.any('hit', outside)})")
        self.put("closed", v, "~" + _or(exterior))
        self.put("leaf", v, self.any("one", adj))
        self.put("joint", v, self.any("two", adj))
        self.put("other", v, self.any("three", adj))
        self.put("earlier", v, self.any("hit", (u for u in adj if u < v)))
        self.put("hub", v, self.at("two", v))
        self.put("star", v, self.at("three", v))

        # A three-hit path can end at either leaf. Every triangle vertex
        # is eligible. Stream._explain picks the lowest eligible detector
        # id. Only the smallest vertex of a triangle broadcasts its result.
        ends = sorted(adj & w.boundary.keys())
        self.put("possible", v, self.any("hit", ends))
        mark = "1'b0"
        for u in reversed(ends):
            mark = f"{self.at('hit', u)} ? 1'b{w.boundary[u]} : {mark}"
        self.put("mark", v, mark)
        self.put("terminal", v, f"1'b{int(v in w.boundary)}")
        self.put("marked", v, f"1'b{w.boundary.get(v, 0)}")

    def groups(self, v):
        w = self.w
        adj = w.neighbors[v]
        # Four-hit paths have two adjacent internal degree-two sites
        # touching one leaf each. A four-cycle has a non-neighbor with
        # exactly the same two degree-two hit neighbors.
        path = f"({self.at('endpair', v)} & {self.any('endpair', adj)})"
        opposite = []
        for z in sorted(w.near[v] - adj):
            if len(adj & w.neighbors[z]) >= 2:
                outside = self.any("hit", adj - w.neighbors[z])
                opposite.append(f"({self.at('two', z)} & ~{outside})")
        bad = _or(f"({self.at('hit', u)} & ~{self.at('two', u)})"
                  for u in sorted(adj))
        cycle = f"({self.at('two', v)} & ~{bad} & {_or(opposite)})"
        self.put("broadcast", v, f"{self.at('solved', v)} | {path} | {cycle}")

    def filter(self, v):
        w, adj = self.w, self.w.neighbors[v]
        paired = f"({self.at('one', v)} & {self.any('one', adj)})"
        loose = f"({self.at('sole', v)} & {self.any('sole', w.near[v] - adj)})"
        self.put("loose", v, loose)
        clear = self.any("broadcast", adj | {v}) + " | " + paired
        self.put("paired", v, clear)
        end = w.boundary.get(v, w.second.get(v))
        self.put("exit_here", v, self.at("zero", v) if end is not None else "1'b0")
        self.put("exit_marked", v, self.at("zero", v) if end else "1'b0")

    def compile(self):
        w = self.w
        for t, vs in enumerate(w.rounds):
            for v in vs:
                self.clock = t
                self.meter(v)
                self.clock += 2
                self.degree(v)
                self.clock += 2
                self.small(v)
                self.clock += 2
                self.groups(v)
                self.clock += 2
                self.filter(v)
        # Separate the raw incoming parity from the event correction.
        raw = _select((t, _xor(f"bits[{i}]" for i, m in enumerate(ms) if m in w.raw))
                      for t, ms in enumerate(w.records))
        signals, assigns, zeros, shifts = [], [], [], []
        for name in sorted({name for name, _ in self.paths} - {"degree"}):
            signals.append(f"    wire [N-1:0] {name};")
            for i in range(self.n):
                mux = _select(self.paths[name, i])
                assigns.append(f"    assign {name}[{i}] = {mux};")
        for i in range(self.n):
            count = _select(self.paths["degree", i], "4'd0")
            assigns.append(f"    wire [3:0] count_{i} = {count};")
            for k, name in enumerate(("zero", "one", "two", "three")):
                assigns.append(f"    assign {name}[{i}] = hit_2[{i}] & (count_{i} == 4'd{k});")
        for name, depth in sorted(self.history.items()):
            for i in range(1, depth+1):
                past = name if i == 1 else f"{name}_{i-1}"
                signals.append(f"    logic [N-1:0] {name}_{i};")
                zeros.append(f"            {name}_{i} <= 0;")
                shifts.append(f"            {name}_{i} <= {past};")
        # SeamCA compresses the two seam coordinates after filtering.
        d, rows = self.d, self.d//2+1
        for y in range(rows):
            for x in range(1, 2*d):
                us = (x, x+1) if x == d else (x + (x > d),)
                value = _xor(f"forwarded[{2*d*y+u-1}]" for u in us)
                assigns.append(f"    assign events[{(2*d-1)*y+x-1}] = {value};")
        def lines(items):
            return "\n".join(items)
        return f"""// Generated by python -m php.walk_filter_rtl -d {d} --hold {w.hold}
// Moving ZZ prefix, {w.ring.before} approach rounds and {w.hold} merged rounds.
// Reset before each shot. Hold bypass stable. While ready, present
// bits[i] = the i-th physical result in this round in circuit order,
// starting at 0. Unused upper bits are ignored. Stall by lowering valid.
// After the last physical report, clock until done. Sample result only
// when done and !reject. The incoming Pauli frame is assumed correct.
// Internal signal indices use the moving detector coordinates. Hardware
// transport of the rotating reference frame and wire timing are external.
module walk_filter (
    input wire clk, rst, valid, bypass,
    input wire [{self.m-1}:0] bits,
    output wire ready, done, result, reject
);
    localparam integer N = {self.n};
    localparam integer TOTAL = {self.total};
    logic [TOTAL-1:0] phase;
    logic [{self.m-1}:0] prev;
    logic raw, correction;
    wire [{(2*d-1)*rows-1}:0] events;
    wire [N-1:0] zero, one, two, three;
{lines(signals)}
    assign ready = |phase[{self.rounds-1}:0];
    wire advance = (|phase) & (~ready | valid);
    wire feed = advance & (|phase[TOTAL-1:8]);
    wire raw_input = {raw};

    function automatic exactly_one(input [{max(map(len, w.near.values()))-1}:0] a);
        exactly_one = (|a) & ~|(a & (a - 1'b1));
    endfunction

    // At distance two, a closed center of degree two is a path or
    // triangle. A degree-three closed center admits a perfect matching
    // precisely when at least two of its neighbors touch each other.
    wire [N-1:0] endpair = hub & leaf;
    wire [N-1:0] middle = closed & endpair;
    wire [N-1:0] triangle = closed & hub & ~leaf & ~earlier;
    wire [N-1:0] triple = (possible & (middle | triangle)) | (triangle & terminal);
    wire [N-1:0] triple_flip = (middle & mark) |
        (triangle & ((terminal & marked) | (~terminal & mark)));
    wire [N-1:0] solved = triple | (closed & star & (joint | other));

    // The stream spends two clocks per graph radius. One physical slice
    // is consumed every clock throughout. A bypass still uses the delays.
    wire [N-1:0] residue = hit_8 & ~(paired | loose | exit_here);
    wire [N-1:0] forwarded = bypass ? hit_8 : residue;
    wire flip = ^(triple_flip_4 ^ (exit_marked & ~loose));
    wire absorbed;
    walk_automaton #(.D({d}), .BEFORE({w.ring.before})) ca (
        .clk(clk), .rst(rst), .valid(feed), .events(events),
        .sign(absorbed), .reject(reject), .done(done)
    );
    assign result = raw ^ (bypass ? 1'b0 : correction) ^ absorbed;

    always_ff @(posedge clk) begin
        if (rst) begin
            phase <= 1;
            prev <= 0;
            raw <= 0;
            correction <= 0;
{lines(zeros)}
        end else if (advance) begin
            phase <= phase << 1;
            prev <= bits;
            raw <= raw ^ raw_input;
            correction <= correction ^ flip;
{lines(shifts)}
        end
    end
{lines(assigns)}
endmodule
"""


def emit(wiring):
    return _Compiler(wiring).compile()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('-d', '--distance', type=int, default=5)
    parser.add_argument('--hold', type=int, help="merged rounds, default d, at most 12")
    parser.add_argument('--out', type=Path, default=Path('build/walk_filter.sv'))
    args = parser.parse_args()
    w = Wiring(Ring(args.distance), args.hold)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(emit(w))
    print(args.out)


if __name__ == "__main__":
    main()
