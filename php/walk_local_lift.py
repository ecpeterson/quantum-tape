"""Reference for a proof-oriented hierarchy on the original spacetime graph.

A lift is a set of fault columns with the required detector support.
Columns can be intact, multi-detector Pauli effects. Labels are XORs of
physical frame or measurement flips. A pivot choice never uses the label.
This module models the mathematical update, without an RTL timing model.
"""
from dataclasses import dataclass
from itertools import combinations


def distance(a, b):
    return max(abs(x-y) for x, y in zip(a, b, strict=True))


@dataclass(frozen=True)
class Column:
    location: tuple
    detectors: frozenset
    label: int


class LocalSpace:
    """GF(2) elimination, retaining column indices and silent signatures."""
    def __init__(self, columns):
        self.basis = {}
        self.kernel = []
        for j, col in columns:
            support, label, lift = self.reduce(col.detectors)
            if support:
                self.basis[min(support)] = support, label ^ col.label, lift ^ {j}
            elif label != col.label:
                self.kernel.append((label ^ col.label, lift ^ {j}))

    def reduce(self, support):
        label, lift = 0, frozenset()
        while support and min(support) in self.basis:
            h, l, f = self.basis[min(support)]
            support = support ^ h
            label ^= l
            lift = lift ^ f
        return support, label, lift

    def solve(self, support):
        h, label, lift = self.reduce(frozenset(support))
        return None if h else (label, sorted(lift))


def groups(remaining, positions, radius):
    pending = set(remaining)
    while pending:
        component = [min(pending)]
        pending.remove(component[0])
        for u in component:
            neighbors = [v for v in pending if distance(positions[u], positions[v]) <= radius]
            pending.difference_update(neighbors)
            component.extend(neighbors)
        points = [positions[v] for v in component]
        if all(max(axis)-min(axis) <= radius for axis in zip(*points, strict=True)):
            yield component


def decode(syndrome, positions, columns, scales, *, tight=False):
    """Erase only complete, small, locally liftable components at each scale.

    positions maps detector IDs to unwrapped coordinates. The caller defines
    the stable ordering and metric. locations and detector IDs need not be
    unique in spacetime. Streaming can recompute just overlapping local balls.
    tight=True is a conservative pre-pass restricted to a group's bounding
    box. It skips ambiguities. Full stages also allow near-seed ambiguities.
    """
    columns = tuple(columns)
    remaining = set(syndrome)
    corrections, log = 0, []
    for t in scales:
        if not remaining:
            break
        for group in groups(remaining, positions, 2*t):
            c = positions[group[0]]
            if tight:
                bounds = [(min(a), max(a)) for a in
                          zip(*(positions[u] for u in group), strict=True)]
                local = LocalSpace((i, col) for i, col in enumerate(columns)
                                   if all(lo <= x <= hi for x, (lo, hi) in
                                          zip(col.location, bounds, strict=True)))
                if local.kernel:
                    continue
            else:
                local = LocalSpace((i, col) for i, col in enumerate(columns)
                                   if distance(c, col.location) <= 2*t)
            answer = local.solve(group)
            if answer is None:
                continue
            word, support = answer
            corrections ^= word
            log.append(dict(scale=t, center=c, group=sorted(group), lift=support,
                            label=word, silent_generators=len(local.kernel)))
            remaining.difference_update(group)
    return corrections, sorted(remaining), log


def peel(points, scale, separation):
    """Analysis only. The decoder never sees the true fault positions."""
    pending = set(range(len(points)))
    for group in groups(pending, dict(enumerate(points)), separation):
        # Every connected component of diameter <= scale is among those
        # returned by groups when separation >= scale.
        if all(distance(points[a], points[b]) <= scale for a,b in combinations(group,2)):
            pending.difference_update(group)
    return [p for i,p in enumerate(points) if i in pending]
