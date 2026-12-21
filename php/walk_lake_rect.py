"""Sparse circuit noise for one comoving CSS rectangle at a time.

Use the same extraction gates as walk_tile and the channel law of
walk_faults._noisy. A sampled location retains its entire Pauli product,
including coincident effects in the two CSS sectors. See
docs/walking-surgery-locality.md for the signed incidence identities.
"""

from dataclasses import dataclass
from functools import lru_cache
from math import inf, log1p
from random import Random

from .walk_circuit import Site, _template, checks, data_sites, logical_sites


@dataclass(frozen=True, slots=True)
class Fault:
    """One physical fault and its raw effects before comparison selection.

    u = Cr, v = Er + Be. Both list old check centers (i,j) in units of a
    data pitch from A's origin. Odd i+j is X. Keep the seam at both ends
    here. The caller decides which comparisons exist, including terminal
    readout in the same step. x and z are flips of the full top X row
    and left Z column transported through the step, including Dr and e.
    b is the second Z column representative on a horizontal double or
    second X row representative on a vertical double, zero on a single.

    layer runs from 0 (reset) through 5 (measurement). sites are physical
    doubled coordinates relative to A's incoming origin, including the
    step displacement on translated data. op is the gate or I for idle.
    pauli is applied after the gate, or before measurement for a report
    flip. No detector or logical effect is required for a fault to appear.
    """

    u: tuple[Site, ...]
    v: tuple[Site, ...]
    x: int
    z: int
    b: int
    layer: int
    op: str
    sites: tuple[Site, ...]
    pauli: str


_PAULIS = {
    "CX": tuple(a + b for a in "IXYZ" for b in "IXYZ" if a + b != "II"),
    "I": "XYZ",
    "R": "X",
    "M": "X",
    "RX": "Z",
    "MX": "Z",
}


