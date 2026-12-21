"""Generate and verify the local two-tick surgery front.

    python -m php.walk_surgery_rtl -d 5 --trial ZZ --out build/walk-rtl/zz5.sv
    python -m php.walk_surgery_rtl -d 5 --trial live --synth

emit(g) returns standalone synthesizable RTL for a fixed Geometry-like
object. verify(g, words, shots) checks each retirement against Front,
including unresolved hits and hints carried into the next round.
"""

import argparse
import json
import subprocess
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
from random import Random
from shutil import which
from tempfile import TemporaryDirectory

from .walk_automaton_synth import statistics
from .walk_inline import pack
from .walk_surgery import Front, Geometry, noisy

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "rtl/walk_surgery.sv"


def _planes(parts, width):
    result = 0
    for i, mask in enumerate(parts):
        if mask < 0 or mask.bit_length() > width:
            raise ValueError("plane overflow")
        result |= mask << (i * width)
    return result


def _literal(length, value):
    return f"{length}'h{value:x}"


class Layout:
    """Flatten the spatial bounding rectangle once, including absent sites."""

    def __init__(self, g):
        self.g = g
        self.labels = sorted(set(g.bound.values()) | set(g.exit.values()))
        self.h = len(self.labels)
        self.x0 = min(x for t, x, j in g.pos.values())
        self.j0 = min(j for t, x, j in g.pos.values())
        self.w = 1 + max(x for t, x, j in g.pos.values()) - self.x0
        self.height = 1 + max(j for t, x, j in g.pos.values()) - self.j0
        self.n = self.w * self.height
        self.site = {v: (x - self.x0) + self.w * (j - self.j0) for v, (t, x, j) in g.pos.items()}
        unit = sorted({c for row in g.slices for c, a, b in row.unit})
        double = sorted({c for row in g.slices for c, a, b in row.double})
        self.u, self.d = len(unit), len(double)
        self.colors = unit + double
        if min(self.u, self.d, self.h, g.n) < 1:
            raise ValueError("need unit and two-hop links and a signed boundary")
        self.cycles = 3 + 3 * self.u + self.d
        self.wires = []
        actual = set()
        for t, row in enumerate(g.slices):
            bits = {v: 1 << self.site[v] for v in row.sites}
            present = sum(bits.values())
            if len(set(bits.values())) != len(row.sites) or any(g.pos[v][0] != t for v in bits):
                raise ValueError("duplicated site or wrong slice")
            gauge = [sum(bits[v] for v in bits if g.gauge[v] >> s & 1) for s in range(g.n)]
            bound = [sum(bits[v] for v in bits if g.bound.get(v) == m) for m in self.labels]
            exits = [sum(bits[v] for v in bits if g.exit.get(v) == m) for m in self.labels]
            masks = []
            for kind, colors, links in ((1, unit, row.unit), (2, double, row.double)):
                occupied = defaultdict(set)
                start = defaultdict(int)
                if links != sorted(links):
                    raise ValueError("unsorted color schedule")
                for c, a, b in links:
                    dt, dx, dy, _ = c
                    if (dt, dx, dy) != tuple(v - u for u, v in zip(g.pos[a], g.pos[b])):
                        raise ValueError("nonuniform color")
                    if not (0 <= dt <= kind and abs(dx) + abs(dy) <= 2 * kind):
                        raise ValueError("nonlocal link")
                    if a in occupied[c] or b in occupied[c]:
                        raise ValueError("color is not a matching")
                    occupied[c].update([a, b])
                    start[c] |= bits[a]
                    if kind == 1:
                        actual.add(frozenset((a, b)))
                masks.append([start[c] for c in colors])
            self.wires.append((present, gauge, *masks, bound, exits))
        if actual != {frozenset((u, v)) for u in g.adj for v in g.adj[u]}:
            raise ValueError("unit links do not realize detector adjacency")
        self.rom = self._compile()

    def _compile(self):
        blank = (0, [0] * self.g.n, [0] * self.u, [0] * self.d, [0] * self.h, [0] * self.h)
        stream = [blank, blank, *self.wires, blank, blank]
        rom = []
        for t in range(self.g.nt + 2):
            a, b, c = stream[t : t + 3]
            boundary = [v for pair in zip(a[4], b[4]) for v in pair]
            rom.append(_planes([c[0], *c[1], *a[2], *b[2], *a[3], *boundary, *a[5]], self.n))
        return rom

    def parameters(self):
        return {
            "sites": self.n,
            "origin": [self.x0, self.j0],
            "width": self.w,
            "height": self.height,
            "unit_colors": self.u,
            "double_colors": self.d,
            "boundary_labels": self.labels,
            "signs": self.g.n,
            "physical_slices": self.g.nt,
            "distinct_rom_rows": len(set(self.rom)),
            "clocks_per_slice": self.cycles,
            "clocks_with_drain": (self.g.nt + 2) * self.cycles,
        }

    def emit(self):
        offsets = [dt * self.n + dx + dy * self.w for dt, dx, dy, _ in self.colors]
        k = len(self.colors)
        offset = _literal(k * 32, _planes([v & 0xFFFFFFFF for v in offsets], 32))
        across = _literal(k, _planes([int(c[0] > 0) for c in self.colors], 1))
        label = _literal(self.h * self.g.n, _planes(self.labels, self.g.n))
        rows = defaultdict(list)
        for t, bits in enumerate(self.rom):
            rows[bits].append(str(t))
        width = self.n * (1 + self.g.n + 2 * self.u + self.d + 3 * self.h)
        cases = "\n".join(
            f"            {', '.join(ts)}: config_word = {_literal(width, bits)};"
            for bits, ts in rows.items()
        )
        return (
            SOURCE.read_text()
            + f"""
// Generated by python -m php.walk_surgery_rtl. One spatial bit per
// site, including holes. Site (x,j) maps to (j-{self.j0})*{self.w} + x-{self.x0}.
// Accept {self.g.nt} detector slices plus two drain slices. An enabled
// transaction takes {self.cycles} clocks, including its acceptance.
module walk_surgery (
    input wire clk, rst, en, in_valid,
    input wire [{self.n - 1}:0] events,
    output wire in_ready, out_valid, done,
    output wire [{self.n - 1}:0] promote,
    output wire [{self.g.n - 1}:0] gauge_delta, boundary_delta, correction
);
    localparam integer N={self.n}, NT={self.g.nt}, S={self.g.n}, H={self.h}, U={self.u}, D={self.d};
    wire [$clog2(NT+2)-1:0] tick;
    wire [N-1:0] present;
    wire [S*N-1:0] gauge;
    wire [N*U-1:0] unit_a, unit_b;
    wire [N*D-1:0] double_a;
    wire [2*N*H-1:0] boundary;
    wire [N*H-1:0] paths_out;
    reg [{width - 1}:0] config_word;
    always @* begin
        case (tick)
{cases}
            default: config_word = 0;
        endcase
    end
    assign {{paths_out,boundary,double_a,unit_b,unit_a,gauge,present}} = config_word;
    walk_surgery_front #(
        .N(N),.NT(NT),.S(S),.H(H),.U(U),.D(D),
        .OFFSET({offset}),
        .ACROSS({across}),.LABEL({label})
    ) core (
        .clk(clk),.rst(rst),.en(en),.in_valid(in_valid),.events(events),
        .in_ready(in_ready),.tick(tick),.out_valid(out_valid),.done(done),
        .promote(promote),.gauge_delta(gauge_delta),.boundary_delta(boundary_delta),
        .correction(correction),.present(present),.gauge(gauge),.unit_a(unit_a),
        .unit_b(unit_b),.double_a(double_a),.boundary(boundary),.paths_out(paths_out)
    );
endmodule
"""
        )


