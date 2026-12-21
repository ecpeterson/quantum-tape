"""Run the distance-seven NARROW overlap experiment.

python -m php.walk_lake_overlap_trials > docs/walk-lake-overlap.json
"""

from collections import Counter
from itertools import combinations

import numpy as np

from .walk_lake_overlap import batch
from .walk_lake_spaced import circuit, single_faults


def measure(s, cases, phase=0, *, copy_top=False):
    wrong, ca = batch(s, cases, phase, copy_top=copy_top)
    pending, signals = ca.residual()
    unresolved = pending | signals
    reject = ca.rejected
    ok = ~(unresolved | reject)
    stats = Counter(
        trials=len(cases),
        failed=(wrong | ~ok).bit_count(),
        wrong_finished=(wrong & ok).bit_count(),
        rejected=reject.bit_count(),
        charges=pending.bit_count(),
        messages=signals.bit_count(),
        level1=ca.reached[1].bit_count(),
        level2=ca.reached[2].bit_count(),
        seam=ca.seam.bit_count(),
        preparation=ca.prepared.bit_count(),
    )
    return stats, wrong, reject, unresolved


def projected(g):
    for a, near in enumerate(g.near):
        if a in g.bound:
            yield (a,), g.bound[a]
        for b, m in near.items():
            if b > a:
                yield (a, b), m


def singles(g, s):
    """Every unique projected signature at every phase of the drift."""
    cases = list(projected(g))
    counts = Counter("ZX"[s.geom.site[a[0]][1]] for a, m in cases)
    rows = []
    for phase in range(s.period):
        row = Counter()
        for i in range(0, len(cases), 8192):
            stats, *_ = measure(s, cases[i : i + 8192], phase)
            row.update(stats)
        rows.append(row)
    return {"by_sector": counts, "phases": rows}


def verify_intact(g, s, args):
    """Check the sector projections against the *undecomposed* gate channels."""
    counts = Counter()
    witness = set()
    for group, mask in single_faults(*args):
        sectors = [[], []]
        for v in group:
            sectors[s.geom.site[v][1]].append(v)
        label = 0
        for vs in sectors:
            if len(vs) == 1:
                label ^= g.bound[vs[0]]
            elif len(vs) == 2:
                label ^= g.near[vs[0]][vs[1]]
            elif vs:
                raise ValueError("non-graphlike sector within intact fault")
        if label != mask:
            raise ValueError("sign does not factor")
        counts[f"{len(sectors[0])}Z {len(sectors[1])}X"] += 1
        if group in ((50829, 50838), (50856,)):
            witness.add((group, mask))
    return {
        "intact": sum(counts.values()),
        "projections": counts,
        "witness_terms": sorted(witness),
    }


def samples(models, args):
    results = []
    for p in (0.0001, 0.001):
        c = circuit(*args, p=p, idle=p / 10)
        d, o = c.compile_detector_sampler(seed=1001).sample(
            1024, separate_observables=True
        )
        cases = [
            (
                tuple(map(int, np.nonzero(v)[0])),
                sum(1 << int(j) for j in np.nonzero(m)[0]),
            )
            for v, m in zip(d, o)
        ]
        old, *_ = measure(models["commit"], cases, copy_top=True)
        results.append(
            {
                "p": p,
                "idle": p / 10,
                "seed": 1001,
                "detectors": int(d.sum()),
                "copy_top": old,
                **{clock: measure(s, cases)[0] for clock, s in models.items()},
            }
        )
    return results


def boundaries(s):
    return sorted({t for c in s.geom.contacts for t in (c.start, c.stop)})


def strings(g, s, t):
    """Two edges sharing a check on either side of a physical switch.

    Only use the two affected tiles of each join. Deduplicate by endpoints
    and sign. The intermediate vertex is never sent to the decoder.
    """
    geo = s.geom
    tiles = {i for c in geo.contacts if t in (c.start, c.stop) for i in (c.a, c.b)}
    result = {}
    for v in range(geo.cuts[t - 1], geo.cuts[t + 1]):
        if geo.site[v][0] not in tiles:
            continue
        ends = list(g.near[v].items())
        if v in g.bound:
            ends.append((None, g.bound[v]))
        for (a, x), (b, y) in combinations(ends, 2):
            hits = tuple(sorted(i for i in (a, b) if i is not None))
            key = (tuple(sorted((g.pos[i][0] - t, *g.pos[i][1:]) for i in hits)), x ^ y)
            result[key] = (hits, x ^ y)
    return result


def comparison(a, b, phases=None):
    """Pair the same signed patterns on short and long circuits."""
    g, s = a
    ref, r = b
    if s.period != r.period:
        raise ValueError("need matching drift periods")
    if phases is None:
        phases = range(s.period)
    totals = [Counter(), Counter()]
    different = Counter()
    examples = {}
    rows = []
    for t, u in zip(boundaries(s), boundaries(r), strict=True):
        left, right = strings(g, s, t), strings(ref, r, u)
        if left.keys() != right.keys():
            raise ValueError("the two schedules produce different local signatures")
        keys = sorted(left)
        row = Counter(
            short=t,
            long=u,
            short_candidates=len(left),
            long_candidates=len(right),
            common=len(keys),
        )
        for p in phases:
            a0, w0, r0, m0 = measure(s, [left[k] for k in keys], p)
            a1, w1, r1, m1 = measure(
                r, [right[k] for k in keys], (p + t - u) % s.period
            )
            totals[0].update(a0)
            totals[1].update(a1)
            f0, f1 = w0 | r0 | m0, w1 | r1 | m1
            for name, bits in (
                ("short_only", f0 & ~f1),
                ("long_only", f1 & ~f0),
                ("both", f0 & f1),
                ("different_status", (w0 ^ w1) | (r0 ^ r1) | (m0 ^ m1)),
            ):
                different[name] += bits.bit_count()
                row[name] += bits.bit_count()
                if bits and name not in examples:
                    i = (bits & -bits).bit_length() - 1
                    examples[name] = {
                        "short": t,
                        "long": u,
                        "phase": p,
                        "signature": keys[i],
                        "bit_flags": [(v >> i) & 1 for v in (w0, r0, m0, w1, r1, m1)],
                    }
        rows.append(row)
    return {
        "short": totals[0],
        "long": totals[1],
        "difference": different,
        "examples": examples,
        "switches": rows,
    }


