"""Replay fixed WAIT shots and score nested subsets of the ten signs."""

import argparse
import json
from pathlib import Path

import numpy as np
import pymatching

from .walk_faults import slab
from .walk_lake import interval
from .walk_memory_ca import KEY, Memory
from .walk_stream_fast import decode

SUBSETS = {
    "z0": [0],
    "x0": [5],
    "pair": [0, 5],
    "z": list(range(5)),
    "x": list(range(5, 10)),
    "all": list(range(10)),
}


def reindex(d, graph):
    mem = Memory(d, graph)
    shape = (10, len(mem.rounds[0]), d - 1, (d + 1) // 2)
    order = np.full(shape, -1, dtype=np.intp)
    for v, (i, j, t) in mem.loc.items():
        order[mem.sector[v], t, i - 1, j // 2] = v
    if order.size != graph.num_detectors or (order < 0).any():
        raise ValueError("missing or repeated detector in sector projection")
    return order.flatten()


def replay(d, p, shots, seed, threads):
    circuit = slab(d, KEY, p, p / 10)
    graph = pymatching.Matching.from_detector_error_model(
        circuit.detector_error_model(decompose_errors=True)
    )
    order = reindex(d, graph)
    sample = circuit.compile_detector_sampler(seed=seed)
    rounds = 14 * (d + 1)
    records = []
    for i in range(0, shots, 128):
        n = min(128, shots - i)
        events, obs = sample.sample(n, separate_observables=True)
        phi = events[:, order].reshape(10 * n, rounds + 1, d - 1, (d + 1) // 2)
        pred, flag = decode(phi, threads=threads)
        # Reversing only the row order leaves the two logical boundaries
        # untouched. The X and Z arrays have opposite checkerboard parity.
        rev, rem = decode(phi[..., ::-1], threads=threads)
        records.append(
            (
                pred.reshape(n, 10) != obs,
                flag.reshape(n, 10),
                rev.reshape(n, 10) != obs,
                rem.reshape(n, 10),
                graph.decode_batch(events) != obs,
            )
        )
    mismatch, pending, rev, rem, mw = map(np.concatenate, zip(*records))
    scores = score(mismatch, pending, mw)
    controls = {}
    for key in ("z", "x", "all"):
        mask = np.isin(np.arange(10), SUBSETS[key])
        controls[key] = score(np.where(mask, rev, mismatch), np.where(mask, rem, pending), mw)
    return dict(d=d, p=p, shots=shots, seed=seed, rounds=rounds, scores=scores, reverse_y=controls)


def score(mismatch, pending, mw):
    shots = len(pending)
    scores = {}
    for key, cols in SUBSETS.items():
        f = pending[:, cols].any(1)
        wrong = mismatch[:, cols].any(1) & ~f
        failed = int((wrong | f).sum())
        scores[key] = dict(
            wrong=int(wrong.sum()),
            residual=int(f.sum()),
            failed=failed,
            matching=int(mw[:, cols].any(1).sum()),
            ci=interval(failed, shots),
        )
    return scores


def main():
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("--threads", type=int, default=2)
    a.add_argument("--reference", type=Path, default=Path("docs/walk-slices-numerical.json"))
    a.add_argument("--save", type=Path, default=Path("docs/walk-lake-wait.json"))
    args = a.parse_args()
    results = []
    for row in json.loads(args.reference.read_text()):
        actual = replay(row["d"], row["p"], row["shots"], row["seed"], args.threads)
        summary = actual["scores"]["all"]
        target = dict(row["counts"]["bare_5"], matching=row["matching"])
        if any(summary[k] != v for k, v in target.items()):
            raise AssertionError((summary, target))
        print(
            actual["d"],
            actual["p"],
            {k: v["failed"] for k, v in actual["scores"].items()},
            flush=True,
        )
        results.append(actual)
    args.save.write_text(json.dumps(results, indent=2) + "\n")


if __name__ == "__main__":
    main()
