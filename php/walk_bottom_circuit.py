"""Exhaust physical single faults and two distinct failures of circuit locations.

    python -m php.walk_bottom_circuit --save docs/walk-bottom-circuit.json

One Z-check sector and one logical sign, as in the d-round circuit bridge.
A depolarizing location can give one of 3 or 15 nonidentity Paulis. Collapse
equal signatures before decoding but retain their multiplicities and rates.
Include physical errors which are silent in this sector.
"""

import argparse
import json
import math
from collections import Counter
from pathlib import Path

import numpy as np

from .walk_lake_path import physical
from .walk_stream_fast import decode

OUTCOMES = {"M": 1, "MX": 1, "X_ERROR": 1, "Z_ERROR": 1, "DEPOLARIZE1": 3, "DEPOLARIZE2": 15}


def locations(circuit):
    """Associate each circuit location to a rate and a histogram of signatures.

    Each key is (instruction offset, target range start), so different
    simultaneous gates in the same Stim instruction have separate entries.
    This circuit has no repeat loops. Signature 0 is the empty projection.
    """
    rates, hist = {}, {}
    for i, op in enumerate(circuit):
        if op.name in ("DETECTOR", "OBSERVABLE_INCLUDE") or not op.gate_args_copy():
            continue
        (rate,) = op.gate_args_copy()
        for j in range(0, len(op.targets_copy()), 2 if op.name == "DEPOLARIZE2" else 1):
            rates[i, j] = rate
            hist[i, j] = Counter({0: OUTCOMES[op.name]})

    ids = {((), False): 0}
    for error in circuit.explain_detector_error_model_errors():
        terms = [x.dem_target for x in error.dem_error_terms]
        hits = tuple(sorted(x.val for x in terms if x.is_relative_detector_id()))
        flip = any(x.is_logical_observable_id() for x in terms)
        sig = ids.setdefault((hits, flip), len(ids))
        for loc in error.circuit_error_locations:
            (frame,) = loc.stack_frames
            key = frame.instruction_offset, loc.instruction_targets.target_range_start
            bucket = hist[key]
            bucket[0] -= 1
            if bucket[0] < 0:
                raise ValueError("More physical explanations than Pauli outcomes")
            bucket[sig] += 1
    return list(ids), [(rates[k], +h) for k, h in hist.items()]


def weights(n, gates, p):
    """Return multiplicities, exact probability masses and leading coefficients.

    Divide by the no-fault probability at each selected gate. The product
    of all no-fault probabilities is restored after combining the gates.
    Pair only distinct locations, even when both project to the same word.
    """
    base = math.prod(1 - q for q, h in gates)
    singles = np.zeros((n, 3))
    same = np.zeros((n, n, 3))
    for q, h in gates:
        total = h.total()
        factor = np.array((1, q / ((1 - q) * total), q / (p * total)))
        for i, u in h.items():
            singles[i] += u * factor
            for j, v in h.items():
                same[i, j] += u * v * factor**2
    a, b = np.triu_indices(n)
    pairs = singles[a] * singles[b] - same[a, b]
    pairs[a == b] *= 0.5
    mask = pairs[:, 0] > 0
    pairs = pairs[mask]
    singles[:, 1] *= base
    pairs[:, 1] *= base
    return singles, pairs, a[mask], b[mask]


def kind(sig, shape):
    hits, flip = sig
    if not hits:
        if flip:
            raise ValueError("Undetectable single fault")
        return "silent"
    if len(hits) == 1:
        return "boundary"
    if len(hits) != 2 or flip:
        raise ValueError("Not a graphlike sector")
    t, x, y = np.unravel_index(hits, shape)
    return "".join(c for c, a in zip("xyt", (x, y, t)) if a[0] != a[1])


def summary(mask, weight, distinct):
    return dict(
        signatures=int(mask.sum()),
        distinct_nonempty=int((mask & distinct).sum()),
        outcomes=int(weight[mask, 0].sum()),
        mass=float(weight[mask, 1].sum()),
        coefficient=float(weight[mask, 2].sum()),
    )


