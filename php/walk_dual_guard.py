"""Paired ablation of the two-edge decision in closed walking memory.

    python -m php.walk_dual_guard > docs/walk-dual-guard.json

Each sample covers all five slots and both axes. The endpoint probe is
visible only in this memory diagnostic. Adaptive runs must stitch physical
rows instead and account for the shorter upper-layer processing window.
"""

import json
from collections import Counter
from dataclasses import replace

import numpy as np
import pymatching

from .walk_dual import DualMachine, Join, Rolling, _packed, _unpack
from .walk_faults import slab

KEY = ("WAIT", False, "T")


class Guard(Rolling):
    """Reserve newer unit pairs before consuming any two-link partner.

    Waiting one extra tick makes the newer candidate's full unit
    neighborhood visible on CSS memory. A Y-source link may span two
    ticks, in which case only the already visible neighbors are used.
    """

    guard_double = True

    def __init__(self, g, stats, delay=2, promote=False):
        super().__init__(g, stats)
        if not 2 <= delay <= g.d:
            raise ValueError("front delay outside retirement window")
        self.front_delay = delay
        self.promote_second = promote


class Guarded(Guard):
    def __init__(self, g, stats):
        super().__init__(g, stats, delay=3, promote=True)


class GuardedMachine(DualMachine):
    rolling = Guarded
    decoder_name = "dual-guard"


def closed(d):
    """Use the terminal perfect syndrome from the noisy slab once."""
    g = Join(d, KEY, ...)
    s = g.a
    g.n = g.end = len(s.pos)
    g.pos, g.near, g.bound = s.pos, s.near, s.bound
    g.a = replace(s, cuts=s.cuts + [g.end], outgoing=())
    g.cuts = g.a.cuts + [g.end] * d
    return g


def compare(d, shots=4096, seed=22437, p=0.001):
    g = closed(d)
    c = slab(d, KEY, p, p / 10)
    events, truth = c.compile_detector_sampler(seed=seed).sample(shots, separate_observables=True)
    matching = pymatching.Matching.from_detector_error_model(
        c.detector_error_model(decompose_errors=True)
    )
    wrong_m = (matching.decode_batch(events) != truth).any(axis=1)
    hits = _packed(events)
    rows = {}
    wrong_base = None
    for name, line in [
        ("rolling", Rolling(g, Counter())),
        ("guard", Guard(g, Counter())),
        ("guard_delay", Guard(g, Counter(), delay=3)),
        ("guard_delay_promote", Guard(g, Counter(), delay=3, promote=True)),
    ]:
        pred = _unpack(line.advance(hits), shots)[:, :10]
        if line.q or line.hints or line.up:
            raise ValueError("leftover state")
        err = (pred != truth).any(axis=1)
        if wrong_base is None:
            wrong_base = err
        rows[name] = dict(
            wrong=int(err.sum()),
            recovered=int((wrong_base & ~err).sum()),
            introduced=int((err & ~wrong_base).sum()),
            also_wrong_matching=int((wrong_m & err).sum()),
            **line.stats,
        )
    return dict(
        d=d, shots=shots, p=p, idle=p / 10, seed=seed, matching_wrong=int(wrong_m.sum()), rows=rows
    )


def triple():
    """Three allowed faults leave a distance-two offer beside an intact unit pair."""
    import stim

    faults = {33: ("CX", 731, 788), 42: ("MX", 619), 47: ("CX", 340, 284)}
    quiet = slab(7, KEY, 0, 0)

    def inject(path):
        noisy = stim.Circuit()
        applied = []
        tick = 0
        for op in quiet:
            tick += op.name == "TICK"
            if tick in path and op.name == faults[tick][0]:
                targets = [q.value for q in op.targets_copy()]
                _, *sites = faults[tick]
                if tuple(sites) not in zip(*[targets[i :: len(sites)] for i in range(len(sites))]):
                    raise ValueError("witness no longer addresses an allowed fault")
                applied.append(tick)
                if op.name == "MX":
                    noisy.append("Z_ERROR", [sites[-1]], 1)
                else:
                    noisy.append(op)
                    noisy.append("Z_ERROR", [sites[-1]], 1)
                    continue
            noisy.append(op)
        if applied != sorted(path):
            raise ValueError("missing fault")
        return noisy.compile_detector_sampler(seed=88).sample(1, separate_observables=True)

    hits, signs = inject(faults)
    g = closed(7)

    def mask(row):
        return int(row[0] @ (1 << np.arange(row.shape[1])))

    pm = pymatching.Matching.from_detector_error_model(
        slab(7, KEY, 0.001, 0.0001).detector_error_model(decompose_errors=True)
    )
    result = {
        "d": 7,
        "faults": [],
        "hits": hits[0].nonzero()[0].tolist(),
        "truth": mask(signs),
        "matching": mask(pm.decode_batch(hits)),
    }
    for t, (op, *sites) in faults.items():
        part, s = inject([t])
        result["faults"].append(
            dict(
                tick=t,
                gate=op,
                sites=sites,
                channel="readout flip" if op == "MX" else "Z on target",
                hits=part[0].nonzero()[0].tolist(),
                truth=mask(s),
            )
        )
    for name, line in [
        ("rolling", Rolling(g, Counter())),
        ("guard", Guard(g, Counter())),
        ("guard_delay_promote", Guarded(g, Counter())),
    ]:
        result[name] = sum(b << i for i, b in enumerate(line.advance(_packed(hits))))
    return result


def factory():
    from .walk_noisy import attempt

    line = GuardedMachine(7, 0.001, 0.0001, 15701)
    result = attempt(line, 500, 15701, raw_p=0.001)
    stats = result["resources"]
    if (
        line.live
        or stats["hits"] != result["events"]
        or stats["promotions"] != 2 * stats["wave_pairs"] + stats["wave_exits"]
    ):
        raise ValueError("unaccounted decoder state")
    return result


if __name__ == "__main__":
    print(
        json.dumps(
            dict(
                scope="Memory rows each use a closed WAIT lap. Five slots, both logical signs, ideal initial and final probes. Any wrong logical sign fails the shot. Recovered and introduced refer to rolling on the same shot. Factory uses independent adaptive paths after branch changes.",
                trials=[compare(d) for d in (5, 7)],
                factory=factory(),
                triple=triple(),
            ),
            indent=2,
        )
    )