def emit(g):
    return Layout(g).emit()


def _bench(hw, shots, mapped=False):
    internals = "0,0" if mapped else "dut.core.q[3*N-1:N],dut.core.hints"
    return f"""
module tb;
    localparam integer N={hw.n}, NT={hw.g.nt}, S={hw.g.n}, H={hw.h}, SHOTS={shots};
    localparam integer CYCLES={hw.cycles};
    reg clk=0, rst=0, en=1, in_valid=0;
    reg [N-1:0] events;
    wire in_ready, out_valid, done;
    wire [N-1:0] promote;
    wire [S-1:0] gauge_delta, boundary_delta, correction;
    walk_surgery dut(.*);
    integer s,t,j;
    reg [N-1:0] stimulus[0:SHOTS*(NT+2)-1];
    task step;
        begin
            #1; clk=1; #1; clk=0; #1;
        end
    endtask
    initial begin
        $readmemh("events.hex",stimulus);
        for (s=0;s<SHOTS;s=s+1) begin
            rst=1; step(); rst=0;
            for (t=0;t<NT+2;t=t+1) begin
                if (in_ready!==1 || done!==0) $fatal(1,"input refused");
                if ((s+t)%7==2) begin
                    in_valid=0; events='1; step();
                    if (in_ready!==1 || out_valid!==0) $fatal(1,"accepted invalid");
                end
                events=stimulus[s*(NT+2)+t]; in_valid=1; step();
                // Keep driving garbage during busy cycles to catch re-sampling.
                events='1;
                for (j=1;j<CYCLES;j=j+1) begin
                    if (in_ready!==0 || out_valid!==0 || done!==0) $fatal(1,"early output");
                    if ((j+t)%19==0) begin en=0; step(); en=1; end
                    step();
                end
                if (out_valid!==1 || done!==(t==NT+1)) $fatal(1,"late output");
                if ((^{{gauge_delta,boundary_delta,correction,promote}})===1'bx)
                    $fatal(1,"unknown output at shot %d, slice %d",s,t);
                $display("%h %h %h %h %h %h",gauge_delta,boundary_delta,correction,
                         promote,{internals});
            end
            step();
            if (done!==1 || out_valid!==0 || in_ready!==0) $fatal(1,"accepted past end");
        end
        $finish;
    end
endmodule
"""