@lru_cache(maxsize=12)
def _kernel(d, shape, phase):
    """Tabulate the effect of either Pauli at every wire after every layer."""
    if shape not in ("single", "horizontal", "vertical"):
        raise ValueError("expected single, horizontal or vertical")
    h = 2 * d + 1 if shape == "vertical" else d
    w = 2 * d + 1 if shape == "horizontal" else d
    dy = 1 - 2 * phase
    g = _template(h, w, dy)
    data = data_sites(h, width=w)
    active = data | g.reset.keys()
    old = checks(h, width=w)
    centers = tuple((x // 2, y // 2) for x, y in old)

    def moved(q):
        return q[0] + 1, q[1] + dy

    # Pack x,z,b in the first three bits, then the u and v planes.
    # sx[q] records what an X error flips, hence uses Z checks and lines.
    sx, sz = dict.fromkeys(active, 0), dict.fromkeys(active, 0)
    for k, (q, (basis, support)) in enumerate(old.items()):
        table = sx if basis == "Z" else sz
        u = 1 << (3 + k)
        v = u << len(old)
        for p in g.contract[q]:
            table[p] ^= u
        for p in g.expand[moved(q)]:
            table[p] ^= v
        for p in support:
            table[moved(p)] ^= v

    def transport(basis, bit, dx=0, dy=0):
        # D restricts ordinary departures to old data read in the line basis.
        table = sx if basis == "Z" else sz
        for x, y in logical_sites(h, basis, width=w):
            q = x + dx, y + dy
            table[moved(q)] ^= bit
            if g.measure[q] == basis:
                table[q] ^= bit

    transport("X", 1)
    transport("Z", 2)
    if shape == "horizontal":
        transport("Z", 4, dx=2 * d + 2)
    if shape == "vertical":
        transport("X", 4, dy=2 * d + 2)

    # An X on the control also propagates to the target. A Z on the
    # target also propagates to the control. Work backwards once per gait.
    suffix = [(sx, sz)] * 6
    for layer in range(4, 0, -1):
        sx, sz = sx.copy(), sz.copy()
        for c, t in g.cx[layer - 1]:
            sx[c] ^= sx[t]
            sz[t] ^= sz[c]
        suffix[layer - 1] = sx, sz
    return g, active, data, centers, suffix


def _points(mask, centers):
    out = []
    while mask:
        bit = mask & -mask
        out.append(centers[bit.bit_length() - 1])
        mask ^= bit
    return tuple(out)


@dataclass
class _Plan:
    locations: list
    centers: tuple[Site, ...]
    suffix: list

    def fault(self, location, pauli):
        layer, op, sites = location
        sx, sz = self.suffix[layer]
        mask = 0
        for q, a in zip(sites, pauli, strict=True):
            if a in "XY":
                mask ^= sx[q]
            if a in "YZ":
                mask ^= sz[q]
        n = len(self.centers)
        return Fault(
            _points((mask >> 3) & ((1 << n) - 1), self.centers),
            _points(mask >> (3 + n), self.centers),
            mask & 1,
            (mask >> 1) & 1,
            (mask >> 2) & 1,
            layer,
            op,
            sites,
            pauli,
        )


@lru_cache(maxsize=64)
def _plan(d, shape, phase, prep, read, join, split):
    g, active, data, centers, suffix = _kernel(d, shape, phase)
    reset, measure = g.reset.copy(), g.measure.copy()
    if shape == "single":
        if join or split:
            raise ValueError("bridge requires a double")
        prep, read = (prep,), (read,)
    else:
        if (prep and not join) or (read and not split):
            raise ValueError("prepare at join and read at split")
        prep = (None, None) if prep is None else prep
        read = (None, None) if read is None else read
        if any(not isinstance(p, tuple) or len(p) != 2 for p in (prep, read)):
            raise ValueError("use (A, B) for the two patch bases")
    if any(b not in (None, "X", "Z") for b in (*prep, *read)):
        raise ValueError("use None, X or Z for each patch")

    for x, y in data:
        along = y if shape == "vertical" else x
        if along == 2 * d + 1:
            basis = "Z" if shape == "vertical" else "X"
            start, end = basis if join else None, basis if split else None
        else:
            j = int(along > 2 * d + 1)
            start, end = prep[j], read[j]
        if start:
            reset[x, y] = start
        if end:
            measure[x + 1, y + 1 - 2 * phase] = end

    locations = []
    for k, gates in enumerate((reset, *g.cx, measure)):
        if k in (0, 5):
            op = "R" if k == 0 else "M"
            for q, basis in sorted(gates.items()):
                locations.append((k, op + ("X" if basis == "X" else ""), (q,)))
            idle = active - gates.keys()
        else:
            locations.extend((k, "CX", pair) for pair in gates)
            idle = active - {q for pair in gates for q in pair}
        locations.extend((k, "I", (q,)) for q in sorted(idle))
    return _Plan(locations, centers, suffix)


class Sampler:
    """A reproducible stream of independent gate and occupied-idle channels.

    Draw geometric gaps at max(p, idle) and thin at the proposed location's
    actual rate. Carry the unspent gap across calls. This samples Bernoulli
    channels exactly once per location, even at high rates, and can bypass
    millions of quiet steps using just the two alternating plan lengths.
    """

    def __init__(self, d, p, *, seed, idle=None):
        if idle is None:
            idle = p / 10
        if not (0 <= p <= 1 and 0 <= idle <= 1):
            raise ValueError("expected channel probabilities in [0, 1]")
        self.d = d
        self._rng = Random(seed)
        peak = max(p, idle)
        self._gate = p / peak if peak else 0
        self._idle = idle / peak if peak else 0
        self._log = log1p(-peak) if peak < 1 else -inf
        self._skip = self._gap()

    def _gap(self):
        if not self._log:
            return inf
        return int(log1p(-self._rng.random()) / self._log)

    def _repeat(self, t, n, a, b):
        first = len(a.locations)
        pair = first + len(b.locations)
        size = (n // 2) * pair + (n % 2) * first
        while self._skip < size:
            k, index = divmod(self._skip, pair)
            second = index >= first
            plan = b if second else a
            loc = plan.locations[index - first if second else index]
            rate = self._idle if loc[1] == "I" else self._gate
            self._skip += 1 + self._gap()
            if rate == 1 or self._rng.random() < rate:
                pauli = self._rng.choice(_PAULIS[loc[1]])
                yield t + 2 * k + second, plan.fault(loc, pauli)
        self._skip -= size

    def sample(
        self, t, shape="single", *, prep=None, read=None, join=False, split=False
    ):
        """Sample one step. Even t moves southeast and odd t northeast.

        On a single, prep and read are each None, X or Z. On a horizontal
        (ZZ) or vertical (XX) double, use join and split for bridge reset
        and measurement, and optional (A,B) bases for simultaneous patch
        birth or retirement. A is the left or upper patch.
        """
        a = _plan(self.d, shape, t % 2, prep, read, join, split)
        if self._skip >= len(a.locations):
            self._skip -= len(a.locations)
            return []
        return [f for _, f in self._repeat(t, 1, a, a)]

    def batch(
        self, t, n, shape="single", *, prep=None, read=None, join=False, split=False
    ):
        """Yield (absolute tick, Fault) in order over [t, t+n).

        Join/prep apply only to the first tick, split/read only to the
        last. Fully consume the iterator before reusing this sampler.
        """
        if n < 0:
            raise ValueError("negative step count")
        if not n:
            return
        if n == 1:
            for f in self.sample(
                t, shape, prep=prep, read=read, join=join, split=split
            ):
                yield t, f
            return
        if join or prep:
            a = _plan(self.d, shape, t % 2, prep, None, join, False)
            yield from self._repeat(t, 1, a, a)
            t, n = t + 1, n - 1
        count = n - int(bool(split or read))
        if count:
            a = _plan(self.d, shape, t % 2, None, None, False, False)
            b = _plan(self.d, shape, 1 - t % 2, None, None, False, False)
            yield from self._repeat(t, count, a, b)
        if split or read:
            t += count
            a = _plan(self.d, shape, t % 2, None, read, False, split)
            yield from self._repeat(t, 1, a, a)
