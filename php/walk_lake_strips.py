"""Dispatch-time rendezvous for four circular strips with fixed XX links.

Coordinates are doubled lattice units. Logical slot numbers are stable.
Each strip has seven addressed slots. Extra space moves around the physical
ring as well. W6 touches W0 in the installed ROM, so spare slots follow W0.
"""

from bisect import bisect_right
from dataclasses import dataclass

ROWS = "FWDV"
SLOTS = frozenset(row + str(i) for row in ROWS for i in range(7))
# The second W-D bank handles PORT concurrent with D3 or D4.
BANKS = ((1,), (5, 3), (0, 1, 2))


@dataclass(frozen=True)
class Strips:
    lengths: tuple[int, ...] = (8, 7, 9, 10)

    def __post_init__(self):
        if (len(self.lengths) != 4 or
                any(type(n) is not int or n < 7 for n in self.lengths)):
            raise ValueError("expected four integer strip lengths of at least seven")

    @staticmethod
    def column(row, j):
        # W0-W1 is absent from the ROM. Place the optional gap there.
        return 7 if row == 1 and j == 0 else j

    def targets(self, ops):
        """Pick the first common placement, with a deterministic bank order."""
        targets = [None] * 4
        used = set()
        edges = []
        for kind, basis, a, b in ops:
            if a not in SLOTS or b not in SLOTS:
                raise ValueError("unknown strip slot")
            r = ROWS.index(a[0])
            j = int(a[1])
            if kind != "join" or basis not in ("Z", "X") or a in used or b in used:
                raise ValueError("invalid strip contact")
            used.update([a, b])
            if basis == "Z":
                delta = self.column(r, int(b[1])) - self.column(r, j)
                if a[0] != b[0] or delta % self.lengths[r] != 1:
                    raise ValueError("nonadjacent horizontal contact")
            else:
                if r == 3 or b != ROWS[r+1] + a[1]:
                    raise ValueError("invalid vertical contact")
                edges.append((r, j))

        def place(i):
            if i == len(edges):
                return True
            r, j = edges[i]
            old = targets[r:r+2]
            for bank in BANKS[r]:
                pair = [(bank - self.column(k, j)) % self.lengths[k] for k in (r, r+1)]
                if any(a is not None and a != b for a, b in zip(old, pair)):
                    continue
                targets[r:r+2] = pair
                if place(i+1):
                    return True
                targets[r:r+2] = old
            return False

        edges.sort()
        if not place(0):
            raise ValueError("simultaneous contacts exceed installed bridges")
        return tuple(targets)


class Motion:
    def __init__(self, layout, d):
        self.layout = layout
        self.pitch = 2 * (d + 1)
        self.circumferences = tuple(n * self.pitch for n in layout.lengths)
        self.reserve = max(self.circumferences)
        if self.reserve > 1023:
            raise ValueError("alignment exceeds the RTL row counter")
        self.distances = [0] * 4
        self.segments = []
        self.t = 0
        self.aligned = None
        self.arrivals = []

    def position(self, t, row):
        if t == self.t:
            return self.distances[row]
        if not 0 <= t < self.t:
            raise ValueError("strip position outside acquired rows")
        a, _, p, mask = self.segments[bisect_right(self.segments, t, key=lambda s: s[0])-1]
        return p[row] + (t-a) * (mask >> row & 1)

    def advance(self, t, n, walk):
        if t != self.t or (t | n) & 1 or n <= 0 or not 0 <= walk < 16:
            raise ValueError("strip mode changes require even cuts")
        if self.segments and self.segments[-1][3] == walk:
            self.segments[-1][1] += n
        else:
            self.segments.append([t, t+n, self.distances.copy(), walk])
        for k in range(4):
            self.distances[k] += n * (walk >> k & 1)
        self.t += n

    def plan(self, ops):
        """Generate ordinary-memory spans after the actual layer is known."""
        if self.aligned is not None:
            raise ValueError("duplicate alignment")
        goals = self.layout.targets(ops)
        if all(z is None for z in goals):
            raise ValueError("alignment without XX")
        moves = [self.reserve if z is None else
                 (z*self.pitch - self.distances[r]) % self.circumferences[r]
                 for r, z in enumerate(goals)]
        self.arrivals.append([self.t, self.t+self.reserve, moves])
        self.aligned = tuple(ops)
        start = 0
        for end in sorted({self.reserve, *moves}):
            if start < end:
                yield end - start, sum(1 << r for r, m in enumerate(moves) if m >= end)
            start = end

    def enter(self, ops):
        goals = self.layout.targets(ops)
        if any(z is not None for z in goals):
            if self.aligned != tuple(ops) or self.t != self.arrivals[-1][1]:
                raise ValueError("XX requires the matching reservation")
            self.aligned = None
        elif self.aligned is not None:
            raise ValueError("unused reservation")
        mask = 15
        for r, z in enumerate(goals):
            if z is not None:
                if self.distances[r] % self.circumferences[r] != z*self.pitch:
                    raise ValueError("off-bridge arrival")
                mask &= ~(1 << r)
        return mask

    def record(self):
        return dict(lengths=self.layout.lengths, banks=BANKS, segments=self.segments,
                    arrivals=self.arrivals, reserve=self.reserve)
