"""Compare finite-size trends with only the input model changed."""

import argparse
import json
from pathlib import Path

from .walk_lake import OUT, SIZES
from .walk_lake_path import run


def main():
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("--threads", type=int, default=4)
    a.add_argument("--resume", action="store_true")
    a.add_argument("--source", type=Path, default=Path("docs/walk-lake-path.json"))
    a.add_argument("--save", type=Path, default=Path("docs/walk-lake-scale.json"))
    args = a.parse_args()
    saved = {(r["stage"], r["d"], r["p"]): r for r in json.loads(args.source.read_text())}
    OUT.mkdir(exist_ok=True, parents=True)
    results = []
    for stage, rates in (
        ("idle", (0.001, 0.0015, 0.002, 0.0025, 0.003)),
        ("rotated", (0.006, 0.007, 0.008, 0.009, 0.010, 0.011)),
    ):
        for p in rates:
            for d in SIZES:
                key = stage, d, p
                n = 20000
                file = OUT / f"bridge-{d}-{p}-{stage}-{n}.json"
                if key in saved:
                    row = saved[key]
                elif args.resume and file.exists():
                    row = json.loads(file.read_text())
                else:
                    row = run(d, p, stage, n, args.threads)
                    file.write_text(json.dumps(row, indent=2) + "\n")
                results.append(row)
                print(stage, p, d, row["shots"], row["failed"], row["matching"], flush=True)
    args.save.write_text(json.dumps(results, indent=2) + "\n")


if __name__ == "__main__":
    main()
