"""Distance sweep, simultaneous-operation controls and circuit witnesses.

python -m php.walk_lake_distance > docs/walk-lake-distance.json
"""

import json
from collections import Counter
from itertools import combinations

import numpy as np
import stim

from .walk_lake_combined import combined
from .walk_lake_disjoint import memory, staggered_hits, switches
from .walk_lake_overlap import (
    batch,
    compile_schedule,
    rotated_schedule,
    settling_schedule,
)
from .walk_lake_overlap_trials import (
    boundaries,
    consecutive,
    measure,
    singles,
    strings,
)
from .walk_lake_real import audit, certify, witness
from .walk_lake_spaced import circuit


def scan(g, s):
    rows, failures = [], []
    total = Counter()
    for t in boundaries(s):
        cases = list(strings(g, s, t).values())
        counts = Counter()
        for phase in range(s.period):
            stats, wrong, rejected, pending = measure(s, cases, phase)
            counts.update(stats)
            bits = wrong | rejected | pending
            while bits:
                bit = bits & -bits
                hits, mask = cases[bit.bit_length() - 1]
                kind = (
                    "reject"
                    if bit & rejected
                    else "pending"
                    if bit & pending
                    else "wrong"
                )
                failures.append((t, phase, kind, hits, mask))
                bits ^= bit
        total.update(counts)
        rows.append([t, counts])
    return {"rows": rows, "total": total}, failures


def baseline(rows):
    return [
        {
            "switch": t,
            "signatures": r["trials"] // 10,
            "wrong": r["wrong_finished"],
            "rejected": r["rejected"],
            "pending": r["charges"] + r["messages"],
        }
        for t, r in rows
    ]


def models(base):
    geo = base.geom
    return {
        "original": base,
        "settling": settling_schedule(geo),
        "unrestricted_messages": rotated_schedule(geo, fresh=False),
        "pair_first": rotated_schedule(geo, fresh=False, pair_first=True),
        "candidate": rotated_schedule(geo),
    }


def sample(d, p, seed):
    noisy = circuit(d, p=p, idle=p / 10)
    det, obs = noisy.compile_detector_sampler(seed=seed).sample(
        1024, separate_observables=True
    )
    return [
        (tuple(map(int, np.nonzero(v)[0])), sum(1 << int(j) for j in np.nonzero(m)[0]))
        for v, m in zip(det, obs, strict=True)
    ]


def noise(d, schedules):
    rows = []
    for p, seed in ((0.0001, 1001), (0.001, 1001), (0.0001, 74021)):
        shots = sample(d, p, seed)
        row = {
            "p": p,
            "idle": p / 10,
            "seed": seed,
            "hits": sum(len(h) for h, _ in shots),
        }
        for name, s in schedules.items():
            if seed == 1001 or name == "candidate":
                row[name] = measure(s, shots)[0]
        rows.append(row)
    return rows


def combine(edges):
    hits, mask = set(), 0
    for h, m in edges:
        hits.symmetric_difference_update(h)
        mask ^= m
    return tuple(sorted(hits)), mask


# Independent replays of reduced noisy shots, indexed from zero. These
# signatures are test inputs only. The decoder never sees the labels.
TRIPLES = {
    7: [
        (1001, 513, (((51905, 52145), 0), ((51912, 52157), 0), ((52147, 52389), 0))),
        (74021, 358, (((49598,), 2), ((49859, 49866), 0), ((49875,), 0))),
    ],
    9: [
        (1001, 782, (((96112, 96674), 0), ((96660,), 0), ((96694, 97276), 0))),
        (74021, 72, (((26851,), 16), ((30772, 31264), 0), ((28803, 29302), 0))),
    ],
}
PAIRS = [
    (((3665, 3674), 0), ((3688,), 0)),
    (((42422, 42703), 0), ((42745,), 0)),
    (((89281, 89521), 0), ((88568,), 0)),
]


