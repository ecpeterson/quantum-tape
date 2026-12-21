"""Identical-shot comparison on a closed walking memory lap.

Five patches walk W steps, with perfect syndrome at both ports. Score
any error in the ten propagated logical signs. No lookahead, no seed,
no postselection. This isolates the whole decoder's decision quality
on actual noisy records. A held-out seed is used for this comparison.
"""

import argparse
import json
from pathlib import Path

import pymatching

from .walk_faults import slab
from .walk_offers import Offers


def compare(d, p, shots=10000, seed=502):
    c = slab(d, ("WAIT", False, "T"), p, p / 10)
    pm = pymatching.Matching.from_detector_error_model(
        c.detector_error_model(decompose_errors=True)
    )
    sampler = c.compile_detector_sampler(seed=seed)
    # The same graph, including the same tie order, is used for all
    # changes to iteration count. Distinct port counts require new tables.
    g = Offers(pm, radius=3)
    wide = Offers(pm, radius=3, ports=16)
    close = Offers(pm, radius=3, near=True)
    small = Offers(pm, radius=2)
    methods = {
        "matching": (pm, 0, 0),
        "greedy": (g, 0, 2),
        "plain": (g, 8, 0),
        "refined": (g, 8, 2),
        "wide": (wide, 8, 2),
        "close": (close, 8, 2),
        "short": (small, 8, 2),
        "long": (g, 16, 4),
    }
    counts = {
        k: dict(wrong=0, only_local_wrong=0, only_matching_wrong=0, truncated=0) for k in methods
    }
    for i in range(0, shots, 128):
        e, a = sampler.sample(min(128, shots - i), separate_observables=True)
        for k, (decoder, steps, refine) in methods.items():
            if k != "matching":
                decoder.steps = steps
                decoder.refine = refine
                before = decoder.stats[1]
            y = decoder.decode_batch(e)
            if k != "matching":
                counts[k]["truncated"] += int(decoder.stats[1] - before)
            if y.shape != a.shape or a.shape[1] != 10:
                raise ValueError("need every logical sign")
            wrong = (a != y).any(axis=1)
            if k == "matching":
                base = wrong
            counts[k]["wrong"] += int(wrong.sum())
            counts[k]["only_local_wrong"] += int((wrong & ~base).sum())
            counts[k]["only_matching_wrong"] += int((~wrong & base).sum())
    return dict(d=d, p=p, shots=shots, seed=seed, counts=counts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--shots", type=int, default=10000)
    parser.add_argument("--save", type=Path)
    args = parser.parse_args()
    rows = []
    for d, p in [(7, 0.001), (5, 0.001), (5, 0.0001), (7, 0.0001)]:
        rows.append(compare(d, p, args.shots))
        print(rows[-1], flush=True)
        if args.save:
            args.save.write_text(json.dumps(rows, indent=2) + "\n")
