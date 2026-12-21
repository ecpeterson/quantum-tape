"""A single live CCZ, including a rejected second batch and delayed repairs.

python -m php.walk_lake_sequence --write --output build/ccz.lake
"""

import argparse
import json
from pathlib import Path

from .walk_lake_pair import Run
from .walk_lake_program import IDENTITY, compile_ccz, pack_sequence

SAVED = Path(__file__).resolve().parents[1] / "docs" / "walk-lake-sequence.json"
CUT = 280560
# The final memory interval of the D0 request. The two detector records
# straddle the cut. Sites are doubled coordinates relative to the patch.
FAULTS = ((CUT - 9, "D1", (2, 6), "X"), (CUT - 1, "D2", (6, 0), "Z"))


def experiment(*, p=2e-6, seed=1, run_cls=Run):
    wire = pack_sequence(im.to_bytes() for im in compile_ccz(0, 1, 2))
    edges = []

    def trace(event, t, k, sub, **info):
        if event != "edge" or not CUT - 10 <= t < CUT + 20:
            return
        if info["kind"] not in ("in", "up", "exit", "low", "high"):
            return
        i, sector, u, v = info["src"] or info["dst"]
        life = sim.ch.geo.life
        writes = []
        mask = info["mask"] or 0
        while mask:
            bit = mask & -mask
            patch, axis = divmod(bit.bit_length() - 1, 3)
            writes.append("XZm"[axis] + " " + life[patch].slot)
            mask ^= bit
        edges.append(
            {
                "t": t,
                "level": k,
                "kind": info["kind"],
                "slot": life[i].slot,
                "sector": "ZX"[sector],
                "site": [u, v],
                "writes": writes,
            }
        )

    sim = run_cls(p=p, seed=seed, trace=trace)
    for fault in FAULTS:
        sim.ch.add_idle_fault(*fault)
    result = sim.execute_sequence(wire, strikes=(1,))
    if sim.ch.idle_faults or sim.requests[0]["stop"] != CUT:
        raise ValueError("the selected cut has moved")
    ccz = [4 if x & 7 == 7 else 0 for x in range(32)]
    if result["released"] and (result["rows"] != IDENTITY or result["powers"] != ccz):
        raise ValueError("issued branches did not implement the requested CCZ")
    report = {
        "wire": wire.hex(),
        "seed_strike_request": 1,
        "memory_faults": FAULTS,
        "cut": CUT,
        "edges": edges,
        "blocks": len(sim.steps),
        "sources": len(sim.ch.sources),
        "dock_decisions": [d for d in sim.decisions if d["kind"] == "DOCK"],
        "result": result,
    }
    return report, sim


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--write", action="store_true", help="refresh the saved experiment"
    )
    parser.add_argument("--output", type=Path, help="save the binary sequence")
    parser.add_argument("--trace", type=Path, help="save physical blocks and issue log")
    parser.add_argument(
        "--rtl", action="store_true", help="drive this job with Icarus RTL"
    )
    parser.add_argument(
        "--spatial",
        action="store_true",
        help="run the walking RTL banks at 100 clocks per comparison",
    )
    parser.add_argument(
        "--protected",
        action="store_true",
        help="use physical parity pins and triplicated resident control",
    )
    args = parser.parse_args()
    args.spatial |= args.protected
    if args.rtl or args.spatial:
        from functools import partial

        from .walk_lake_rtl import RTLRun

        report, sim = experiment(
            run_cls=partial(RTLRun, spatial=args.spatial, protected=args.protected)
        )
        if args.spatial:
            import sys

            print(json.dumps(sim.rtl, indent=2), file=sys.stderr)
    else:
        report, sim = experiment()
    data = json.dumps(report, indent=2) + "\n"
    print(data, end="")
    if args.output:
        args.output.write_bytes(bytes.fromhex(report["wire"]))
    if args.trace:
        log = {
            "report": report,
            "issues": sim.issues,
            "steps": sim.steps,
            "decisions": sim.decisions,
        }
        args.trace.write_text(json.dumps(log, indent=2) + "\n")
    if args.write:
        SAVED.write_text(data)