def audit(stage, rules, threads=1, d=7, p=0.001):
    exp = physical(d, p, stage)
    signatures, gates = locations(exp.circuit)
    n = len(signatures)
    phi = np.zeros((n, *exp.shape), bool)
    obs = np.zeros(n, bool)
    for i, (hits, flip) in enumerate(signatures):
        phi[i].flat[list(hits)] = True
        obs[i] = flip
    kinds = [kind(s, exp.shape) for s in signatures]
    single, pair, a, b = weights(n, gates, p)
    distinct = (a > 0) & (a != b)
    result = dict(
        locations=len(gates),
        nonempty_signatures=n - 1,
        silent_outcomes=int(single[0, 0]),
        singles=summary(np.ones(n, bool), single, np.arange(n) > 0),
        pairs=summary(np.ones(len(a), bool), pair, distinct),
        rules={},
    )
    previous = {}
    for name in rules:
        extra = dict(bottom=name)
        if name == "spacetime":
            extra["gait"] = "static" if stage == "static_idle" else "walk"

        def failures(data, truth):
            if name == "matching":
                guess = exp.graph.decode_batch(data.reshape(len(data), -1))[:, 0]
                flag = np.zeros_like(guess, dtype=bool)
            else:
                guess, flag = decode(data, threads=threads, **extra)
            return ((guess != truth) & ~flag), flag

        bad, flag = failures(phi, obs)
        wrong, pending = (np.empty(len(a), bool) for _ in range(2))
        for start in range(0, len(a), 8192):
            s = slice(start, start + 8192)
            wrong[s], pending[s] = failures(phi[a[s]] ^ phi[b[s]], obs[a[s]] ^ obs[b[s]])
        row = dict(
            single_wrong=summary(bad, single, np.arange(n) > 0),
            single_unfinished=summary(flag, single, np.arange(n) > 0),
            pair_wrong=summary(wrong, pair, distinct),
            pair_unfinished=summary(pending, pair, distinct),
            pair_failed=summary(wrong | pending, pair, distinct),
        )
        for key, mask in (("wrong", wrong), ("unfinished", pending)):
            row[key + "_pair_kinds"] = Counter(
                "+".join(sorted((kinds[a[i]], kinds[b[i]]))) for i in np.flatnonzero(mask)
            )
        # Evaluate changes on exactly the same event words. A smaller net
        # count can hide many records that previously succeeded.
        failed = wrong | pending
        row["changes"] = {
            old: dict(
                repaired=summary(before & ~failed, pair, distinct),
                introduced=summary(failed & ~before, pair, distinct),
            )
            for old, before in previous.items()
            if name != "matching"
        }
        previous[name] = failed
        result["rules"][name] = row
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--distance", type=int, choices=(5, 7, 9), default=7)
    ap.add_argument("--threads", type=int, default=2)
    ap.add_argument(
        "--rules",
        nargs="+",
        default=["lake", "axes", "rotated", "reports", "spacetime", "matching"],
    )
    ap.add_argument("--save", type=Path)
    args = ap.parse_args()
    out = dict(
        d=args.distance,
        rounds=args.distance,
        p=0.001,
        idle=0.0001,
        conventions={
            "signatures": "One compressed signature or unordered pair of signatures, including silent and identical signatures where realizable.",
            "distinct_nonempty": "Signature count excluding silent signatures and repeated-signature pairs.",
            "outcomes": "Physical error outcomes at one location or two distinct locations, including all nonidentity Pauli alternatives.",
            "mass": "Unconditional probability of these outcomes and no other faults at the specified p.",
            "coefficient": "Leading factor of p for singles or p^2 for pairs with idle rate p/10.",
            "pair_kinds": "Counts by signature pair, letters denote detector coordinates that differ.",
        },
    )
    for stage in ("static_idle", "idle"):
        out[stage] = audit(stage, args.rules, args.threads, d=args.distance)
    text = json.dumps(out, indent=2) + "\n"
    if args.save:
        args.save.write_text(text)
    else:
        print(text, end="")


if __name__ == "__main__":
    main()
