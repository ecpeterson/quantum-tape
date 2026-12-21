"""Transfer the four NARROW triples to new sizes and switch times.

A detector address here is (comparison, lifetime, sector, column,
uncompressed transverse coordinate). The source and destination circuits
supply their own projected edges and logical labels.
"""

from collections import Counter
from itertools import product

from .walk_lake_distance import TRIPLES, combine
from .walk_lake_overlap_trials import measure
from .walk_lake_real import certify


def address(g, geom, v):
    _, x, y = g.pos[v]
    tile, s, u, _ = geom.site[v]
    b = (x if s else y) % (geom.d + 1)
    return geom.time[v], tile, s, u, b


def shapes(sources):
    """Load templates from the measured shots. Anchor to the same program."""
    result = {}
    for d, (g, geom) in sources.items():
        rows = TRIPLES[d]
        anchor = geom.contacts[0].start
        for _, shot, edges in rows:

            def offset(v, g=g, geom=geom, anchor=anchor):
                t, i, s, u, b = address(g, geom, v)
                return t - anchor, i, s, u, b

            result[shot] = tuple(tuple(offset(v) for v in h) for h, _ in edges)
    return result


def identify(g, h):
    if None in h:
        return None
    m = g.bound.get(h[0]) if len(h) == 1 else g.near[h[0]].get(h[1])
    if m is not None:
        return tuple(sorted(h)), m


def translations(g, geom, templates):
    """Slide through ±18 rounds. Preserve transverse parity via exact lookup.

    513 is internal. 358 has one endpoint on each side, so stretch their
    separation while translating the central edge. 782 and 72 are rigid
    relative to the upper lip. Use only triples on distinct hits.
    """
    # Destructive readout can add a second detector at one address.
    # Exclude such targets instead of choosing an arbitrary comparison.
    index = {}
    for v in range(len(g.pos)):
        key = address(g, geom, v)
        index[key] = None if key in index else v
    start = geom.contacts[0].start
    d = geom.d
    for shot, shape in templates.items():
        us = [u for edge in shape for _, _, _, u, _ in edge if len(edge) > 1]
        bs = [b for edge in shape for _, _, _, _, b in edge]
        shifts = range(1 - min(us), d - max(us)) if shot in (513, 358) else [d - 9]
        for dt, du, db in product(
            range(-18, 19), shifts, range(-min(bs), d + 1 - max(bs))
        ):
            edges = []
            for edge in shape:
                shift = du
                if shot == 358 and len(edge) == 1:
                    shift = 0 if edge[0][3] == 1 else d - 7
                h = tuple(
                    index.get((start + t + dt, i, s, u + shift, b + db))
                    for t, i, s, u, b in edge
                )
                e = identify(g, h)
                if e is None:
                    break
                edges.append(e)
            else:
                if len(combine(edges)[0]) == sum(map(len, shape)):
                    yield (shot, dt, du, db), tuple(edges)


