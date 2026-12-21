"""Signed NARROW geometry without constructing the detector error model.

Only the face graph is solved. No graph or record is built per detector.
A detector is addressed by comparison and comoving coordinates as in
walk_dual.Sheet.pos. XOR coincident hits, including a retirement check and
the ordinary comparison at the same address. The decoder sees identical
coordinates and sign taps for both. Use this geometry with live fine cells,
which do not require lists of adjacent physical fault locations.

Run python -m php.walk_lake_compact for a small full-circuit cross-check.
"""

import json
from collections import defaultdict

from .walk_lake_route import history
from .walk_lake_signs import audit_signs
from .walk_program import SLOTS
from .walk_route import _narrow, _narrow_correction, frame


def _faces(life, contacts):
    """Solve XOR differences between the absorbing faces of the logical lap.

    Each time a lip is joined it acquires a new label after the split.
    The differences before/after a join and across a read are columns of
    the circuit's ten-bit frame update. Tie the two patches together in
    the transverse sector too, since they share both long edges.
    """
    edges = defaultdict(list)

    def connect(a, b, delta=0):
        edges[a].append((b, delta))
        edges[b].append((a, delta))

    route = tuple(_narrow())
    names = [name for joins, _, _ in route for _, _, name in joins]
    names += [name for _, _, read in route for _, name in read.values()]
    masks = dict.fromkeys(names, 0)
    for (slot, axis), terms in _narrow_correction({n: {n} for n in names}).items():
        for name in terms:
            masks[name] ^= 1 << (slot + 5 * (axis == "Z"))

    epoch = defaultdict(int)

    def lip(i, s, side):
        return "lip", i, s, side, epoch[i, s, side]

    for i, patch in enumerate(life):
        if patch.prep:
            s = int(patch.prep == "Z")
            for side in (-1, 1):
                connect(lip(i, s, side), ("birth", i, s))
        else:
            # A string joining the two sides on the input port acts
            # at the output by the propagated input Pauli.
            for s, axis in enumerate("XZ"):
                pauli = frame(1 << patch.slot, axis) << (5 * s)
                connect(lip(i, s, -1), lip(i, s, 1), pauli)

    walk = iter(contacts)
    for joins, _, read in route:
        participants = {}
        for a, b, name in joins:
            c = next(walk, None)
            if c is None:
                raise ValueError("missing NARROW contact")
            participants[a], participants[b] = c.a, c.b
            s = c.axis
            for side in (-1, 1):
                connect(lip(c.a, s ^ 1, side), lip(c.b, s ^ 1, side))
            before = lip(c.a, s, 1)
            connect(before, lip(c.b, s, -1))
            epoch[c.a, s, 1] += 1
            epoch[c.b, s, -1] += 1
            after = lip(c.a, s, 1)
            connect(after, lip(c.b, s, -1))
            connect(before, after, masks[name])
        for slot, (basis, name) in read.items():
            i, s = participants[slot], int(basis == "X")
            connect(lip(i, s, -1), lip(i, s, 1), masks[name])
            for side in (-1, 1):
                connect(lip(i, s ^ 1, side), ("end", i, s ^ 1))
    for i, patch in enumerate(life):
        if not patch.read:
            for s in (0, 1):
                connect(lip(i, s, -1), lip(i, s, 1), 1 << (patch.slot + 5 * s))

    # At the initial ports the first high lip per connected component
    # fixes the same zero as the first detector in route.potentials.
    faces = {}
    components = 0
    for root in (("lip", i, s, 1, 0) for i in range(len(life)) for s in (0, 1)):
        if root in faces:
            continue
        components += 1
        faces[root] = 0
        todo = [root]
        for a in todo:
            for b, delta in edges[a]:
                value = faces[a] ^ delta
                if b not in faces:
                    faces[b] = value
                    todo.append(b)
                elif faces[b] != value:
                    raise ValueError("inconsistent logical face masks")
    if faces.keys() != edges.keys():
        raise ValueError("disconnected boundary")
    return faces, components


class _Column:
    """Provide the same indexed access as a dense decoder table."""

    def __init__(self, lookup):
        self.lookup = lookup

    def __getitem__(self, v):
        return self.lookup(v)