def witnesses(s, c):
    d = s.geom.d
    triples = TRIPLES.get(d, [])
    pairs = PAIRS if d == 7 else []
    physical = certify(c, [edges for _, _, edges in triples] + pairs)
    if not all(physical):
        raise ValueError("missing simultaneous physical channels")
    results = []
    for i, (seed, index, edges) in enumerate(triples):
        raw = sample(d, 0.0001, seed)[index]
        pattern = combine(edges)
        proper = [combine(part) for n in (1, 2) for part in combinations(edges, n)]
        results.append(
            dict(
                seed=seed,
                index=index,
                **physical[i],
                present=set(pattern[0]) <= set(raw[0]),
                shot_failed=measure(s, [raw])[0]["failed"],
                remainder_failed=measure(s, [combine([raw, pattern])])[0]["failed"],
                subset_failures_by_phase=[
                    measure(s, proper, p)[0]["failed"] for p in range(s.period)
                ],
                wrong_finished_by_phase=[
                    measure(s, [pattern], p)[0]["wrong_finished"]
                    for p in range(s.period)
                ],
            )
        )
    return {"pairs": physical[len(triples) :], "triples": results}


def totals(rows):
    stats = Counter()
    for row in rows:
        stats.update(row)
    return stats


def translated(g, base, c):
    """Replay two fixed comoving patterns at the first XX join."""
    geom = base.geom
    t = geom.contacts[0].start
    pitch = geom.d + 1
    index = {q: v for v, q in enumerate(g.pos) if t - 2 <= q[0] <= t + 1}
    result = []
    candidate = rotated_schedule(geom)
    for name, dt, u, offset in (("center", -1, 5, 9), ("outer", -2, 1, 1)):
        h = (index[t + dt, pitch + 2, u], index[t + dt + 2, pitch, 3])
        mask = 576
        proof = witness(g, c, h, mask)
        if not proof:
            raise ValueError("missing intact witness")
        phase = (offset - t) % base.period
        _, ca = batch(base, [(h, mask)], phase)
        result.append(
            dict(
                name=name,
                hits=h,
                phase=phase,
                truth=mask,
                **proof,
                prediction=sum(bits << i for i, bits in enumerate(ca.output)),
                rejected=bool(ca.rejected),
                pending=any(ca.residual()),
                candidate_failures=sum(
                    measure(candidate, [(h, mask)], p)[0]["failed"]
                    for p in range(candidate.period)
                ),
            )
        )
    return result


def report(d):
    g, base = compile_schedule(d)
    schedules = models(base)
    s = schedules["candidate"]
    c = circuit(d)
    original, errors = scan(g, base)
    result = {
        "distance": d,
        "rounds": g.nt,
        "detectors": len(g.pos),
        "baseline": baseline(original["rows"]),
        "physical": audit(g, c, errors, geom=base.geom),
        "settling": scan(g, schedules["settling"])[0]["total"],
        "candidate": scan(g, s)[0],
        "singles": totals(singles(g, s)["phases"]),
        "delayed": staggered_hits(g, s),
        "noise": noise(d, schedules),
        "replays": witnesses(s, c),
    }
    if d == 7:
        if result["singles"]["failed"]:
            raise ValueError("consecutive test requires correct singles")
        other, r = compile_schedule(d, pad=9)
        result.update(
            combined=combined((g, s), (other, rotated_schedule(r.geom))),
            consecutive=consecutive(g, s),
            same_contact=switches(g, s),
            parallel=switches(g, s, cross=True),
            memory=memory(g, s),
        )
    result["translated"] = translated(g, base, c)
    if d == 7:
        result["controls"] = {
            k: {
                "same_contact": totals(x[-1] for x in switches(g, schedules[k])),
                "memory": totals(x[-1] for x in memory(g, schedules[k])),
            }
            for k in ("unrestricted_messages", "pair_first")
        }
    return result


def render(rows):
    return json.dumps(
        {"stim": stim.__version__, "hold": 18, "gap": 18, "distances": rows}, indent=2
    )


if __name__ == "__main__":
    print(render([report(d) for d in (7, 9, 11)]))
