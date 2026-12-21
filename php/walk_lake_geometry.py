"""Couple the narrow rectangle to the rotated check graph, edge by edge."""

import argparse
import json
from pathlib import Path

import numpy as np

from .walk_lake import bits, differences, interval
from .walk_stream_fast import decode

CHANGES = ("narrow", "omit_right", "omit_left", "diagonal", "rotated")


def interpolate(horiz, vert, reports, extra):
    """Each output keeps exactly the same horizontal and report errors.

    Of (d-1) columns of vertical bonds, (d-2) supply one diagonal each
    per row gap. The spare column can be deleted at either edge as a
    control. Horizontal boundary multiplicities change only at the end.
    """
    phi, obs = differences(horiz, vert, reports)
    yield phi.copy(), obs.copy()
    # Zero the last column of vertical edges.
    phi[:, :, -1, :-1] ^= vert[:, :, -1]
    phi[:, :, -1, 1:] ^= vert[:, :, -1]
    yield phi.copy(), obs.copy()
    # Sensitivity to which column is missing. Couple each of the d-2
    # sets of vertical errors to either end of its future diagonal.
    flat = phi.copy()
    flat[:, :, :-1, :-1] ^= vert[:, :, :-1]
    flat[:, :, :-1, 1:] ^= vert[:, :, :-1]
    other = flat.copy()
    other[:, :, 1:, :-1] ^= vert[:, :, :-1]
    other[:, :, 1:, 1:] ^= vert[:, :, :-1]
    yield other, obs.copy()
    # Even i (odd x) has j=0,2,...,d-1. Across the first gap the higher
    # row index belongs to the left column. This alternates with x.
    for x in range(vert.shape[2] - 1):
        a, b = (x, x + 1) if x % 2 == 0 else (x + 1, x)
        flat[:, :, a, 1:] ^= vert[:, :, x]
        flat[:, :, b, :-1] ^= vert[:, :, x]
    yield flat.copy(), obs.copy()
    # Duplicate every boundary edge except the weight-two corner checks.
    flat[:, :, 0, 1:] ^= extra[:, :, 0]
    flat[:, :, -1, :-1] ^= extra[:, :, 1]
    obs ^= (extra[:, :, 1].sum((1, 2)) & 1).astype(bool)
    yield flat, obs


def run(d, p, n, threads):
    h = (d + 1) // 2
    seed = 7191 + 100000 * d + round(p * 1e6)
    rng = np.random.default_rng(seed)
    scores = {key: dict(wrong=0, residual=0, failed=0) for key in CHANGES}
    comparisons = {
        f"{a}/{b}": dict(lost=0, gained=0)
        for a, b in (
            ("narrow", "omit_right"),
            ("narrow", "omit_left"),
            ("omit_right", "diagonal"),
            ("omit_left", "diagonal"),
            ("diagonal", "rotated"),
        )
    }
    for i in range(0, n, 2048):
        m = min(2048, n - i)
        variants = interpolate(
            bits(rng, p, (m, d + 1, d, h)),
            bits(rng, p, (m, d + 1, d - 1, h - 1)),
            bits(rng, p, (m, d, d - 1, h)),
            bits(rng, p, (m, d + 1, 2, h - 1)),
        )
        fails = {}
        for key, (phi, truth) in zip(CHANGES, variants, strict=True):
            pred, flag = decode(phi, threads=threads)
            fails[key] = flag | (pred != truth)
            scores[key]["wrong"] += int(((pred != truth) & ~flag).sum())
            scores[key]["residual"] += int(flag.sum())
            scores[key]["failed"] += int(fails[key].sum())
        for key, c in comparisons.items():
            a, b = key.split("/")
            c["lost"] += int((~fails[a] & fails[b]).sum())
            c["gained"] += int((fails[a] & ~fails[b]).sum())
    for row in scores.values():
        row["ci"] = interval(row["failed"], n)
    return dict(d=d, p=p, shots=n, seed=seed, scores=scores, paired=comparisons)


def main():
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("--threads", type=int, default=3)
    a.add_argument("--save", type=Path, default=Path("docs/walk-lake-geometry.json"))
    args = a.parse_args()
    results = []
    for d, p, n in (
        (7, 0.003, 1000000),
        (7, 0.001, 1000000),
        (13, 0.003, 200000),
        (13, 0.006, 100000),
    ):
        row = run(d, p, n, args.threads)
        print(d, p, n, [v["failed"] for v in row["scores"].values()], flush=True)
        results.append(row)
    args.save.write_text(json.dumps(results, indent=2) + "\n")


if __name__ == "__main__":
    main()
