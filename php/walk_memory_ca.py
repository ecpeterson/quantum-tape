"""Exercise the original two-level streaming decoder on complete WAIT laps.

Both CSS orientations and all five patches are decoded on the same sampled
records as walk_memory_compare. The terminal comparison is perfect, so
the CA can drain after a complete W-round circuit. There are no inter-lap
carry predictions or split operations in this diagnostic.
"""

import argparse
import json
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pymatching

from .walk_ca import Schedule, SeamCA, union
from .walk_faults import slab
from .walk_inline import Stream, pack
from .walk_syndrome import _plan

KEY = ("WAIT", False, "T")


class ClearingCA(SeamCA):
    """Forget directional messages immediately before outward drift.

    Otherwise a defect at the first column right of the cut can move
    straight back toward the copy of its own leftward trail, forever.
    Charge and age registers survive. Only stale messages are cleared.
    """

    def push(self, events):
        if self.schedule.splitting(self.t):
            for layer in self.layers:
                layer[1:] = [{}, {}, {}]
        super().push(events)


class Memory:
    def __init__(self, d, g):
        self.d = d
        plan = _plan(d, *KEY)
        W = len(plan.rounds)
        # A pre-merge half-strip models one encoded patch. Its open
        # right lip toggles the sign. Rotate X and reflect the measured
        # direction so this is the top row or the left column.
        self.loc = {}
        self.sector = {}
        self.rounds = [[[] for _ in range(W + 1)] for _ in range(10)]
        coords = [(*q, t) for t, group in enumerate(plan.rounds) for _, _, q in group.labels]
        coords.extend((*q, W) for q in plan.outgoing)
        if len(coords) != g.num_detectors:
            raise ValueError("bad closed memory geometry")
        for u, (x, y, t) in enumerate(coords):
            i, j = ((x - t) % W) // 2, (y - t % 2) // 2
            k, i = divmod(i, d + 1)
            if (i + j) % 2:
                k += 5
                i, j = j, i
            self.loc[u] = (d - i, j, t)
            self.sector[u] = k
            self.rounds[k][t].append(u)
        self.neighbors = defaultdict(set)
        self.boundary = {}
        for u, v, e in g.edges():
            i, j, t = self.loc[u]
            k = self.sector[u]
            bits = e["fault_ids"]
            if v is None:
                if i not in (1, d - 1) or bits != ({k} if i == d - 1 else set()):
                    raise ValueError("wrong memory boundary label")
                self.boundary[u] = int(bool(bits))
            else:
                if self.sector[v] != k or bits:
                    raise ValueError("non-CSS edge in memory")
                self.neighbors[u].add(v)
                self.neighbors[v].add(u)
        self.near, self.second = {}, {}
        for v, adj in self.neighbors.items():
            self.near[v] = adj.union(*(self.neighbors[u] for u in adj)) - {v}
            marks = {self.boundary[u] for u in adj if u in self.boundary}
            if len(marks) == 1:
                self.second[v] = marks.pop()

    def run(self, hits, radius, drain, clear=False, *, schedule=Schedule(), stream_type=Stream):
        guesses = []
        leftover = 0
        for group in self.rounds:
            w = SimpleNamespace(
                ring=SimpleNamespace(distance=self.d),
                rounds=group,
                neighbors=self.neighbors,
                boundary=self.boundary,
                loc=self.loc,
                near=self.near,
                second=self.second,
            )
            stream = stream_type(w, radius=radius)
            # No surgery in a WAIT. No levels join, and the top level
            # continues as a memory during the zero-input cleanout.
            ca = stream.ca = (ClearingCA if clear else SeamCA)(
                self.d, len(group) + drain, schedule
            )
            for cols in group:
                stream.push({v: hits[v] for v in cols})
            for _ in range(radius):
                stream.push({})
            for _ in range(drain):
                # With no more input, messages alone cannot create charges.
                if not any(layer[0] for layer in ca.layers):
                    break
                ca.push({})
            for layer in ca.layers:
                leftover |= union(m for v in layer[0].values() for m in v.values())
            guesses.append(stream.flips ^ ca.sign)
        return guesses, leftover


def benchmark(d, p, shots=10000, seed=502):
    c = slab(d, KEY, p, p / 10)
    pm = pymatching.Matching.from_detector_error_model(
        c.detector_error_model(decompose_errors=True)
    )
    sampler = c.compile_detector_sampler(seed=seed)
    fixture = Memory(d, pm)
    drain = 10 * (d + 3)
    counts = {
        k: dict(wrong=0, residual=0, only_local_wrong=0, only_matching_wrong=0)
        for k in ("ca", "filtered", "cleared")
    }
    total = 0
    for start in range(0, shots, 2048):
        # Preserve exactly the sample batching of walk_memory_compare.
        blocks = [
            sampler.sample(min(128, shots - i), separate_observables=True)
            for i in range(start, min(start + 2048, shots), 128)
        ]
        events, answers = map(np.concatenate, zip(*blocks))
        truth = pack(answers)

        def wrong(guess):
            return union(x ^ y for x, y in zip(guess, truth, strict=True))

        base = wrong(pack(pm.decode_batch(events)))
        total += base.bit_count()
        hits = pack(events)
        for name, radius in (("ca", 0), ("filtered", 4), ("cleared", 4)):
            guess, flag = fixture.run(hits, radius, drain, clear=name == "cleared")
            bad = wrong(guess)
            row = counts[name]
            row["wrong"] += (bad & ~flag).bit_count()
            row["residual"] += flag.bit_count()
            row["only_local_wrong"] += (bad & ~base & ~flag).bit_count()
            row["only_matching_wrong"] += (base & ~bad & ~flag).bit_count()
    return dict(d=d, p=p, shots=shots, seed=seed, drain=drain, matching=total, counts=counts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--shots", type=int, default=10000)
    parser.add_argument("--save", type=Path)
    args = parser.parse_args()
    rows = []
    for d, p in [(7, 0.001), (5, 0.001), (5, 0.0001), (7, 0.0001)]:
        rows.append(benchmark(d, p, args.shots))
        print(rows[-1], flush=True)
        if args.save:
            args.save.write_text(json.dumps(rows, indent=2) + "\n")
