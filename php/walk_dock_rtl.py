"""Clock the distance-seven J multicast, preserving its link-by-link trace.

    python -m php.walk_dock_rtl
    python -m php.walk_dock_rtl --mapped

Bit i of a mask addresses the incoming directed link to node i. Node 0
has no incoming link. Tick 0 is the launch pulse. Each sample pairs the
transmission just before the rising edge with the outputs just after it.
"""

import argparse
import json
import subprocess
from functools import lru_cache
from pathlib import Path
from shutil import which
from tempfile import TemporaryDirectory

from .walk_broadcast import changed_sites, subtree, transmit

RTL = Path(__file__).resolve().parents[1] / "rtl" / "walk_dock_tree.sv"
TICKS = 56


@lru_cache(maxsize=1)
def layout():
    """Return the ordered parent map and the set of active physical taps."""
    taps = frozenset.union(*map(frozenset, changed_sites(7).values()))
    return subtree(7, taps), taps


BENCH = r"""
module bench;
    logic clk=0, rst=1, start=0;
    logic [2:0] source_j;
    logic [97:0] flip;
    wire [97:0] tx, tx_valid, tap_j, tap_valid;
    logic [97:0] sent, valid, held;
    walk_dock_tree dut(.tick_enable(1'b1), .*);
    integer f, t;
    initial begin
        #1 clk=1; #1 clk=0; rst=0;
        f=$fopen("vectors.txt", "r");
        while ($fscanf(f, "%h", source_j)==1) begin
            for (t=0; t<56; t=t+1) begin
                if ($fscanf(f, "%h", flip)!=1) $fatal(1, "short vector");
                start=(t==0);
                #1 sent=tx; valid=tx_valid;
                #1 clk=1;
                #1 $display("%h %h %h %h", sent, valid, tap_j, tap_valid);
                clk=0; source_j='x;
            end
            held=tap_j;
            repeat (12) begin
                #1 clk=1; #1 clk=0;
                if (tx_valid!==0 || !(&tap_valid) || tap_j!==held)
                    $fatal(1, "unstable actuation");
            end
        end
        $fclose(f);
        $finish;
    end
endmodule
"""


def _build(work, mapped):
    (work / "bench.sv").write_text(BENCH)
    (work / "tree.sv").write_text(RTL.read_text())
    design = "tree.sv"
    if mapped:
        yosys = which("yosys") or which("yowasp-yosys")
        if not yosys:
            raise RuntimeError("mapped replay needs Yosys with ABC")
        design = "mapped.v"
        script = ("read_verilog -sv tree.sv; synth -top walk_dock_tree; "
                  "check -assert; write_verilog -noattr mapped.v")
        subprocess.run([yosys, "-q", "-p", script], cwd=work, check=True)
    subprocess.run(["iverilog", "-g2012", "-s", "bench", "-o", "test.vvp", design, "bench.sv"],
                   cwd=work, check=True)


def simulate_many(cases, *, mapped=False):
    """Run (three-bit source, {send_tick: flip_mask}) messages without resets."""
    vectors = []
    for source, flips in cases:
        if not 0 <= source < 8 or any(t not in range(TICKS) for t in flips):
            raise ValueError("need three source lanes and ticks in 0..55")
        if any(mask < 0 or mask >= 1 << 98 for mask in flips.values()):
            raise ValueError("flip mask outside tree")
        vectors.append([source] + [flips.get(t, 0) for t in range(TICKS)])
    with TemporaryDirectory() as folder:
        work = Path(folder)
        _build(work, mapped)
        (work / "vectors.txt").write_text("".join(
            " ".join(format(v, "x") for v in row) + "\n" for row in vectors
        ))
        result = subprocess.run(["vvp", "test.vvp"], cwd=work, check=True,
                                stdout=subprocess.PIPE, text=True)
    lines = iter(result.stdout.splitlines())
    traces = []
    for _, *errors in vectors:
        trace = []
        for tick, flip in enumerate(errors):
            tx, tx_valid, tap_j, tap_valid = (int(v, 16) for v in next(lines).split())
            if flip & ~tx_valid:
                raise ValueError("injected flip on an idle link")
            trace.append(dict(tick=tick, tx=tx, tx_valid=tx_valid, flip=flip,
                              tap_j=tap_j, tap_valid=tap_valid))
        traces.append(trace)
    return traces


def simulate(source_j, flips=None, *, mapped=False):
    return simulate_many([(source_j, flips or {})], mapped=mapped)[0]


def verify(source_j, trace):
    """Check each site's decision and exact ready tick, including relay sites."""
    tree, taps = layout()
    bit = int(source_j.bit_count() >= 2)
    faults = {(q, row["tick"]) for row in trace for i, q in enumerate(tree)
              if row["flip"] & (1 << i)}
    reference = transmit(tree, bit, faults)
    uses = sum(row["tx_valid"].bit_count() for row in trace)
    if uses != 25 * (len(tree) - 1):
        raise ValueError("wrong link-use count")
    for row in trace:
        for i, q in enumerate(tree):
            ready, decision = reference[q]
            if (row["tap_valid"] >> i) & 1 != int(row["tick"] >= ready):
                raise ValueError(f"wrong decision time at {q}")
            if row["tick"] >= ready and (row["tap_j"] >> i) & 1 != decision:
                raise ValueError(f"wrong decision at {q}")
    return dict(source=source_j, flips=len(faults), transmissions=uses,
                wrong_taps=sum(reference[q][1] != bit for q in taps),
                last_ready=max(reference[q][0] for q in taps))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mapped", action="store_true")
    options = parser.parse_args()
    vectors = [(7, {}), (5, {t: 2 for t in range(5)}),
               (0, {t: 2 for t in (0, 1, 2, 6, 7, 8, 12, 13, 14)})]
    traces = simulate_many(vectors, mapped=options.mapped)
    print(json.dumps([verify(s, trace) for (s, _), trace in zip(vectors, traces)], indent=2))
