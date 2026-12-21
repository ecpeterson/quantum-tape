"""Generate and compare a complete moving one-pitch hierarchy for d=2^k+1."""

import argparse
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from .walk_hierarchy import Hierarchy, levels, packed
from .walk_hierarchy_front import cycles
from .walk_hierarchy_front import emit as front
from .walk_lake_path import physical

ROOT = Path(__file__).resolve().parents[1]


def index(d, l, t, x, y):
    c = 2 * d + 2
    return c * y + (d - (2 * x - 1 - l.w) * l.stride + t) % c


def emit(d=9):
    layout = levels(d)
    if (d - 1) & (d - 2):
        raise ValueError("aligned hierarchy needs power-of-two d-1")
    c = 2 * d + 2
    n = c * layout[0].h
    interval = 10 * layout[-1].stride
    logic = []
    for k, l in enumerate(layout):
        w, h, s, t = l.w, l.h, l.stride, l.timer or 1
        size = c * h
        b = 4 * t.bit_length()
        if k == 0:
            feed = "    assign incoming0=promotions;"
        else:
            # Child centers flank the parent by S/2 lab columns.
            taps = []
            for i in range(size):
                y, x = divmod(i, c)
                links = [
                    f"out{k - 1}[{j * c + (x + a) % c}]"
                    for a in (-s // 2, s // 2)
                    for j in (2 * y, 2 * y + 1)
                    if j < layout[k - 1].h
                ]
                taps.append(f"    assign incoming{k}[{i}]=" + " ^ ".join(links) + ";")
            feed = "\n".join(taps)
        logic.append(f"""
    wire [{size - 1}:0] incoming{k}, out{k}, inbox{k}, younger{k}, older{k};
    wire [{size * b - 1}:0] fields{k};
    wire fire{k}=(tick%{s}==0);
    wire drift{k}=(tick%{10 * s}=={s});
{feed}
    walk_hierarchy_level #(.D({d}),.W({w}),.H({h}),.S({s}),.T({t})) layer{k}(
        .clk(clk), .rst(rst), .launch(launch), .fire(fire{k}), .drift(drift{k}),
        .phase(phase), .arrivals(incoming{k}), .departing(out{k}),
        .delta(exits[{k}]), .occupied(activity[{k}]), .fields(fields{k}),
        .inbox(inbox{k}), .younger(younger{k}), .older(older{k}));""")
    sources = [
        (ROOT / "rtl" / f"walk_{p}.sv").read_text() for p in ("lake_cell", "hierarchy_level")
    ]
    return "\n".join(
        [
            *sources,
            front(d),
            f"""
// All scales operate concurrently. Input is one local bit per physical
// position, masked to the Z checks. No activity or retirement-dependent
// stall. cut is a running prediction, not a live surgery release signal.
module walk_hierarchy(
    input wire clk, rst, start,
    input wire [{n - 1}:0] hits,
    output wire ready,
    output reg valid, cut
);
    wire working, launch, front_cut;
    reg [2:0] phase;
    reg [$clog2({interval})-1:0] tick;
    wire [{n - 1}:0] promotions;
    wire [{len(layout) - 1}:0] exits, activity;
    assign ready=!rst && !working && !launch && phase==0;
    walk_hierarchy_front front(
        .clk(clk),.rst(rst),.start(start && ready),.hits(hits),
        .promotions(promotions),.cut(front_cut),.busy(working),.valid(launch));
{chr(10).join(logic)}
    always @(posedge clk) begin
        if (rst) begin
            phase<=0;
            tick<=0;
            cut<=0;
            valid<=0;
        end else begin
            valid<=phase==4;
            if (launch) begin
                phase<=1;
                cut<=cut ^ front_cut ^ (^exits);
            end else if (phase==4) begin
                tick<=tick=={interval - 1} ? 0 : tick+1'b1;
                phase<=0;
            end else if (phase!=0) phase<=phase+1'b1;
        end
    end
endmodule
""",
        ]
    )


def words(ca):
    """Every persistent data plane, encoded after the physical shift."""
    c = 2 * ca.d + 2
    l0 = ca.layout[0]

    def bitword(l, items):
        return sum(1 << index(ca.d, l, ca.t, x, y) for (x, y), m in items if m)

    def banks(bits):
        return sum(
            bitword(l0, zip(l0.sites, bits[i * ca.bottom.n :])) << (i * c * l0.h) for i in (0, 1)
        )

    out = [ca.cut, banks(ca.bottom.q), banks(ca.bottom.rim)]
    for k, l in enumerate(ca.layout):
        a = max(l.timer.bit_length(), 1)
        word = 0
        for v, field in enumerate(ca.fields[k]):
            for (x, y), ages in field.items():
                (age,) = ages
                word |= (age + 1) << (a * (4 * index(ca.d, l, ca.t, x, y) + v))
        old, new = ca.pipes[k]
        out.extend(
            [
                word,
                bitword(l, ca.inbox[k].items()),
                bitword(l, new.items()),
                bitword(l, old.items()),
            ]
        )
    return out


def verify(d, cases):
    """A case is (name, phi, truth, drain). Use exact-cadence input."""
    layout = levels(d)
    c, n = 2 * d + 2, (2 * d + 2) * layout[0].h
    period = cycles(d) + 5
    signals = ["cut", "front.q", "front.rim"]
    for k in range(len(layout)):
        signals.extend(f"{name}{k}" for name in ("fields", "inbox", "younger", "older"))
    rows = []
    report = []
    for name, phi, truth, drain in cases:
        ca = Hierarchy(d, exit_width=1)
        hits = list(packed(phi[None]))
        hits.extend([[0] * ca.bottom.n] * drain)
        for t, bits in enumerate(hits):
            raw = sum(
                1 << index(d, layout[0], t, x, y) for (x, y), m in zip(layout[0].sites, bits) if m
            )
            busy = ca.push(bits)
            rows.append((int(t == 0), raw, words(ca)))
        report.append(
            dict(
                name=name,
                inputs=len(phi),
                drain=drain,
                reached=ca.reached,
                unfinished=bool(busy),
                prediction=ca.cut,
                truth=truth,
            )
        )
    bench = f"""
module bench;
    reg clk=0,rst=0,start=0;
    reg [{n - 1}:0] hits;
    wire ready,valid,cut;
    walk_hierarchy dut(.*);
    task step;
        begin #1; clk=1; #1; clk=0; #1; end
    endtask
    integer f,i,j,reset;
    initial begin
        f=$fopen("in.txt","r");
        for (i=0; i<{len(rows)}; i=i+1) begin
            if ($fscanf(f,"%d %h",reset,hits)!=2) $fatal(1,"input");
            if (reset) begin rst=1; step; rst=0; #1; end
            if (!ready) $fatal(1,"missed arrival");
            start=1; step; start=0;
            for (j=1; j<{period}; j=j+1) begin
                if (valid || ready) $fatal(1,"early completion");
                step;
            end
            if (!valid || !ready) $fatal(1,"missed deadline");
            $display("row {" ".join(["%h"] * len(signals))}",{",".join("dut." + s for s in signals)});
        end
    end
endmodule
"""
    with TemporaryDirectory() as temp:
        root = Path(temp)
        (root / "in.txt").write_text("".join(f"{reset} {raw:x}\n" for reset, raw, _ in rows))
        (root / "run.sv").write_text(emit(d) + bench)
        subprocess.run(
            ["iverilog", "-g2012", "-s", "bench", "-o", "sim", "run.sv"], cwd=temp, check=True
        )
        proc = subprocess.run(["vvp", "sim"], cwd=temp, text=True, stdout=subprocess.PIPE)
        if proc.returncode:
            raise RuntimeError(proc.stdout[-600:])
    outputs = [s.split()[1:] for s in proc.stdout.splitlines() if s.startswith("row ")]
    for i, ((_, _, expected), actual) in enumerate(zip(rows, outputs, strict=True)):
        for key, a, b in zip(signals, expected, actual, strict=True):
            if a != int(b, 16):
                raise ValueError(f"row {i} {key} expected {a:x} got {b}")
    return dict(
        d=d,
        circumference=c,
        comparisons=len(rows),
        cycles=period,
        planes_compared=signals,
        cases=report,
    )


def examples(d):
    shape = (d - 1, (d + 1) // 2)
    yield "empty", np.zeros((10, *shape), bool), 0, 0
    if d == 9:
        chain = np.zeros((141, *shape), bool)
        chain[18, [2, 6], 0] = 1
        yield "four-idle chain", chain, 0, 0
    # Exercise a lone charge across a wrap, then high simultaneous activity.
    single = np.zeros((25, *shape), bool)
    single[1, 2, 0] = 1
    yield "isolated hit", single, None, 10 * levels(d)[-1].stride + 12 * d
    idle = np.random.default_rng(4444).random((93, *shape)) < 0.17
    yield "dense synthetic", idle, None, 12 * d
    sample = physical(d, 0.001, "lap").sampler(78771)
    phi, truth = sample(2048)
    for i in (0, 1, 2, 3, 4):
        yield f"walking circuit {i}", phi[i], int(truth[i]), 12 * d
    if d == 9:
        for i in (46, 725):
            yield f"late walking circuit {i}", phi[i], int(truth[i]), 64


def main():
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("-d", type=int, default=9)
    a.add_argument("--out", type=Path)
    a.add_argument("--check", action="store_true")
    args = a.parse_args()
    if args.out:
        args.out.write_text(emit(args.d))
    if args.check:
        print(json.dumps(verify(args.d, examples(args.d)), indent=2))
    elif not args.out:
        print(emit(args.d))


if __name__ == "__main__":
    main()