def _simulate(hw, stimulus, shots, mapped=None):
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "front.sv").write_text(hw.emit() if mapped is None else mapped)
        (root / "tb.sv").write_text(_bench(hw, shots, mapped is not None))
        (root / "events.hex").write_text("".join(f"{w:x}\n" for w in stimulus))
        subprocess.run(
            ["iverilog", "-g2012", "-s", "tb", "-o", "sim", "front.sv", "tb.sv"],
            cwd=root,
            check=True,
        )
        trace = subprocess.run(
            ["vvp", "sim"], cwd=root, text=True, capture_output=True, check=False
        )
        if trace.returncode:
            raise RuntimeError(trace.stdout[-1000:] + trace.stderr[-1000:])
    rows = [
        tuple(int(x, 16) for x in row.split())
        for row in trace.stdout.splitlines()
        if "$finish" not in row
    ]
    if len(rows) != len(stimulus):
        raise ValueError("truncated simulation")
    return rows


def _prediction(hw, words, lane):
    # Independently emulate each shot, using detector IDs and Python sets
    # rather than packed hardware coordinates or the generated schedule.
    g, n = hw.g, hw.n
    front = Front(g)
    pred = 0
    for t in range(g.nt + 2):
        if t < g.nt:
            hits = {v: 1 for v in g.slices[t].sites if words[v] >> lane & 1}
            events = sum(1 << hw.site[v] for v in hits)
        else:
            hits = {}
            events = (1 << n) - 1  # drain must ignore all input bits
        gauge = 0
        for v in hits:
            gauge ^= g.gauge[v]
        up = front.push(t, hits)
        old = pred
        pred = _planes(front.pred, 1)
        promote = sum(1 << hw.site[v] for v in up)

        def index(v, t=t):
            return hw.site[v] + n * (g.pos[v][0] - t + 2)

        held = sum(1 << index(v) for v in front.q) >> n
        hints = _planes(
            (
                sum(1 << index(v) for v, labels in front.hints.items() if labels.get(m))
                for m in hw.labels
            ),
            3 * n,
        )
        yield events, (gauge, pred ^ old ^ gauge, pred, promote, held, hints)
    if front.q or front.hints:
        raise ValueError("bad terminal drain")


def verify(g, words, shots, *, mapped=None):
    """Check all outputs and the carried internal state at every retirement."""
    if shots < 1:
        raise ValueError("need at least one shot")
    hw = Layout(g)
    schedule = [r for s in range(shots) for r in _prediction(hw, words, s)]
    rows = _simulate(hw, [x for x, expected in schedule], shots, mapped)
    n = hw.n
    alive = _planes([((1 << (2 * n)) - 1) << n] * hw.h, 3 * n)
    count = defaultdict(int)
    for i, (out, (x, expected)) in enumerate(zip(rows, schedule, strict=True)):
        s, t = divmod(i, g.nt + 2)
        row = (*out[:-1], out[-1] & alive)
        for name, a, b in zip(
            ("gauge_delta", "boundary_delta", "correction", "promote", "held", "hints"),
            row,
            expected,
            strict=True,
        ):
            if mapped is not None and name in ("held", "hints"):
                continue
            if a != b:
                raise ValueError(f"shot {s}, slice {t}, {name}: RTL {a:x}, reference {b:x}")
            count[name] += a.bit_count()
        if t < g.nt:
            count["events"] += x.bit_count()
    return dict(
        **hw.parameters(),
        sha256=sha256(hw.emit().encode()).hexdigest(),
        shots=shots,
        retirements=len(rows),
        set_bits=dict(count),
    )


