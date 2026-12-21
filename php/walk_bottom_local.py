"""Readable reference for the replacement of only the two-tick bottom layer.

Each register is a hit at (t, x, j) in uncompressed check coordinates. A
frame consumes one new detector slice and returns the older layer's input
and a parity change. Ordered colors are parallel sets of disjoint edges.
"""

from functools import lru_cache
from itertools import combinations


@lru_cache(maxsize=131072)
def neighbors(d, gait, q):
    t, x, j = q
    edges = {(t, x + dx, j + dj) for dx in (-1, 1) for dj in (-1, 1)}
    for dt in (-1, 1):
        edges.add((t + dt, x, j))
        if gait == "reports":
            continue
        start = min(t, t + dt)
        up = gait == "cross" or (gait == "walk" and start % 2)
        s = dt if up else -dt
        edges.add((t + dt, x, j + 2 * s))
        for dx in (-1, 1):
            edges.add((t + dt, x + dx, j + s))
    return frozenset(v for v in edges if 0 < v[1] < d and 0 <= v[2] <= d)


def color(a, b):
    t, x, j = a
    u, y, k = b
    dt, dx, dy = u - t, y - x, k // 2 - j // 2
    stripe = 0 if dt else ((x - 1) // dx if dx else (j // 2) // dy) % 2
    return dt, dx, dy, stripe


class Bottom:
    def __init__(self, d, gait):
        self.d = d
        self.gait = gait
        self.q = set()
        self.rim = set()

    def push(self, t, incoming):
        """Oldest charges either cancel, reach a boundary or move upstairs."""
        self.q.update(incoming)
        q = self.q
        d = self.d

        def outer(v):
            return v[1] in (1, d - 1)

        adj = {v: neighbors(d, self.gait, v) for v in q}
        degree = {v: len(q & adj[v]) for v in q}
        links = []
        for a, b in combinations(sorted(q), 2):
            if a[0] == t - 1 and a[0] == b[0] and abs(a[1] - b[1]) == 2 and adj[a] & adj[b]:
                if outer(a):
                    self.rim.add(b)
                if outer(b):
                    self.rim.add(a)
            if a[0] != t - 2:
                continue
            if b in adj[a]:
                priority = min(3, degree[a], degree[b])
            elif adj[a] & adj[b]:
                if outer(a) and abs(a[1] - b[1]) == 2:
                    self.rim.add(b)
                if a[0] == b[0] and outer(b) and abs(a[1] - b[1]) == 2:
                    self.rim.add(a)
                if outer(a) and a[0] != b[0]:
                    continue
                priority = 4
            else:
                continue
            links.append((priority, color(a, b), a, b))
        for _, _, a, b in sorted(links):
            if a in q and b in q:
                q.difference_update((a, b))
        cut = 0
        promoted = set()
        for a in list(q):
            if a[0] > t - 2:
                continue
            q.remove(a)
            _, x, j = a
            if a in self.rim:
                cut ^= int(x == d - 3)
            elif min(x, d - x) <= 2:
                cut ^= int(x > d // 2)
            else:
                promoted.add((x, j // 2))
        self.rim.intersection_update(q)
        return promoted, cut


def memory(phi, gait="walk", depth=5, cleanout=None):
    """Scalar reference including delivery to the original Python upper layers."""
    from .walk_ca import Schedule, SeamCA

    tmax, w, h = phi.shape
    d = w + 1
    if cleanout is None:
        cleanout = (1 << depth) - 2 + 30 * d
    # Starting at the second layer gives a first timer of four. Starting
    # its clock at t=0 preserves each absolute split, including empty cycles.
    top = SeamCA(
        d,
        tmax + cleanout,
        Schedule(tuple(4 << i for i in range(depth - 1)), split_phase=1, prefer_young=True),
    )
    bottom = Bottom(d, gait)
    cut = 0
    for t in range(tmax + cleanout):
        incoming = (
            []
            if t >= tmax
            else [
                (t, x, 2 * y + (x % 2 == 0))
                for x in range(1, d)
                for y in range(h)
                if phi[t, x - 1, y]
            ]
        )
        up, flip = bottom.push(t, incoming)
        top.push({cell: 1 for cell in up})
        cut ^= flip
        if t >= tmax - 1 and not bottom.q and not any(layer[0] for layer in top.layers):
            break
    return bool(cut ^ top.sign), bool(bottom.q or any(layer[0] for layer in top.layers))
