"""Spatial and temporal competition on the unfiltered walking automaton.

Run with python -m php.walk_lake_guard_trials. Only the test generator
and physical witness checks use circuit edges.
"""

from collections import defaultdict
from itertools import combinations, product

from .walk_lake_distance import TRIPLES, sample
from .walk_lake_live_trials import REDUCTIONS, regressions, render
from .walk_lake_overlap import compile_schedule, guarded_schedule, live_schedule
from .walk_lake_overlap_trials import measure
from .walk_lake_real import certify
from .walk_lake_spaced import circuit
from .walk_lake_triples import identify, replay, score, shapes


def boundary_triples(g, geom):
    """One singleton aged 0..6 and two local edges, both walking parities.

    Coordinates relative to the first comparison of the two edges
    are (time, displacement inward from a reference column, row).
    Use compressed rows, check all signed edges in the destination.
    """
    shapes = {
        201: (((0, -1, 0), (0, 0, 0)), ((0, 1, 0), (1, 2, 0))),
        541: (((0, -1, 0), (0, 0, 1)), ((0, 0, 0), (1, 1, -1))),
        394: (((0, 0, 0), (0, 1, 0)), ((1, 1, 0), (2, 1, 0))),
    }
    d = geom.d
    rows = range((d + 1) // 2)
    index = {
        (geom.time[v], *geom.site[v]): v for v in range(geom.cuts[4], geom.cuts[14])
    }
    for shot, shape in shapes.items():
        for t, s, side, a, b in product((10, 11), (0, 1), (-1, 1), range(d - 1), rows):
            lip = 1 if side == 1 else d - 1
            edges = tuple(
                identify(
                    g,
                    tuple(
                        index.get((t + dt, 2, s, lip + side * (a + x), b + y))
                        for dt, x, y in edge
                    ),
                )
                for edge in shape
            )
            if None in edges:
                continue
            for row, age in product(rows, range(7)):
                v = index[t - age, 2, s, lip, row]
                one = identify(g, (v,))
                if one is None or any(v in h for h, _ in edges):
                    continue
                yield (shot, t, s, side, a, b, row, age), (one, *edges)


def chains(g, geom, *, transverse):
    """Three edges spanning six successive rows or columns of F2's Z grid.

    Span the drift divider. Each gap between edges is at most one step
    in the other coordinate. Allow either outer edge to start up to one
    comparison before or after the middle edge.
    """
    d = geom.d
    lines = defaultdict(list)
    for v in range(geom.cuts[9], geom.cuts[13]):
        i, s, u, b = geom.site[v]
        if (i, s) != (2, 0):
            continue
        for w, mask in g.near[v].items():
            j, sector, a, row = geom.site[w]
            if w < v or (j, sector) != (i, s):
                continue
            first, last, x, y = (b, row, u, a) if transverse else (u, a, b, row)
            if abs(first - last) != 1:
                continue
            lo, hi = (x, y) if first < last else (y, x)
            lines[min(first, last)].append((lo, hi, geom.time[v], ((v, w), mask)))
    starts = range((d + 1) // 2 - 5) if transverse else range(1, d - 5)
    for b in starts:
        if not transverse and not b <= d // 2 < b + 5:
            continue
        for x, y, t, middle in lines[b + 2]:
            if t not in (10, 11):
                continue
            for a, u, ta, left in lines[b]:
                if abs(x - u) > 1 or abs(ta - t) > 1:
                    continue
                for v, z, tz, right in lines[b + 4]:
                    if abs(y - v) > 1 or abs(tz - t) > 1:
                        continue
                    if transverse and (a <= d // 2) == (z <= d // 2):
                        continue
                    edges = left, middle, right
                    yield tuple(h for h, _ in edges), edges


def audit(physical, models, items):
    """Certify distinct channel locations, then compare both drift phases."""
    rows = list(items)
    parts = set()
    for i in range(0, len(rows), 32768):
        group = [edges for _, edges in rows[i : i + 32768]]
        if not all(certify(physical, group)):
            raise ValueError("uncertified placement")
        for edges in group:
            for n in range(1, len(edges)):
                parts.update(combinations(edges, n))
    controls = [(None, edges) for edges in sorted(parts)]
    return {
        "placements": len(rows),
        "trials": {name: score(s, rows)[0] for name, s in models.items()},
        "subsets": score(models["guarded"], controls)[0],
    }


def controls(s):
    return {
        "live": live_schedule(s.geom),
        "guard_only": guarded_schedule(s.geom, transverse=False),
        "strict": guarded_schedule(s.geom, guard="strict"),
        "early": guarded_schedule(s.geom, guard="early"),
        "settled": guarded_schedule(s.geom, guard="settled"),
        "guarded": s,
    }


def competition(g, physical, s):
    models = controls(s)
    groups = {
        "boundary": boundary_triples(g, s.geom),
        "columns": chains(g, s.geom, transverse=False),
        "cross_16": cross_16(g, s.geom),
        "memory_526": relays_526(g, s.geom),
    }
    if s.geom.d >= 11:
        groups["rows"] = chains(g, s.geom, transverse=True)
    if s.geom.d >= 9:
        groups["memory_416"] = relays_416(g, s.geom, memory=True)
        groups["parallel_416"] = relays_416(g, s.geom, memory=False)
    return {key: audit(physical, models, items) for key, items in groups.items()}


def relays_416(g, geom, *, memory):
    """Move the four-edge X pattern to F2 memory or across the parallel ZZ join."""
    if memory:
        tile, times = 2, (10, 11)
    else:
        c = geom.contacts[3]
        tile = c.a
        times = range(c.start - 12, c.start + 7)
    index = {
        (geom.time[v], u, b): v
        for v in range(geom.cuts[min(times)], geom.cuts[max(times) + 7])
        for i, s, u, b in [geom.site[v]]
        if (i, s) == (tile, 1)
    }
    # Anchor to the minimum column and minimum compressed row.
    shape = (
        ((0, 4, 0), (1, 5, 0)),
        ((2, 4, 1), (3, 3, 1)),
        ((2, 2, 2), (2, 3, 3)),
        ((5, 1, 2), (6, 0, 1)),
    )
    for t, u, b in product(times, range(1, geom.d - 5), range((geom.d + 1) // 2 - 3)):
        edges = tuple(
            identify(g, tuple(index.get((t + dt, u + x, b + y)) for dt, x, y in pair))
            for pair in shape
        )
        if None not in edges:
            yield (t, u, b), edges


def cross_16(g, geom):
    """Move the d7 three-fault X example along every transverse ZZ join.

    The singleton precedes a cross-patch edge by up to six comparisons.
    Reflect the columns, keeping the singleton on its absorbing boundary.
    """
    d = geom.d
    last = (d - 1) // 2
    for j, c in enumerate(geom.contacts):
        if c.axis != 0:
            continue
        index = {
            (geom.time[v], *geom.site[v]): v
            for v in range(geom.cuts[c.start - 6], geom.cuts[c.stop + 2])
        }
        for t, side, x in product(range(c.start, c.stop), (-1, 1), range(2, d - 3)):
            lip = 1 if side == 1 else d - 1

            u = lip + side * x
            pair = identify(
                g,
                (
                    index.get((t, c.b, 1, u - side, 0)),
                    index.get((t + 1, c.a, 1, u, last)),
                ),
            )
            tail = identify(
                g,
                (
                    index.get((t + 1, c.a, 1, u + 2 * side, last)),
                    index.get((t + 2, c.a, 1, u + side, last)),
                ),
            )
            if pair is None or tail is None:
                continue
            for gap in range(7):
                end = identify(g, (index.get((t - gap, c.a, 1, lip, last)),))
                if end is not None:
                    yield (j, t, side, x, gap), (end, pair, tail)


def relays_526(g, geom):
    """Slide a four-edge disturbance inward from either side of F1 memory."""
    d = geom.d
    rows = range((d + 1) // 2)
    index = {
        (geom.time[v], *geom.site[v]): v for v in range(geom.cuts[4], geom.cuts[16])
    }
    shape = (
        ((0, 0, 0), (0, 1, 1)),
        ((1, 2, 1), (2, 1, 1)),
        ((3, 4, 0), (4, 4, 0)),
    )
    for t, side, a, b in product((10, 11), (-1, 1), range(1, d - 5), rows):
        lip = 1 if side == 1 else d - 1
        edges = tuple(
            identify(
                g,
                tuple(
                    index.get((t + dt, 1, 0, lip + side * (a + x), b + y))
                    for dt, x, y in pair
                ),
            )
            for pair in shape
        )
        if None in edges:
            continue
        for row, gap in product(rows, range(7)):
            one = identify(g, (index[t - gap, 1, 0, lip, row],))
            if one is not None:
                yield (t, side, a, b, row, gap), (one, *edges)


# Fixed counterexamples are independent of the sampler's vector instruction set.
# First two fields are the seed and zero-based record number.
EXTRA = {
    7: {
        (74021, 16): (((59583,), 128), ((59801, 59952), 0), ((59953, 60196), 0)),
        (31337, 846): (((86271, 86502), 0), ((86281,), 0), ((86756, 86987), 0)),
    },
    9: {
        (20491, 416): (
            ((58301, 58774), 0),
            ((59306, 59777), 0),
            ((59340, 59360), 0),
            ((60920, 61480), 0),
        ),
    },
    13: {
        (1001, 526): (
            ((26218,), 16),
            ((26270, 26285), 0),
            ((27138, 27965), 0),
            ((28842, 29682), 0),
        ),
    },
}


def examples(s, physical):
    models = controls(s)
    d = s.geom.d
    tests = {**REDUCTIONS.get(d, {}), **EXTRA.get(d, {})}
    items = {
        str(shot): {"seed": seed, **replay(models, physical, edges)}
        for (seed, shot), edges in tests.items()
    }
    if d == 9:
        # The displaced sequence fails even without an open contact.
        items["shifted_526"] = replay(
            models,
            physical,
            (((4484,), 16), ((4502, 4513), 0), ((4922, 5313), 0), ((5738, 6138), 0)),
        )
    if d == 13:
        for name, edges in {
            "six_rows": (((7993, 8835), 0), ((8813, 8824), 0), ((7977, 7988), 0)),
            "old_wrong": (
                ((67619, 68625), 0),
                ((65025, 65863), 0),
                ((65863, 66697), 576),
            ),
            "old_reject": (
                ((67617, 68624), 0),
                ((65023, 65861), 0),
                ((65861, 66695), 576),
            ),
        }.items():
            items[name] = replay(models, physical, edges)
    return items


SEEDS = (1001, 74021, 20491, 31337, 86753, 60293, 424242, 290181)


def noise(s):
    """Pair the original and guarded rules on identical noisy operations."""
    prior = live_schedule(s.geom)
    rows = []
    for p, seed in [(0.0001, k) for k in SEEDS] + [(0.001, 1001)]:
        shots = sample(s.geom.d, p, seed)
        counts, w, r, u = measure(s, shots)
        row = {
            "seed": seed,
            "p": p,
            "guarded": counts,
            "live": measure(prior, shots)[0],
        }
        if p == 0.0001:
            row["failures"] = [i for i in range(len(shots)) if (w | r | u) >> i & 1]
        rows.append(row)
    return rows


def run(d, templates):
    g, o = compile_schedule(d)
    s = guarded_schedule(o.geom)
    physical = circuit(d)
    result = regressions(g, s, physical, templates, guarded_schedule)
    result.update(
        competition=competition(g, physical, s),
        examples=examples(s, physical),
        noise=noise(s),
    )
    return result


if __name__ == "__main__":
    templates = {}
    for d in TRIPLES:
        g, s = compile_schedule(d)
        templates.update(shapes({d: (g, s.geom)}))
    print(render([run(d, templates) for d in (7, 9, 11, 13)]))
