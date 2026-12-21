"""Measure the causal ZZ decision and the three completed moving-head trials."""

import json

import pymatching

from .walk_ca import union
from .walk_inline import pack
from .walk_surgery import Geometry, decode, noisy


def verify_cut(live, full):
    """Verify that the early decoder can consume a literal prefix of the same shot."""
    a, b = live.circuit, full.circuit
    early = [op for op in a if op.name != "QUBIT_COORDS"][:-1]
    late = [op for op in b if op.name != "QUBIT_COORDS"]

    def zz(c):
        return [
            c.num_measurements + v.value
            for op in c
            if op.name == "OBSERVABLE_INCLUDE" and op.gate_args_copy() == [0]
            for v in op.targets_copy()
        ]

    if early != late[: len(early)] or zz(a) != zz(b):
        raise ValueError("not a causal cut")


def verify_signatures(g, c):
    """Independent check of the compiler against the undecomposed noisy circuit."""
    seen = set()
    for error in c.detector_error_model():
        if error.type != "error":
            continue
        vs = []
        mask = 0
        for v in error.targets_copy():
            if v.is_logical_observable_id():
                mask ^= 1 << v.val
            elif v.val in g.pos:
                vs.append(v.val)
        if vs or mask:
            seen.add((tuple(sorted(vs)), mask))
    if seen != set(g.signatures.items()):
        raise ValueError("Stim and physical signatures disagree")


def score(g, matching, x, y):
    pred, pending, promoted = decode(g, pack(x))
    truth = pack(y)
    error = [a ^ b for a, b in zip(pred, truth, strict=True)]
    missed = pack(matching.decode_batch(x) ^ y)
    return (
        {
            "promoted": promoted.bit_count(),
            "pending": pending.bit_count(),
            "wrong_completed": (union(error) & ~pending).bit_count(),
            "failed": (union(error) | pending).bit_count(),
            "by_sign_wrong_completed": [(e & ~pending).bit_count() for e in error],
            "mwpm_any": union(missed).bit_count(),
            "mwpm_by_sign": [e.bit_count() for e in missed],
        },
        error,
        pending,
    )


def matching(c):
    return pymatching.Matching.from_detector_error_model(
        c.detector_error_model(decompose_errors=True)
    )


def trial(d, kind, p, shots, seed):
    g = Geometry(d, kind)
    c = noisy(g.circuit, p)
    verify_signatures(g, c)
    x, y = c.compile_detector_sampler(seed=seed).sample(shots, separate_observables=True)
    results = {}
    if kind == "ZZ":
        live = Geometry(d, "live")
        verify_cut(live, g)
        cc = noisy(live.circuit, p)
        verify_signatures(live, cc)
        results["live"], (early,), _ = score(
            live, matching(cc), x[:, : cc.num_detectors].copy(), y[:, :1]
        )
    results[kind], errors, pending = score(g, matching(c), x, y)
    if kind == "ZZ":
        # Never retroactively change a decision when scoring the output frame.
        results["commit"] = {
            "late_disagreements_completed": ((early ^ errors[0]) & ~pending).bit_count(),
            "early_wrong_late_right_completed": (early & ~errors[0] & ~pending).bit_count(),
            "failed_live_or_output": (early | pending | errors[1] | errors[2]).bit_count(),
        }
    return results


def run(d, p, shots, seed):
    results = {}
    for i, kind in enumerate(("ZZ", "XX", "XZ")):
        results.update(trial(d, kind, p, shots, seed + i))
    return {"distance": d, "p": p, "shots": shots, "seed": seed, "checks": results}


if __name__ == "__main__":
    print(
        json.dumps(
            {
                "experiment": "Active pair over one Ring(d) lap. Preparation, measurement and CX at p, occupied idles p/10. Seed+0,+1,+2 for ZZ,XX,XZ. Live is a cut of ZZ. Per-sign arrays in Stim order. Matching is a separate reference.",
                "runs": [
                    run(d, p, 20000, 7300 + d * 10 + 3 * i)
                    for d in (5, 7, 9)
                    for i, p in enumerate((0.001, 0.0001))
                ],
            },
            indent=2,
        )
    )