def examples(g, shots=8, seed=7331):
    """Faulty-gate detector samples and independent adversarial bit patterns."""
    if shots < 1:
        raise ValueError("need at least one shot")
    sampler = noisy(g.circuit, 0.001).compile_detector_sampler(seed=seed)
    words = pack(sampler.sample(shots))
    rnd = Random(seed)
    for v, (t, x, j) in g.pos.items():
        extra = (
            True,
            (t + x + j) % 4 == 0,
            rnd.random() < 0.04,
            rnd.random() < 0.16,
            rnd.getrandbits(1),
        )
        words[v] |= _planes(map(int, extra), 1) << shots
    return words, shots + len(extra)


def synthesize(g, yosys, *, words=None, shots=0):
    """Map to generic six-input LUTs including the finite schedule ROM."""
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "front.sv"
        path.write_text(emit(g))
        # Preserve the combinational schedule decode. The default inferred
        # ROM flow can merge address registers into the ROM, leaving Xs at
        # the first acceptance after synchronous reset in gate simulation.
        script = (
            "read_verilog -sv front.sv; proc -norom; synth -top walk_surgery -flatten -noabc; "
            "abc -lut 6; clean -purge; check -assert; stat -json; ltp -noff; "
            "splitnets; clean -purge; write_verilog -noattr mapped.v"
        )
        proc = subprocess.run(
            [yosys, "-p", script],
            cwd=tmp,
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        if proc.returncode:
            raise RuntimeError(proc.stdout[-1500:])
        result = statistics(proc.stdout)
        if words is not None:
            # Compare the actual emitted netlist on one physical and one
            # dense stream. Flattening removes the internal q/hint names.
            pair = [(x & 1) | (((x >> (shots - 1)) & 1) << 1) for x in words]
            mapped = (Path(tmp) / "mapped.v").read_text()
            seen = verify(g, pair, 2, mapped=mapped)
            result["mapped_retirements"] = seen["retirements"]
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-d", "--distance", type=int, default=5)
    parser.add_argument("--trial", choices=("ZZ", "XX", "XZ", "live"), default="ZZ")
    parser.add_argument("--carry", action="store_true", help="three overlapping pair measurements")
    parser.add_argument(
        "--registers",
        action="store_true",
        help="use cyclic result labels on a five-operation Z run",
    )
    parser.add_argument(
        "--gap", type=int, help="number of rounds between merged blocks, with --carry"
    )
    parser.add_argument(
        "--out", type=Path, help="standalone synthesizable SystemVerilog source path"
    )
    parser.add_argument(
        "--shots", type=int, default=8, help="physical shots in addition to five stress cases"
    )
    parser.add_argument("--seed", type=int, default=7331)
    parser.add_argument("--synth", action="store_true")
    parser.add_argument("--yosys", default=which("yosys") or which("yowasp-yosys"))
    parser.add_argument("--emit-only", action="store_true")
    a = parser.parse_args()
    if a.registers and a.trial != "ZZ":
        parser.error("--registers requires ZZ")
    if a.carry or a.registers:
        from .walk_carry import Carry, CarryGeometry

        opts = {} if a.gap is None else {"gap": a.gap}
        if a.registers:
            opts["pairs"] = (0, 1, 0, 1, 0)
        g = CarryGeometry(a.distance, trial=a.trial, **opts)
    else:
        if a.gap is not None:
            parser.error("--gap requires --carry")
        g = Geometry(a.distance, a.trial)
    source = g
    if a.registers:
        g = Carry(source).compiled
    if a.out is not None:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(emit(g))
    if a.emit_only:
        if a.out is None:
            parser.error("--emit-only requires --out")
        return
    words, shots = examples(source, a.shots, a.seed)
    row = {
        "d": a.distance,
        "trial": a.trial,
        "carry": a.carry or a.registers,
        "gap": getattr(g.ring, "gap", None),
        "seed": a.seed,
        "physical_shots": a.shots,
        "p": 0.001,
        "extra_patterns": 5,
        "verify": verify(g, words, shots),
    }
    if a.registers:
        row["registers"] = g.bank
        row["pairs"] = g.ring.pairs
    if a.synth:
        if not a.yosys:
            parser.error("need yosys or yowasp-yosys")
        row["synthesis"] = synthesize(g, a.yosys, words=words, shots=shots)
    print(json.dumps(row, indent=2))


if __name__ == "__main__":
    main()