def incident(g, s, t):
    """Projected faults incident on a participating check at t-1 or t."""
    tiles = {i for c in s.geom.contacts if t in (c.start, c.stop) for i in (c.a, c.b)}
    found = {}
    for v in range(s.geom.cuts[t - 1], s.geom.cuts[t + 1]):
        if s.geom.site[v][0] not in tiles:
            continue
        for w, m in g.near[v].items():
            found[tuple(sorted((v, w)))] = m
        if v in g.bound:
            found[v,] = g.bound[v]
    return list(found.items())


def separate(g, s, edges, later, phase):
    """Which earlier inputs still have a field when later input can arrive?

    Examine slice k just before the earliest second injection plus Δ_k.
    If every slice is empty at its own cutoff, then by induction from
    slice zero, there is no further older input at or above that cutoff.
    Only the final frame XOR persists and the decoder cannot read it.
    """
    from collections import defaultdict

    from .walk_ca import union
    from .walk_lake_overlap import Decoder, add

    events = defaultdict(dict)
    for i, (hits, _) in enumerate(edges):
        for v in hits:
            add(events[g.pos[v][0]], v, 1 << i)
    first = min(g.pos[v][0] for hits, _ in later for v in hits)
    if max(events) + s.latency >= first:
        raise ValueError("touching source ranges")
    ca = Decoder(s, phase)
    ca.t = min(events)
    live = []
    charges = 0
    for k, delay in enumerate(s.delta[:-1]):
        while ca.t < first + s.latency + delay:
            ca.push(events.get(ca.t, {}))
        fields = ca.fields[k]
        charges |= union(union(ages.values()) for ages in fields[0].values())
        live.append(union(union(ages.values()) for f in fields for ages in f.values()))
    return live, charges


def consecutive(g, s):
    """Exhaust all pairs targeted at consecutive physical transitions.

    The independence shortcut assumes the separate single scan passed.
    """
    from itertools import pairwise

    rows = []
    totals = Counter()
    for t, u in pairwise(boundaries(s)):
        left, right = incident(g, s, t), incident(g, s, u)
        row = Counter()
        for phase in range(s.period):
            live, charges = separate(g, s, left, right, phase)
            row.update({f"live_{k}": v.bit_count() for k, v in enumerate(live)})
            row["live_charges"] += charges.bit_count()
            row["pairs"] += len(left) * len(right)
            possible = 0
            for bits in live:
                possible |= bits
            while possible:
                bit = possible & -possible
                possible ^= bit
                h, m = left[bit.bit_length() - 1]
                checked, *_ = measure(s, [(h + j, m ^ n) for j, n in right], phase)
                row["replayed"] += checked["trials"]
                row["failed"] += checked["failed"]
        row["independent"] = row["pairs"] - row["replayed"]
        totals.update(row)
        rows.append(
            {
                "first": t,
                "second": u,
                "first_count": len(left),
                "second_count": len(right),
                **row,
            }
        )
    return {"totals": totals, "rows": rows}


def describe(g, models):
    import stim

    from .walk_lake_signs import audit_signs

    s = models["arrival"]
    return {
        "distance": s.geom.d,
        "stim": stim.__version__,
        "rounds": g.nt,
        "switches": boundaries(s),
        "timers": list(s.timers),
        "commit": s.commit,
        "detectors": len(g.pos),
        "arcs": len(g.arcs),
        "components": s.geom.components,
        "columns": audit_signs(s.geom),
        "top_windows": {
            k: [
                a - s.geom.contacts[0].start
                for a in next(iter(model.intervals.values()))
            ]
            for k, model in models.items()
        },
    }


def main():
    import json

    from .walk_lake_overlap import Schedule, compile_schedule

    args = (7, 18, 18, 0)
    g, s = compile_schedule(*args)
    models = {
        clock: Schedule(s.geom, clock=clock) for clock in ("commit", "split", "arrival")
    }
    results = describe(g, models)
    results["gates"] = verify_intact(g, s, args)
    results["noise"] = samples(models, args)
    results["singles"] = {clock: singles(g, model) for clock, model in models.items()}
    if any(row["failed"] for row in results["singles"]["arrival"]["phases"]):
        raise ValueError("independence shortcut requires successful single trials")
    results["consecutive"] = consecutive(g, models["arrival"])
    ref, r = compile_schedule(7, 42, 42, 0, clock="commit")
    results["reference"] = {"rounds": ref.nt, "switches": boundaries(r)}
    results["strings"] = {
        clock: comparison((g, model), (ref, r)) for clock, model in models.items()
    }
    results["same_clock"] = comparison(
        (g, models["arrival"]), (ref, Schedule(r.geom, clock="arrival"))
    )
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
