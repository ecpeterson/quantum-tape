"""Adaptive end-to-end trials with the spatial hierarchy in the loop."""

import argparse
import json
from pathlib import Path

from .walk_hierarchy_factory import FactoryHierarchy
from .walk_noisy import attempt


def trials(d, n):
    for index, p in enumerate([0.0001, 0.001]):
        seed = 15000 + d * 100 + index
        e = FactoryHierarchy(d, p, p / 10, seed)
        out = attempt(e, n, seed, raw_p=0.001)
        if e.live or e.stats["hits"] != out["events"]:
            raise AssertionError("unfinished trajectory")
        yield out


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("-d", type=int, default=7)
    a.add_argument("--shots", type=int, default=96)
    a.add_argument("--out", type=Path, default=Path("docs/walk-hierarchy-factory-trials.json"))
    args = a.parse_args()
    results = []
    for row in trials(args.d, args.shots):
        print(row, flush=True)
        results.append(row)
    args.out.write_text(json.dumps(results, indent=2) + "\n")
