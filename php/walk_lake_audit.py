"""Compare the fixed-budget runs against the plot, including zero counts.

--tail adds the inferred low-noise shot budgets through d=19. Those draws
are a separate experiment and are never pooled with the 65 primary tests.
"""

import argparse
import json
from math import log
from pathlib import Path
from statistics import linear_regression

from scipy.stats import fisher_exact

from .walk_lake import OUT, SEED, SIZES, evaluate, unrotated

ROOT = Path("docs")


def compare(data, ref):
    points = []
    by_coord = {(r["L"], r["p"]): r for r in ref["rows"]}
    if set(by_coord) != {(r["d"], r["p"]) for r in data} or len(by_coord) != len(data):
        raise ValueError("grid mismatch")
    for row in data:
        d, p = row["d"], row["p"]
        r = by_coord[d, p]
        f, n = row["failed"], row["shots"]
        g, m = r["inferred_failures"], r["inferred_shots"]
        test = float(fisher_exact([[f, n - f], [g, m - g]]).pvalue)
        points.append(
            dict(
                d=d,
                p=p,
                ours=f / n,
                figure=g / m,
                delta=f / n - g / m,
                covered=row["ci"][0] <= r["figure"] <= row["ci"][1],
                fisher_p=test,
            )
        )
    return dict(
        points=len(data),
        shots=sum(r["shots"] for r in data),
        inferred_shots=sum(r["inferred_shots"] for r in ref["rows"]),
        zeros=sum(r["failed"] == 0 for r in data),
        covered=sum(r["covered"] for r in points),
        min_p=min(points, key=lambda r: r["fisher_p"]),
        raw_below_05=sum(r["fisher_p"] < 0.05 for r in points),
        bonferroni_rejections=sum(r["fisher_p"] < 0.05 / len(points) for r in points),
        rows=points,
    )


def slope(rows, d):
    selected = sorted((r["p"], r["rate"]) for r in rows if r["d"] == d and r["p"] <= 0.006)
    if len(selected) != 4 or not all(y for _, y in selected):
        return None
    return linear_regression(*zip(*[(log(x), log(y)) for x, y in selected])).slope


def additional(ref, threads):
    OUT.mkdir(parents=True, exist_ok=True)
    tail = []
    for r in ref["rows"]:
        d, p = r["L"], r["p"]
        if d > 19 or p > 0.006:
            continue
        n = r["inferred_shots"]
        file = OUT / f"extra-{d}-{p}-{n}.json"
        if file.exists():
            row = json.loads(file.read_text())
        else:
            seed = SEED + 10_000_000 + d * 100000 + round(p * 1e6)
            row = dict(d=d, p=p, seed=seed, K=5, **evaluate(unrotated(d, p, seed), n, threads))
            file.write_text(json.dumps(row, indent=2) + "\n")
        print(d, p, n, row["failed"], flush=True)
        tail.append(row)
    return tail


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--tail", action="store_true")
    args = parser.parse_args()
    ref = json.loads((ROOT / "walk-figure16.json").read_text())
    data = json.loads((ROOT / "walk-lake.json").read_text())
    if args.tail:
        tail = additional(ref, args.threads)
        (ROOT / "walk-lake-tail.json").write_text(json.dumps(tail, indent=2) + "\n")
        print("Additional fitted slopes", [slope(tail, d) for d in SIZES[:3]])
    report = compare(data, ref)
    report["fitted_slopes"] = [
        dict(d=d, figure=ref["gamma"][str(d)], ours=slope(data, d)) for d in SIZES
    ]
    (ROOT / "walk-lake-audit.json").write_text(json.dumps(report, indent=2) + "\n")
    print({k: v for k, v in report.items() if k != "rows"})


if __name__ == "__main__":
    main()
