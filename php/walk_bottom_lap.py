"""Verify the two-location WAIT result by projection and finite local histories.

    python -m php.walk_bottom_lap

Validate all ten one-sector projected edge sets against the full detector
error model before decomposition. A single edge clears within three input
ticks. Thus only differences of 0, 1 and 2 between the starts of two edges
need a joint test. Replay any promotion at every compatible phase of the upper layers.
"""

import json
from itertools import combinations_with_replacement
from pathlib import Path

import numpy as np
import pymatching

from .walk_bottom_local import Bottom, memory, neighbors
from .walk_faults import slab
from .walk_lake_wait import reindex
from .walk_memory_ca import KEY
from .walk_stream_fast import decode


def edges(d, t, gait):
    for x in range(1, d):
        for j in range((d - x) % 2, d + 1, 2):
            u = t, x, j
            if x in (1, d - 1):
                yield (u,), int(x == d - 1)
            for v in neighbors(d, gait, u):
                if v > u:
                    yield (u, v), 0


def verify_projection(d, rounds, p):
    c = slab(d, KEY, p, p / 10)
    pm = pymatching.Matching.from_detector_error_model(
        c.detector_error_model(decompose_errors=True)
    )
    order = reindex(d, pm).reshape(10, rounds + 1, d - 1, (d + 1) // 2)
    # Reflect the X sectors exactly as in the timed replay.
    order[5:] = order[5:, ..., ::-1].copy()
    lookup = [None] * order.size
    for (s, t, i, y), k in np.ndenumerate(order):
        lookup[k] = (s, (t, i + 1, 2 * y + i % 2))
    observed = [set() for _ in range(10)]
    for op in c.detector_error_model():
        if op.type != "error":
            continue
        groups = {}
        for v in op.targets_copy():
            if v.is_relative_detector_id():
                s, q = lookup[v.val]
                groups.setdefault(s, [[], 0])[0].append(q)
            elif v.is_logical_observable_id():
                groups.setdefault(v.val, [[], 0])[1] ^= 1
        for s, (hits, truth) in groups.items():
            observed[s].add((tuple(sorted(hits)), truth))
    sizes = {}
    for gait, start in (("walk", 0), ("cross", 5)):
        expected = {
            (e, f) for t in range(rounds + 1) for e, f in edges(d, t, gait) if e[-1][0] <= rounds
        }
        for s in range(start, start + 5):
            if expected != observed[s]:
                raise AssertionError((s, len(expected - observed[s]), len(observed[s] - expected)))
        sizes[gait] = len(expected)
    return sizes


def local(d, gait, start):
    bank = [list(edges(d, start + dt, gait)) for dt in range(3)]

    def run(events, truth, steps):
        ca = Bottom(d, gait)
        cut = 0
        promoted = False
        for t in range(start, start + steps):
            up, flip = ca.push(t, [q for q in events if q[0] == t])
            promoted |= bool(up)
            cut ^= flip
        if ca.q or ca.rim:
            return "pending"
        if promoted:
            # A stride parity repeats after two ticks, while the outward
            # shifts repeat after ten. Check the union of their phases.
            period = 2 if gait == "walk" else 1
            for offset in range(0, 10, period):
                phi = np.zeros((start + steps + offset, d - 1, (d + 1) // 2), bool)
                for t, x, j in events:
                    phi[t + offset, x - 1, j // 2] = True
                if memory(phi, gait) != (truth, False):
                    return "promotion_failed"
            return "correct_with_promotion"
        if cut != truth:
            return "wrong"
        return "correct"

    def count(outcomes):
        from collections import Counter

        return dict(Counter(outcomes))

    singles = count(run(a, f, 3) for a, f in bank[0])

    # Independently replay every overlapping pair with the packed layer.
    def check_native(keys, delay):
        phases = range(0, 10, 2 if gait == "walk" else 1)
        n = len(keys)
        phi = np.zeros((n, start + delay + 2, d - 1, (d + 1) // 2), bool)
        truth = np.zeros(n, bool)
        for i, ((a, f), (b, g)) in enumerate(keys):
            for t, x, j in set(a) ^ set(b):
                phi[i, t, x - 1, j // 2] = True
            truth[i] = f ^ g
        for k in phases:
            raw = np.pad(phi, ((0, 0), (k, 0), (0, 0), (0, 0)))
            prediction, flag = decode(raw, threads=2, bottom="spacetime", gait=gait)
            if flag.any() or (prediction != truth).any():
                raise AssertionError("native pair failure")
        return len(phases)

    pairs = []
    for delay, other in enumerate(bank):
        if delay:
            keys = ((a, b) for a in bank[0] for b in other)
        else:
            keys = combinations_with_replacement(other, 2)
        keys = list(keys)
        phases = check_native(keys, delay)
        pairs.append(count(run(set(a) ^ set(b), f ^ g, delay + 4) for (a, f), (b, g) in keys))
    return dict(gait=gait, start=start, singles=singles, pairs=pairs, phases=phases)


def main():
    import argparse

    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--distance", type=int, default=7, choices=(5, 7, 9))
    d = ap.parse_args().distance
    rounds = 14 * (d + 1)
    result = dict(
        d=d,
        rounds=rounds,
        p=0.001,
        sectors=10,
        projected=verify_projection(d, rounds, 0.001),
        tests=[],
    )
    for gait, start in (("walk", 0), ("walk", 1), ("cross", 0)):
        row = local(d, gait, start)
        result["tests"].append(row)
        print(row, flush=True)
        if row["singles"] != {"correct": sum(1 for _ in edges(d, start, gait))}:
            raise AssertionError("a single edge must clear locally within three ticks")
        if any(set(counts) - {"correct", "correct_with_promotion"} for counts in row["pairs"]):
            raise AssertionError("scalar pair failure")
    suffix = "" if d == 7 else f"-{d}"
    Path(f"docs/walk-bottom-lap{suffix}.json").write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
