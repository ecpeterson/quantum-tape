"""Replay physical input through the RTL instruction, detector and frame path."""

import argparse
import json
from pathlib import Path

from .walk_frame_trace import _feedback, run
from .walk_hierarchy_factory import FactoryHierarchy
from .walk_noisy import attempt

CASES = ((41271, 0.001), (821, 0.0001), (41270, 0.001), (41272, 0.00035), (41273, 0.0003))


def capture(d, p, seed):
    e = FactoryHierarchy(d, p, p / 10, seed, raw=True, record=True)
    r = attempt(e, 1, seed, raw_p=0.001, capture=True)
    r["trace_ca"] = e.log
    return r


def replay(report, directory, sim=None):
    e = FactoryHierarchy(report["d"], report["p"], report["idle"], 0, record=True)
    result = run(report, e, directory) if sim is None else _feedback(report, e, directory, sim, {})
    # The accepted trajectory contains an extra ideal endpoint solely
    # in the simulator. Compare everything through physical handoff.
    monitor = json.loads(json.dumps(e.log))
    if json.loads(json.dumps(report["trace_ca"][: len(monitor)])) != monitor:
        raise AssertionError("noncausal trace mismatch")
    result["log_records"] = len(monitor)
    result["final_fidelity"] = report["first"]["fidelity"]
    return result


def main():
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("--distance", type=int, default=7)
    a.add_argument("--raw", type=Path, default=Path("build"))
    a.add_argument("--reuse", action="store_true")
    a.add_argument("--save", type=Path, default=Path("docs/walk-hierarchy-demo.json"))
    args = a.parse_args()
    args.raw.mkdir(parents=True, exist_ok=True)
    rows = []
    sim = None
    for seed, p in CASES:
        path = args.raw / f"atlas-{args.distance}-{seed}.json"
        if args.reuse:
            r = json.loads(path.read_text())
            if (r["d"], r["seed"], r["p"], r["decoder"]) != (args.distance, seed, p, "hierarchy"):
                raise ValueError(f"wrong capture at {path}")
        else:
            r = capture(args.distance, p, seed)
            path.write_text(json.dumps(r))
        folder = args.raw / "walk-rtl" / path.stem
        row = replay(r, folder, sim)
        if sim is None:
            sim = folder / "sim"
        rows.append(row)
        print(row, flush=True)
    args.save.write_text(json.dumps(rows, indent=2) + "\n")


if __name__ == "__main__":
    main()
