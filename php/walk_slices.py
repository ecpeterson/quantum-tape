"""Control the slice count and singleton treatment on fixed walking records.

    python -m php.walk_slices --save docs/walk-slices.json
    python -m php.walk_slices --numerical --save docs/walk-slices-numerical.json

Default comparisons isolate depth with our original clock phase and
Algorithm 5 priority. A separate five-slice run switches to the phase
and priority of the authors' phenomenological/surface_ca.py. The moving,
rotated code and circuit noise still differ from their Figure 16.
"""

import argparse
import json
from pathlib import Path

import numpy as np
import pymatching

from .walk_ca import Schedule, union
from .walk_faults import slab
from .walk_inline import Stream, pack
from .walk_memory_ca import KEY, Memory


class DeferSingles(Stream):
    """Keep the existing small-component rules but skip singleton absorption."""

    def _terminate(self, v, bits, boundary):
        return bits


def depth(k, numerical=False):
    # During memory the last slice ignores its timer.
    return Schedule(
        timers=tuple(2 << j for j in range(k)), split_phase=int(numerical), prefer_young=numerical
    )


def variants(numerical=False):
    for k in (5,) if numerical else (2, 5):
        for name, radius, cls in (
            ("bare", 0, Stream),
            ("filtered", 4, Stream),
            ("defer_singles", 4, DeferSingles),
        ):
            yield f"{name}_{k}", dict(radius=radius, schedule=depth(k, numerical), stream_type=cls)


def compare(d, p, shots=10000, seed=502, numerical=False):
    c = slab(d, KEY, p, p / 10)
    graph = pymatching.Matching.from_detector_error_model(
        c.detector_error_model(decompose_errors=True)
    )
    fixture = Memory(d, graph)
    sampler = c.compile_detector_sampler(seed=seed)
    # Common deadline for both stacks, equal to the authors' five-slice
    # numerical cleanout. Preserve the 128-shot sampler calls of the baseline.
    drain = 30 + 30 * d
    counts = {name: dict(wrong=0, residual=0, failed=0) for name, _ in variants(numerical)}
    matching = 0
    for start in range(0, shots, 4096):
        end = min(start + 4096, shots)
        blocks = [
            sampler.sample(min(128, end - i), separate_observables=True)
            for i in range(start, end, 128)
        ]
        events, answers = map(np.concatenate, zip(*blocks))
        del blocks
        truth = pack(answers)
        matching += int((graph.decode_batch(events) != answers).any(axis=1).sum())
        hits = pack(events)
        del events
        for name, args in variants(numerical):
            guess, flag = fixture.run(hits, drain=drain, **args)
            wrong = union(a ^ b for a, b in zip(guess, truth, strict=True))
            row = counts[name]
            row["wrong"] += (wrong & ~flag).bit_count()
            row["residual"] += flag.bit_count()
            row["failed"] += (wrong | flag).bit_count()
    return dict(
        d=d,
        p=p,
        shots=shots,
        seed=seed,
        drain=drain,
        matching=matching,
        counts=counts,
        numerical=numerical,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--shots", type=int, default=10000)
    parser.add_argument("--save", type=Path)
    parser.add_argument("--numerical", action="store_true")
    args = parser.parse_args()
    rows = []
    for d, p in ((7, 0.001), (5, 0.001), (7, 0.0001), (5, 0.0001)):
        rows.append(compare(d, p, args.shots, numerical=args.numerical))
        print(rows[-1], flush=True)
    if args.save:
        args.save.write_text(json.dumps(rows, indent=2) + "\n")
