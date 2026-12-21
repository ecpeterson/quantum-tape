"""All subsets of the physical time-like reset witness through a moving merge."""

import json
from collections import Counter

from .walk_head import head_records
from .walk_surgery import Decoder, Geometry


def patterns(g):
    """Inject each preparation flip in Stim. Index parallel shots by fault mask."""
    d = g.ring.distance
    c = g.circuit
    resets = head_records(d, **g.ring.head_args)["timelike"]
    ticks = [i for i, op in enumerate(c) if op.name == "TICK"]
    words = [0] * c.num_detectors
    truth = 0
    full = (1 << (1 << d)) - 1
    for k, (tick, q, pauli) in enumerate(resets):
        j = ticks[tick]
        if pauli != "X" or not any(
            op.name == "R" and q in [v.value for v in op.targets_copy()]
            for op in c[ticks[tick - 1] : j]
        ):
            raise ValueError("not a Z preparation")
        e = c[:j]
        e.append("X_ERROR", [q], 1)
        e += c[j:]
        a, b = e.compile_detector_sampler().sample(1, separate_observables=True)
        hits = a[0].nonzero()[0].tolist()
        if sorted(g.pos[v] for v in hits) != [
            (g.ring.before + t, d, 1) for t in [k, k + 1] if 0 < t < d
        ] or b[0, 0] != (k == 0):
            raise ValueError("not the expected time chain")
        block = 1 << k
        lanes = (full // ((1 << block) + 1)) << block
        for v in hits:
            words[v] ^= lanes
        if b[0, 0]:
            truth ^= lanes
    return words, truth


def failures(g, words, truth, cap):
    dec = Decoder(g)
    if not cap:
        dec.stack.lags = [2 * t for t in dec.stack.travel]
    for row in g.slices:
        dec.push({v: words[v] for v in row.sites if words[v]})
    (p,), pending = dec.finish()
    if pending:
        raise ValueError("live meter returned pending")
    err = p ^ truth
    d = g.ring.distance
    data = err.to_bytes((1 << d) // 8, "little")
    cnt = Counter(i.bit_count() for i in range(1 << d) if data[i // 8] >> (i % 8) & 1)
    return {
        "lags": dec.stack.lags,
        "wrong_by_weight": [cnt[k] for k in range(d + 1)],
        "first_three_wrong": bool(err >> 7 & 1),
        "last_three_wrong": bool(err >> (7 << (d - 3)) & 1),
    }


def test_line(d):
    g = Geometry(d, "live")
    words, truth = patterns(g)
    return {
        "d": d,
        "patterns": 1 << d,
        "uncapped": failures(g, words, truth, False),
        "capped": failures(g, words, truth, True),
    }


if __name__ == "__main__":
    print(
        json.dumps(
            {
                "description": "Live ZZ. Every subset of the d Z preparation flips on one co-moving seam line (d,1). Index zero means no flips. Lags from start of physical merge to activation in each upper layer.",
                "trials": [test_line(d) for d in range(5, 18, 2)],
            },
            indent=2,
        )
    )
