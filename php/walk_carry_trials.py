"""Continuous surgery. Every noisy shot includes all partner changes."""

import json

from .walk_ca import union
from .walk_carry import Carry, CarryGeometry, replay
from .walk_carry_meter import read
from .walk_inline import pack
from .walk_sequence import single_station
from .walk_surgery import noisy
from .walk_surgery_meter import hidden_inputs
from .walk_surgery_trials import matching


def trial(g, p, shots, seed):
    model = noisy(g.circuit, p)
    if g.trial == "ZZ":
        records = hidden_inputs(g, p).compile_sampler(seed=seed).sample(shots)
        m = g.circuit.num_measurements
        bits, labels = records[:, :m].copy(), records[:, m:].copy()
        x, raw = g.circuit.compile_m2d_converter().convert(
            measurements=bits, separate_observables=True
        )
        reference = pack(labels)
        ideal = [reference[i] ^ reference[i + 1] for i in g.ring.pairs] + reference
        received = pack(raw)
        truth = [a ^ b for a, b in zip(ideal, received, strict=True)]
        result, waiting = read(g, pack(bits))
    else:
        x, y = model.compile_detector_sampler(seed=seed).sample(shots, separate_observables=True)
        truth = pack(y)
    pred, pending, promoted = replay(g, pack(x), reuse=False)
    if g.trial == "ZZ" and (
        pending != waiting or result != [a ^ b for a, b in zip(received, pred, strict=True)]
    ):
        raise ValueError("raw register bank disagrees with full-history audit")
    errors = [a ^ b for a, b in zip(truth, pred, strict=True)]
    missed = [a ^ b for a, b in zip(truth, pack(matching(model).decode_batch(x)), strict=True)]
    out = {
        "seed": seed,
        "promoted": promoted.bit_count(),
        "pending": pending.bit_count(),
        "failed": (pending | union(errors)).bit_count(),
        "completed_wrong_by_sign": [(e & ~pending).bit_count() for e in errors],
        "matching_failed": union(missed).bit_count(),
    }
    if g.trial == "ZZ":
        n = len(g.ring.pairs)
        out["wrong_commits"] = [e.bit_count() for e in errors[:n]]
        out["any_wrong_commit"] = union(errors[:n]).bit_count()
        out["ab_disagree"] = (errors[0] ^ errors[2]).bit_count()
        out["oracle_mismatches"] = 0
    return out


def suite(shots=10000):
    for d in [5, 7]:
        for k, (name, gap) in enumerate(
            [("pitch", None), ("immediate", 0), ("fixed", single_station(d))]
        ):
            tests = []
            for j, p in enumerate([0.001, 0.0001]):
                row = {"p": p, "shots": shots}
                for i, kind in enumerate(["ZZ", "XX", "XZ"]):
                    if kind != "ZZ" and (k or j):
                        continue
                    g = CarryGeometry(d, trial=kind, gap=gap)
                    row[kind] = trial(g, p, shots, 100 * d + 10 * k + 3 * j + i)
                tests.append(row)
            dev = Carry(CarryGeometry(d, gap=gap))
            yield {
                "d": d,
                "schedule": name,
                "steps": g.ring.steps,
                "starts": g.ring.starts,
                "bridge_x": g.ring.bridge_x,
                "commit_after": list(dev.deadline),
                "registers": dev.offset,
                "tests": tests,
            }


if __name__ == "__main__":
    print(json.dumps(list(suite()), indent=2))
