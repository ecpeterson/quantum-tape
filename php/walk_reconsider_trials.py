"""Paired walking ablations and adaptive factory tests for delayed decisions."""

import argparse
import json
from collections import Counter

import numpy as np
import pymatching

from .walk_dual import Join
from .walk_dual_witness import WAIT, _projection
from .walk_noisy import attempt
from .walk_reconsider import Reconsider


def memory(d=7, shots=25000):
    """Match the exact sampling order and channel seeds in walk_dual_witness."""
    g = Join(d, WAIT, WAIT)
    engines = {}
    variants = [
        ("one", {}),
        ("unweighted", dict(weighted=False)),
        ("short", dict(radius=2)),
        ("no_exchange", dict(refine=0)),
        ("no_messages", dict(steps=0, refine=0)),
    ]
    variants += [(f"group_{k}", dict(stride=k)) for k in range(2, d + 2)]
    results = []
    for bit in (0, 5):
        dem, ids, _ = _projection(g, bit)
        seed = 10000 * d + bit
        sampler = dem.compile_sampler(seed=seed)
        matcher = pymatching.Matching.from_detector_error_model(dem)
        failures = Counter()
        fixes = Counter()
        losses = Counter()
        for start in range(0, shots, 10000):
            count = min(10000, shots - start)
            ds, obs, _ = sampler.sample(count, return_errors=True, bit_packed=True)
            wrong = matcher.decode_batch(ds, bit_packed_shots=True)[:, 0] != obs[:, 0]
            failures["matching"] += int(wrong.sum())
            rows, cols = np.unpackbits(ds, axis=1, count=len(ids), bitorder="little").nonzero()
            offsets = np.zeros(count + 1, np.int32)
            offsets[1:] = np.cumsum(np.bincount(rows, minlength=count))
            hits = np.asarray(ids, np.int32)[cols]
            kept = np.empty(len(hits) + count, np.int32)
            for key, opts in variants:
                variant = (opts.get("radius", 3), opts.get("weighted", True))
                if variant not in engines:
                    engines[variant] = Reconsider(d, 0.001, 0.0001, 0, **opts)
                e = engines[variant]
                table = e.make_decoder(WAIT, WAIT)
                answer = np.zeros((count, 5), np.uint64)
                table.fn.slide(
                    table.ptr,
                    count,
                    offsets.ctypes.data,
                    hits.ctypes.data,
                    opts.get("steps", 8),
                    3,
                    opts.get("refine", 2),
                    answer.ctypes.data,
                    e.service.ctypes.data,
                    kept.ctypes.data,
                    table.cuts.ctypes.data,
                    table.nt,
                    d,
                    opts.get("stride", 1),
                )
                if kept[offsets[:-1] + np.arange(count)].any():
                    raise ValueError("unconsumed quiet tail")
                error = ((answer[:, 0] >> bit) & 1) != obs[:, 0]
                failures[key] += int(error.sum())
                if key == "one":
                    base = error
                fixes[key] += int((base & ~error).sum())
                losses[key] += int((~base & error).sum())
        results.append(
            dict(
                d=d,
                bit=bit,
                seed=seed,
                shots=shots,
                failures=failures,
                fixed_vs_one=fixes,
                added_vs_one=losses,
            )
        )
    return results


def factory():
    for d, n in [(5, 1000), (7, 500)]:
        for p in [0.0001, 0.001]:
            seed = 15000 + 100 * d + int(p == 0.001)
            configs = [{}]
            if d == 7 and p == 0.001:
                configs.extend([dict(ports=16), dict(stride=5)])
            for opts in configs:
                e = Reconsider(d, p, p / 10, seed, **opts)
                row = attempt(e, n, seed, 0.001)
                if e.live or row["resources"]["hits"] != row["events"]:
                    raise ValueError("hit conservation")
                yield row


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("memory", "factory"))
    opts = parser.parse_args()
    report = memory(5) + memory(7) if opts.mode == "memory" else list(factory())
    print(json.dumps(report, indent=2))