class CompactGeometry:
    """Decoder interface with virtual detector indices in the moving chart.

    The interval cuts[t]:cuts[t+1] reserves the entire rectangular address
    space. Its length counts potential addresses, not physical measurements.
    """

    def __init__(self, d, windows):
        if d < 3 or d % 2 == 0:
            raise ValueError("expected odd d >= 3")
        self.d = d
        self.life, self.contacts, self._rows = history(d, windows)
        self.times = len(self._rows)
        self._width = SLOTS * (d + 1)
        self._height = 2 * (d + 1)
        self._stride = self._width * self._height
        self.cuts = range(0, (self.times + 1) * self._stride, self._stride)
        self.lips = {
            (i, s, side): []
            for i in range(len(self.life))
            for s in (0, 1)
            for side in (-1, 1)
        }
        for c in self.contacts:
            self.lips[c.a, c.axis, 1].append(c)
            self.lips[c.b, c.axis, -1].append(c)
        self.faces, self.components = _faces(self.life, self.contacts)
        audit_signs(self)
        self.time = _Column(self._time)
        self.site = _Column(self._site)
        self.phi = _Column(self._phi)

    def epoch(self, i, s, side, t):
        return sum(t >= c.stop for c in self.lips[i, s, side])

    def lip(self, i, s, side, t):
        return self.faces["lip", i, s, side, self.epoch(i, s, side, t)]

    def vertex(self, t, x, y):
        """Pack a supplied detector position. No census of valid checks."""
        if not (0 <= t < self.times and 0 <= x < self._width and 0 <= y < self._height):
            raise ValueError("outside the comoving detector chart")
        return t * self._stride + y * self._width + x

    def _time(self, v):
        t = v // self._stride
        if not 0 <= t < self.times:
            raise IndexError(v)
        return t

    def _site(self, v):
        t = self._time(v)
        y, x = divmod(v % self._stride, self._width)
        p = self.d + 1
        i = self._rows[t][x // p + SLOTS * (y // p)]
        s = (x + y) % 2
        u, b = (y % p, x % p) if s else (x % p, y % p)
        if u in (0, self.d):
            for c in self.lips[i, s, 1 if u else -1]:
                if c.start <= t < c.stop:
                    return c.a, s, self.d, b // 2
            raise ValueError("detector at a disconnected seam")
        return i, s, u, b // 2

    def _phi(self, v):
        # The frame uses the joint sign from the first contraction of
        # the merged patch. Its detector taps therefore change at join,
        # while the absorbing lip itself changes epochs at the split.
        i, s, _, _ = self._site(v)
        t = self._time(v)
        k = sum(t >= c.start for c in self.lips[i, s, 1])
        return self.faces["lip", i, s, 1, k]


def geometry(d, windows):
    """Compile a NARROW schedule from walk_lake_spaced.windows."""
    return CompactGeometry(d, windows)


def audit_reference(compact, sheet, reference):
    """Compare every position, tap and face to the full signed sheet."""
    for key in ("d", "life", "contacts", "times", "lips", "faces", "components"):
        if getattr(compact, key) != getattr(reference, key):
            raise ValueError(f"disagrees with signed geometry on {key}")
    coincident = 0
    for a, b in zip(reference.cuts, reference.cuts[1:]):
        seen = set()
        for j in range(a, b):
            v = compact.vertex(*sheet.pos[j])
            if (
                compact.time[v] != reference.time[j]
                or compact.site[v] != reference.site[j]
                or compact.phi[v] != reference.phi[j]
            ):
                raise ValueError(f"detector {j} at {sheet.pos[j]} differs")
            coincident += v in seen
            seen.add(v)
    return {
        "distance": compact.d,
        "comparisons": compact.times,
        "detectors": len(sheet.pos),
        "coincident": coincident,
        "faces": len(compact.faces),
        "components": compact.components,
    }


if __name__ == "__main__":
    from .walk_lake_overlap import compile_schedule
    from .walk_lake_spaced import windows

    args = 3, 5, 4, 1
    sheet, schedule = compile_schedule(*args, timers=(1, 1, 1))
    compact = geometry(args[0], windows(*args))
    print(json.dumps(audit_reference(compact, sheet, schedule.geom), indent=2))