def relays(g, geom):
    """A seam singleton and two consecutive-round pairs one column inside."""
    index = {(geom.time[v], *site): v for v, site in enumerate(geom.site)}
    d = geom.d
    for k, c in enumerate(geom.contacts):
        for v, a, b in product(range((d + 1) // 2), range(1, 8), range(1, 8)):

            def at(t, u, c=c, v=v):
                return index[c.start + t, c.a, c.axis, u, v]

            group = (
                identify(g, (at(1, d),)),
                identify(g, (at(1 + a, d - 1), at(2 + a, d - 1))),
                identify(g, (at(2 + a + b, d - 1), at(3 + a + b, d - 1))),
            )
            if None in group:
                raise ValueError("missing relay edge")
            yield (k, v, a, b), group


def verified(circuit, items):
    items = list(items)
    witnesses = certify(circuit, [edges for _, edges in items])
    return [
        (key, edges)
        for (key, edges), proof in zip(items, witnesses, strict=True)
        if proof
    ]


def score(schedule, items):
    """Return totals and phase-resolved failures indexed by the source."""
    stats = Counter()
    failures = []
    for j in range(0, len(items), 4096):
        group = items[j : j + 4096]
        cases = [combine(edges) for _, edges in group]
        for p in range(schedule.period):
            counts, w, r, u = measure(schedule, cases, p)
            stats.update(counts)
            fail = w | r | u
            while fail:
                bit = fail & -fail
                fail ^= bit
                key, _ = group[bit.bit_length() - 1]
                kind = "rejected" if r & bit else "pending" if u & bit else "wrong"
                failures.append((key, p, kind))
    return stats, failures


def before_join(g, geom):
    """Move 782 to F1 before the first XX contact, at eight start times."""
    c = geom.contacts[0]
    index = {(geom.time[v], *site): v for v, site in enumerate(geom.site)}
    for offset in range(-8, 0):

        def at(dt, du, v=1, offset=offset):
            return index[c.start + offset + dt, c.a, c.axis, geom.d + du, v]

        group = (
            identify(g, (at(-1, -5), at(0, -6))),
            identify(g, (at(0, -1, 0),)),
            identify(g, (at(0, -3), at(1, -2))),
        )
        if None not in group:
            yield (offset,), group


def paths(g, geom, contact, t, sector):
    """All open length-three paths through an internal hit bracketing t.

    Start at the internal vertex v, with a second internal vertex u one
    edge away. Endpoints may be one-ended boundary edges. A path and its
    reverse, and distinct paths with the same signed input, count once.
    """

    def incident(v):
        yield from g.near[v].items()
        if v in g.bound:
            yield None, g.bound[v]

    found = set()
    for v in range(geom.cuts[t - 1], geom.cuts[t + 1]):
        tile, s, *_ = geom.site[v]
        if tile not in (contact.a, contact.b) or s != sector:
            continue
        for u, m in g.near[v].items():
            for a, x in incident(v):
                if a == u:
                    continue
                for b, y in incident(u):
                    if b == v or a == b:
                        continue
                    hits = tuple(sorted(i for i in (a, b) if i is not None))
                    found.add((hits, x ^ m ^ y))
    return sorted(found)


def path_sweep(g, s):
    rows = []
    for i, c in enumerate(s.geom.contacts):
        for t, sector in product((c.start, c.stop), range(2)):
            cases = paths(g, s.geom, c, t, sector)
            counts = Counter()
            for phase in range(s.period):
                counts.update(measure(s, cases, phase)[0])
            rows.append([i, t, sector, counts])
    return rows


def mixed(g, geom):
    """First XX join. One canceled check on a participant, plus a third edge.

    The third edge touches a neighbor of a surviving endpoint. For a
    one-hit remainder also include boundary singletons in a ±9-row band
    on the same tile. Do not reuse any detector of the first two edges.
    """
    from itertools import combinations

    c = geom.contacts[0]
    t = c.start

    def ends(v):
        yield from g.near[v].items()
        if v in g.bound:
            yield None, g.bound[v]

    paths2 = {}
    for v in range(geom.cuts[t - 1], geom.cuts[t + 1]):
        i, s, *_ = geom.site[v]
        if i in (c.a, c.b) and s == c.axis:
            for (a, x), (b, y) in combinations(ends(v), 2):
                h = tuple(sorted(w for w in (a, b) if w is not None))
                paths2[h, x ^ y] = v
    singletons = {}
    for v in range(geom.cuts[t - 9], geom.cuts[t + 10]):
        if v in g.bound:
            singletons.setdefault(geom.site[v][:2], []).append(v)
    cases = set()
    for (h, m), mid in paths2.items():
        if len(h) == 1:
            for v in singletons.get(geom.site[h[0]][:2], []):
                if v not in h and v != mid:
                    cases.add((tuple(sorted((*h, v))), m ^ g.bound[v]))
        near = {v for a in h for v in g.near[a] if v not in h and v != mid}
        for v in near:
            for w, n in ends(v):
                if w in h or w == mid or (w in near and w < v):
                    continue
                extra = (v,) if w is None else (v, w)
                cases.add((tuple(sorted(h + extra)), m ^ n))
    return sorted(cases)


def mixed_sweep(g, s):
    cases = mixed(g, s.geom)
    stats = Counter()
    for i in range(0, len(cases), 8192):
        for p in range(s.period):
            stats.update(measure(s, cases[i : i + 8192], p)[0])
    return stats


def diagonal(g, geom):
    """A residual mixed triple, translated relative to the first XX join."""
    c = geom.contacts[0]
    index = {
        address(g, geom, v): v
        for v in range(geom.cuts[c.start - 4], geom.cuts[c.start + 1])
    }
    h = [
        index.get((c.start + 1 - j, c.a, c.axis, geom.d - 6 + j, j))
        for j in (5, 4, 3, 2, 1)
    ]
    edges = tuple(identify(g, pair) for pair in (h[:2], h[2:4], h[3:]))
    if None not in edges:
        yield (c.start,), edges


def variants(geom):
    from .walk_lake_overlap import extended_schedule, rotated_schedule

    return {
        "previous": rotated_schedule(geom),
        "leaves": rotated_schedule(geom, leaves=True),
        "extended": extended_schedule(geom),
    }


def replay(schedules, circuit, edges):
    """Retain an executable witness, per-phase status and subset controls."""
    from itertools import combinations

    from .walk_lake_overlap import batch

    (proof,) = certify(circuit, [edges])
    if not proof:
        raise ValueError("not independently realizable")
    example = combine(edges)
    proper = [
        combine(part) for n in range(1, len(edges)) for part in combinations(edges, n)
    ]
    result = {"truth": example[1], **proof}
    for name, s in schedules.items():
        phases = []
        for p in range(s.period):
            _, ca = batch(s, [example], p)
            phases.append(
                {
                    "prediction": sum(bits << j for j, bits in enumerate(ca.output)),
                    "rejected": bool(ca.rejected),
                    "pending": any(ca.residual()),
                    "subset_failures": measure(s, proper, p)[0]["failed"],
                }
            )
        result[name] = phases
    return result


def targeted(g, geom, circuit, templates):
    """Certify the entire translation and relay test set in one Stim pass."""
    schedules = variants(geom)
    items = (
        list(translations(g, geom, templates))
        + list(relays(g, geom))
        + list(before_join(g, geom))
    )
    physical = verified(circuit, items)
    if len(physical) != len(items):
        raise ValueError("not all projected assignments have circuit witnesses")
    groups = {str(k): [] for k in templates}
    groups.update(relay=[], before_join=[])
    for key, edges in physical:
        group = (
            "before_join"
            if len(key) == 1
            else str(key[0])
            if key[0] in templates
            else "relay"
        )
        groups[group].append((key, edges))
    cases = {}
    for group, rows in groups.items():
        results = {"certified": len(rows)}
        for name, s in schedules.items():
            stats, f = score(s, rows)
            results[name] = stats
            if name == "previous" and group == "relay":
                results["failed_gaps"] = sorted({key[2:] for key, _, _ in f})
        cases[group] = results
    shifted = list(shifted_last_pair(g, geom, templates))
    if shifted:
        if len(verified(circuit, shifted)) != len(shifted):
            raise ValueError("unverified shifted pair")
        cases["shifted_72"] = {
            "certified": len(shifted),
            **{name: score(s, shifted)[0] for name, s in schedules.items()},
        }
    d = geom.d
    examples = {
        str(shot): replay(schedules, circuit, edges)
        for _, shot, edges in TRIPLES.get(d, [])
    }
    for key, edges in diagonal(g, geom):
        examples["mixed"] = replay(schedules, circuit, edges)
    if d == 11:
        edges = (((28982, 29569), 0), ((29569, 30165), 0), ((30152, 30165), 0))
        examples["path"] = replay(schedules, circuit, edges)
    if d == 13:
        # Two physical mixed triples related by a two-column translation.
        for name, edges in (
            (
                "wrong",
                (((67619, 68625), 0), ((65025, 65863), 0), ((65863, 66697), 576)),
            ),
            (
                "reject",
                (((67617, 68624), 0), ((65023, 65861), 0), ((65861, 66695), 576)),
            ),
        ):
            examples[name] = replay(schedules, circuit, edges)
    return {"distance": d, "rounds": g.nt, "groups": cases, "examples": examples}


def shifted_last_pair(g, geom, templates):
    """Change only the start of 72's final diagonal by one comparison."""
    for delta in (-1, 1):
        # Edges carry their own source times. The last pair starts latest.
        shape = templates[72]
        last = max(min(addr[0] for addr in edge) for edge in shape)
        moved = []
        for edge in shape:
            shift = delta if min(addr[0] for addr in edge) == last else 0
            moved.append(tuple((t + shift, i, s, u, b) for t, i, s, u, b in edge))
        for key, edges in translations(g, geom, {72: moved}):
            yield (delta, *key), edges


def control_noise(d, schedules):
    from .walk_lake_distance import sample

    rows = []
    for p, seed in ((0.0001, 1001), (0.0001, 74021), (0.0001, 20491), (0.001, 1001)):
        shots = sample(d, p, seed)
        rows.append(
            {
                "p": p,
                "seed": seed,
                "hits": sum(len(h) for h, _ in shots),
                **{k: measure(schedules[k], shots)[0] for k in ("leaves", "extended")},
            }
        )
    return rows


def run(d, templates):
    from .walk_lake_combined import combined
    from .walk_lake_disjoint import memory, staggered_hits, switches
    from .walk_lake_distance import scan, totals
    from .walk_lake_overlap import compile_schedule, extended_schedule
    from .walk_lake_overlap_trials import consecutive, singles
    from .walk_lake_spaced import circuit

    g, base = compile_schedule(d)
    schedules = variants(base.geom)
    s = schedules["extended"]
    r = targeted(g, s.geom, circuit(d), templates)
    r["two_edge_strings"] = scan(g, s)[0]["total"]
    r["delayed"] = totals(row[-1] for row in staggered_hits(g, s))
    r["mixed"] = mixed_sweep(g, s)
    if d <= 11:
        r["singles"] = totals(singles(g, s)["phases"])
        r["paths"] = totals(row[-1] for row in path_sweep(g, s))
        r["noise"] = control_noise(d, schedules)
    if d == 7:
        if r["singles"]["failed"]:
            raise ValueError("consecutive test requires correct singles")
        other, r0 = compile_schedule(d, pad=9)
        r["combined"] = combined((g, s), (other, extended_schedule(r0.geom)))
        r["consecutive"] = consecutive(g, s)["totals"]
        r["parallel"] = totals(row[-1] for row in switches(g, s, cross=True))
        r["same_contact"] = totals(row[-1] for row in switches(g, s))
        r["memory"] = totals(row[-1] for row in memory(g, s))
    return r


def render(rows):
    import json

    import stim

    return json.dumps(
        {"stim": stim.__version__, "hold": 18, "gap": 18, "distances": rows}, indent=2
    )


if __name__ == "__main__":
    # Load the two source circuits before translating into either target.
    from .walk_lake_overlap import compile_schedule

    templates = {}
    for d in TRIPLES:
        g, s = compile_schedule(d)
        templates.update(shapes({d: (g, s.geom)}))
    print(render([run(d, templates) for d in (7, 9, 11, 13)]))
