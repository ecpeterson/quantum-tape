"""A bounded, streaming first step for the full-resolution decoder.

Only actually occupied sites are represented. Integer bits are independent
shots. The point-to-point links are compiled for the physical circuit.
There is one simultaneous decision, without iterative removal of leaves.
"""

from collections import defaultdict

from .walk_ca import union


def unique(ports):
    """One-hot port mask per shot. No priority on ties."""
    seen = conflict = 0
    for _, bits in ports:
        conflict |= seen & bits
        seen |= bits
    for neighbor, bits in ports:
        if bits & ~conflict:
            yield neighbor, bits & ~conflict


class Leaves:
    latency = 3

    def __init__(self, geom):
        self.geom = geom
        self.rows = {}
        self.neighbors = defaultdict(list)
        self.proposals = defaultdict(list)
        self.paired = {}
        self.removed = 0

    def push(self, t, hits):
        """Consume row t and return residual hits of row t−3."""
        geo = self.geom
        self.rows[t] = dict(hits)
        prev = self.rows.get(t - 1, {})
        if prev:
            # All earlier links into row t-1 were registered last tick.
            # Each link connects the same row or two successive rows.
            for stripe in geo.edges[t - 1]:
                for v, w in stripe:
                    if v not in prev:
                        continue
                    both = prev[v] & self.rows[geo.time[w]].get(w, 0)
                    if both:
                        self.neighbors[v].append((w, both))
                        self.neighbors[w].append((v, both))

            # Unambiguous occupied neighbor with no one-ended alternative.
            for v in prev:
                ports = self.neighbors.pop(v, ())
                if v not in geo.exits:
                    for w, bits in unique(ports):
                        self.proposals[w].append((v, bits))

        # All neighbors of row t-2 have now proposed. A reciprocal pair
        # can be acknowledged twice, so use OR for the cancellation marks.
        for v in self.rows.get(t - 2, {}):
            for w, bits in unique(self.proposals.pop(v, ())):
                self.paired[v] = self.paired.get(v, 0) | bits
                self.paired[w] = self.paired.get(w, 0) | bits
                self.removed |= bits

        # Even the latest possible neighbor of t-3 has acknowledged.
        out = {}
        for v, bits in self.rows.pop(t - self.latency, {}).items():
            rest = bits & ~self.paired.pop(v, 0)
            if rest:
                out[v] = rest
        return out

    def live(self):
        return any(self.rows.values())

    def residual(self):
        return union(bits for row in self.rows.values() for bits in row.values())
