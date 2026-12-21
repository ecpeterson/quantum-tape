"""Exhaust rotated phenomenological singles and pairs for several bottom rules.

    python -m php.walk_bottom_pairs

One noisy data layer at each t=0..d, one noisy report per check at t=0..d-1.
The top layer remains untimed. The phase is the number of empty updates
prepended to the same records, preserving the cleanout budget at the end.
Test the gait-dependent spacetime wiring only at phase zero.
"""

import argparse
import json
from pathlib import Path

import numpy as np

from .walk_lake_pairs import P, check_graph
from .walk_lake_path import physical
from .walk_stream_fast import decode


def locations(d):
    """Return one word per physical fault, including parallel boundary edges."""
    h = (d + 1) // 2
    n = d * d * (d + 1) + d * (d - 1) * h
    phi = np.zeros((n, d + 1, d - 1, h), bool)
    truth = np.zeros(n, bool)
    k = 0
    for t in range(d + 1):
        for u in range(d):
            for v in range(d):
                # Of the two neighboring check rows v and v+1 only the
                # one of parity i survives in physical column i.
                for i in (u, u + 1):
                    if 0 < i < d:
                        j = v + (v + i) % 2
                        phi[k, t, d - i - 1, j // 2] = True
                truth[k] = u == 0
                k += 1
        if t < d:
            for x in range(d - 1):
                for y in range(h):
                    phi[k, t : t + 2, x, y] = True
                    k += 1
    assert k == n
    # Confirm every signature, logical bit and multiplicity against Stim.
    check_graph(phi, truth, physical(d, P, "rotated").graph)
    return phi, truth


def audit(d, phase=0, threads=2):
    grid, obs = locations(d)
    if phase:
        grid = np.pad(grid, ((0, 0), (phase, 0), (0, 0), (0, 0)))
    rules = ["lake", "axes", "rotated", "reports"]
    if not phase:
        rules.append("spacetime")
        if d == 7:
            rules.append("clear")

    def fresh():
        return dict(wrong=0, residual=0, failed=0, repaired=0, introduced=0)

    scores = {r: dict(singles=fresh(), pairs=fresh()) for r in rules}

    def compare(key, phi, truth):
        for name in rules:
            pred, flag = decode(phi, bottom=name, threads=threads)
            wrong = (pred != truth) & ~flag
            failed = wrong | flag
            if name == "lake":
                baseline = failed
            s = scores[name][key]
            s["wrong"] += int(wrong.sum())
            s["residual"] += int(flag.sum())
            s["failed"] += int(failed.sum())
            s["repaired"] += int((baseline & ~failed).sum())
            s["introduced"] += int((~baseline & failed).sum())

    compare("singles", grid, obs)
    a, b = np.triu_indices(len(grid), k=1)
    for start in range(0, len(a), 8192):
        s = slice(start, start + 8192)
        compare("pairs", grid[a[s]] ^ grid[b[s]], obs[a[s]] ^ obs[b[s]])
    return dict(d=d, phase=phase, singles=len(grid), pairs=len(a), rules=scores)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--threads", type=int, default=2)
    parser.add_argument("--save", type=Path, default=Path("docs/walk-bottom-pairs.json"))
    args = parser.parse_args()
    results = []
    for d in (7, 5, 9):
        for phase in range(10 if d == 7 else 1):
            row = audit(d, phase, args.threads)
            results.append(row)
            print(d, phase, {k: v["pairs"]["failed"] for k, v in row["rules"].items()}, flush=True)
    args.save.write_text(json.dumps(results, indent=2) + "\n")


if __name__ == "__main__":
    main()
