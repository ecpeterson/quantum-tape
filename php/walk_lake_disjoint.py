"""Two projected faults with no canceled detector, on the moving NARROW lap."""

from collections import Counter
from itertools import combinations, islice, product

from .walk_lake_overlap_trials import boundaries, incident, measure, projected


def disjoint(s, pairs):
    """Enumerate fault assignments. Do not deduplicate their XORs."""
    cases = ((a + b, x ^ y) for (a, x), (b, y) in pairs if set(a).isdisjoint(b))
    total = Counter()
    while group := list(islice(cases, 8192)):
        for p in range(s.period):
            total.update(measure(s, group, p)[0])
    return total


def switches(g, s, *, cross=False):
    """One pair per contact or one edge on each of two parallel contacts."""
    rows = []
    for t in boundaries(s):
        contacts = [c for c in s.geom.contacts if t in (c.start, c.stop)]
        if cross and len(contacts) == 1:
            continue
        edges = incident(g, s, t)
        groups = {}
        for i, c in enumerate(contacts):
            for sector in range(2):
                groups[i, sector] = [
                    (h, m)
                    for h, m in edges
                    if any(
                        s.geom.time[v] in (t - 1, t)
                        and s.geom.site[v][0] in (c.a, c.b)
                        and s.geom.site[v][1] == sector
                        for v in h
                    )
                ]
        if cross:
            if len(contacts) != 2:
                raise ValueError("expected exactly two simultaneous contacts")
            for sector in range(2):
                a, b = groups[0, sector], groups[1, sector]
                if not set(a).isdisjoint(b):
                    raise ValueError("edge belongs to two contacts")
                rows.append([t, sector, disjoint(s, product(a, b))])
        else:
            for (i, sector), group in groups.items():
                rows.append([t, i, sector, disjoint(s, combinations(group, 2))])
    return rows


def memory(g, s):
    """First detector of each edge lies on F1 at rows 15 through 18."""
    edges = [[], []]
    for h, m in projected(g):
        i, sector, *_ = s.geom.site[h[0]]
        if i == 1 and 15 <= s.geom.time[h[0]] < 19:
            edges[sector].append((h, m))
    return [[k, disjoint(s, combinations(group, 2))] for k, group in enumerate(edges)]


def staggered_hits(g, s):
    """A boundary hit and a disjoint pair separated by up to nine rounds."""
    # Leave a full comparison between the sample and the first physical join.
    center = min(20, s.geom.contacts[0].start - 12)
    if center < 9:
        raise ValueError("insufficient unmerged walking time")
    singles, pairs = [[], []], [[], []]
    for h, m in projected(g):
        i, sector, *_ = s.geom.site[h[0]]
        if i != 1:
            continue
        dt = s.geom.time[h[0]] - center
        if len(h) == 1 and dt == 0:
            singles[sector].append((h, m))
        elif len(h) == 2 and abs(dt) <= 9:
            pairs[sector].append((h, m))
    return [[k, disjoint(s, product(singles[k], pairs[k]))] for k in range(2)]
