"""Map individual programmable min-sum, offer and exchange cells to generic six-input LUTs.

    python -m php.walk_minsum_synth > docs/walk-minsum-synth.json
    python -m tests.test_walk_minsum_rtl --mapped
    python -m tests.test_walk_exchange --mapped

Requires the walk packages and Yosys with ABC. The results include one
register per outgoing message bit. They exclude the caller's hit and edge
storage, routing, iteration control and residual correction logic. A fixed
graph could hardwire weights and masks that this test keeps programmable.
"""

import argparse
import json
import subprocess
import sys
from hashlib import sha256
from pathlib import Path
from shutil import which

from .walk_automaton_synth import statistics

ROOT = Path(__file__).resolve().parents[1]
BUILD = Path("build/walk-rtl")


def measure(yosys, degree, width, damp, name):
    top = "walk_" + name
    (ROOT / BUILD).mkdir(parents=True, exist_ok=True)
    target = BUILD / ("exchange" if name == "exchange" else f"{name}_{degree}_{width}_{damp}")
    params = (
        ""
        if name == "exchange"
        else f"chparam -set DEG {degree} -set WIDTH {width} -set DAMP {damp} {top}; "
    )
    script = (
        f"read_verilog -sv rtl/{top}.sv; "
        f"{params}synth -top {top} -flatten -noabc; abc -lut 6; "
        "clean; check -assert; stat -json; ltp -noff; "
        f"write_verilog -noattr {target}.v"
    )
    log = (ROOT / target).with_suffix(".log")
    with log.open("w") as fp:
        subprocess.run(
            [yosys, "-p", script], stdout=fp, stderr=subprocess.STDOUT, cwd=ROOT, check=True
        )
    stats = statistics(log.read_text())
    if name == "exchange":
        return dict(width=12, id_bits=16, **stats)
    return dict(degree=degree, width=width, damp=damp, **stats)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--yosys", default=which("yosys") or which("yowasp-yosys"))
    parser.add_argument("--degree", type=int, nargs="+", default=[16, 17])
    parser.add_argument("--offer-degree", type=int, nargs="+", default=[8])
    parser.add_argument("--only", choices=["minsum", "offer", "exchange"])
    parser.add_argument("--width", type=int, default=12)
    parser.add_argument("--damp", type=int, nargs="+", choices=[0, 1], default=[0, 1])
    args = parser.parse_args()
    if not args.yosys:
        parser.error("need Yosys with ABC")
    report = {}
    for name, degrees in (("minsum", args.degree), ("offer", args.offer_degree)):
        if args.only and args.only != name:
            continue
        source = Path("rtl") / f"walk_{name}.sv"
        rows = []
        for degree in degrees:
            for damp in args.damp:
                row = measure(args.yosys, degree, args.width, damp, name)
                print(name, row, file=sys.stderr, flush=True)
                rows.append(row)
        report[name] = dict(
            source=str(source),
            source_sha256=sha256((ROOT / source).read_bytes()).hexdigest(),
            scope="One programmable detector cell including outgoing registers. No edge storage, physical routing, controller or residual repair.",
            cells=rows,
        )
    if args.only in (None, "exchange"):
        source = Path("rtl/walk_exchange.sv")
        row = measure(args.yosys, None, None, None, "exchange")
        report["exchange"] = dict(
            source=str(source),
            source_sha256=sha256((ROOT / source).read_bytes()).hexdigest(),
            scope="One serial exchange cell per hit. No mate table, neighbor gain lookup, interconnect or commit controller.",
            cells=[row],
        )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
