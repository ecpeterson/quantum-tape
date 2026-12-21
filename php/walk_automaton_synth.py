"""Map the walking ZZ decoder to generic six-input LUTs and flip-flops.

    python -m php.walk_automaton_synth > docs/walking-automaton-synth.json

Requires the walk packages and Yosys with ABC (yosys or yowasp-yosys on
PATH). Use --export to also save the mapped Verilog in build/walk-rtl.
Top modules are walk_automaton_mapped and walk_filter. Counts include the
finite prefix's shared control and output reductions. They exclude any
external alignment, transport, place/route and timing model. The standalone
CA starts at post-filter events. The combined decoder starts at physical
readout bits and includes a runtime filter bypass.
"""

import argparse
import json
import re
import subprocess
import sys
from hashlib import sha256
from pathlib import Path
from shutil import which

from .walk_filter_rtl import emit
from .walk_inline import Wiring
from .walk_ring import Ring

ROOT = Path(__file__).resolve().parents[1]
RTL = Path("rtl/walk_automaton.sv")
BUILD = Path("build/walk-rtl")


def command(d, combined, seed=False):
    top = "walk_filter" if combined else "walk_automaton"
    read = f"read_verilog -sv {RTL}"
    if seed:
        top = "walk_seed_head"
        read += f" {BUILD}/seed{d}.sv"
    elif combined:
        read += f" {BUILD}/filt{d}.sv"
    else:
        read += f"; chparam -set D {d} {top}"
    return (
        f"{read}; synth -top {top} -flatten -noabc; abc -lut 6; "
        "clean; check -assert; stat -json; ltp -noff"
    )


def statistics(log):
    """Require the mapped and checked result, even if a tool exits early."""
    header = re.search(r'^\{\s*"creator"\s*:', log, flags=re.MULTILINE)
    path = re.search(r"^Longest topological path .*\(length=(\d+)\):", log, flags=re.MULTILINE)
    if not header or not path or "End of script." not in log:
        raise ValueError("missing synthesis, statistics or path result")
    report, _ = json.JSONDecoder().raw_decode(log, header.start())
    cells = report["design"]["num_cells_by_type"]
    ffs = {k: n for k, n in cells.items() if "DFF" in k}
    unexpected = cells.keys() - ffs.keys() - {"$lut", "$scopeinfo"}
    if unexpected or "$lut" not in cells or not ffs:
        raise ValueError(f"expected only LUTs, flip-flops and metadata, got {cells}")
    return dict(
        tool=report["creator"].split(",")[0].rstrip(")") + ")",
        luts=cells["$lut"],
        flip_flops=sum(ffs.values()),
        longest_lut_path=int(path.group(1)),
    )


def measure(yosys, d, combined, export=False, seed=False):
    """Generate fresh sources and retain the logs for both top levels."""
    (ROOT / BUILD).mkdir(parents=True, exist_ok=True)
    if seed:
        from .walk_seed_head import emit as emit_station

        source = ROOT / BUILD / f"seed{d}.sv"
        source.write_text(emit_station(d))
    elif combined:
        source = ROOT / BUILD / f"filt{d}.sv"
        source.write_text(emit(Wiring(Ring(d))))
    else:
        source = ROOT / RTL
    target = BUILD / (("seed" if seed else "filter" if combined else "auto") + str(d))
    script = command(d, combined, seed)
    if export:
        if not combined and not seed:
            script += "; rename -top walk_automaton_mapped"
        script += f"; write_verilog -noattr {target}.v"
    path = (ROOT / target).with_suffix(".log")
    with path.open("w") as stream:
        subprocess.run(
            [yosys, "-p", script], cwd=ROOT, stdout=stream, stderr=subprocess.STDOUT, check=True
        )
    return dict(
        source_sha256=sha256(source.read_bytes()).hexdigest(), **statistics(path.read_text())
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-d", "--distance", type=int, nargs="+", default=[3, 5, 7])
    parser.add_argument("--yosys", default=which("yosys") or which("yowasp-yosys"))
    parser.add_argument("--export", action="store_true")
    parser.add_argument("--seed-head", action="store_true", help="map the buffered T station alone")
    args = parser.parse_args()
    if not args.yosys:
        parser.error("need Yosys with ABC")
    results = []
    for d in args.distance:
        if args.seed_head:
            from .walk_seed_ca import SeedWiring

            results.append(
                dict(
                    d=d,
                    detector_bits=len(SeedWiring(d).loc),
                    **measure(args.yosys, d, True, args.export, seed=True),
                )
            )
            continue
        row = dict(d=d, before=2 * d + 2, hold=d)
        for key, combined in (("automaton", False), ("combined", True)):
            print(f"Mapping {key}, d={d}", file=sys.stderr, flush=True)
            row[key] = measure(args.yosys, d, combined, args.export)
        results.append(row)
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
