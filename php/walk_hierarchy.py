"""A spatial hierarchy on a walking, rotated, closed memory.

Use one bit of each Python integer per independent shot. Each local register
is indexed by a fixed *patch* address, with x=1..w and y=0..h-1. The RTL
moves the registers in lab coordinates. The clock never depends on a shot.
"""

from dataclasses import asdict, dataclass
from functools import lru_cache
from itertools import groupby

import numpy as np

from .walk_bottom_local import color, neighbors
from .walk_ca import _occupied, _step, union


@dataclass(frozen=True)
class Level:
    w: int
    h: int
    stride: int
    timer: int

    @property
    def sites(self):
        return [(x, y) for x in range(1, self.w + 1) for y in range(self.h)]

    @property
    def bits(self):
        # One stored bit per in-flight promotion per child firing (two
        # slots), one inbox in each parent. Closed-memory cut gauge only.
        return 4 * max(1, self.timer.bit_length()) + 2 * bool(self.timer) + (self.stride > 1)

    def parent(self, q):
        x, y = q
        return ((self.w + 3) // 4 + (x - 1 - self.w // 2) // 2 + 1, y // 2)


def levels(d, timer=10):
    if d < 5 or d % 2 == 0 or timer < 2:
        raise ValueError("odd distance >=5 and timer >=2 required")
    w, h, s = d - 1, (d + 1) // 2, 1
    out = []
    while w > 2:
        out.append(Level(w, h, s, timer))
        w, h, s = 2 * ((w + 3) // 4), (h + 1) // 2, s * 2
    return out + [Level(w, h, s, 0)]


@lru_cache(maxsize=64)
def stencil(d, gait, phase):
    """Two-tick spacetime filter, compiled into disjoint link colors."""
    nodes = [
        (phase + t, x, 2 * y + (x % 2 == 0))
        for t in range(3)
        for x in range(1, d)
        for y in range((d + 1) // 2)
    ]
    n = len(nodes) // 3
    ix = {v: i for i, v in enumerate(nodes)}
    adj = [neighbors(d, gait, v) for v in nodes]
    deg = [tuple(ix[u] for u in a if u in ix) for a in adj[: 2 * n]]
    one, two, hints = [], [], []
    for i, v in enumerate(nodes[:n]):
        for u in adj[i]:
            if u in ix and i < ix[u]:
                one.append((color(v, u), i, ix[u]))
        for u in set().union(*(neighbors(d, gait, k) for k in adj[i])) - adj[i]:
            if u not in ix or i >= ix[u]:
                continue
            j = ix[u]
            if abs(v[1] - u[1]) == 2 and v[1] in (1, d - 1):
                hints.append((i, j))
                if j < n:
                    hints.append((i + n, j + n))
            if j < n and abs(v[1] - u[1]) == 2 and u[1] in (1, d - 1):
                hints.extend(((j, i), (j + n, i + n)))
            if j < n or v[1] not in (1, d - 1):
                two.append((color(v, u), i, j))

    def groups(links):
        return [[(i, j) for _, i, j in g] for _, g in groupby(sorted(links), key=lambda e: e[0])]

    return deg, groups(one), groups(two), hints


class Filter:
    def __init__(self, d, gait, exit_width):
        if exit_width not in (1, 2) or gait not in ("walk", "cross"):
            raise ValueError("invalid filter configuration")
        self.d, self.gait, self.exit_width = d, gait, exit_width
        self.n = (d * d - 1) // 2
        self.q = [0] * (2 * self.n)
        self.rim = self.q.copy()

    def push(self, t, hits):
        n, d = self.n, self.d
        deg, one, two, hints = stencil(d, self.gait, t % 2)
        if len(hits) != n:
            raise ValueError("one hit mask for every check")
        q = self.q + hits
        rim = self.rim + [0] * n
        single, few = [0] * (2 * n), [0] * (2 * n)
        for i, links in enumerate(deg):
            if q[i]:
                a = b = c = 0
                for j in links:
                    c |= b & q[j]
                    b |= a & q[j]
                    a |= q[j]
                single[i], few[i] = ~b, ~c
        for i, j in hints:
            rim[j] |= q[i] & q[j]
        for votes, groups in ((single, one), (few, one), (None, one), (None, two)):
            for edges in groups:
                for i, j in edges:
                    pair = q[i] & q[j]
                    if votes is not None:
                        pair &= votes[i] | votes[j]
                    q[i] ^= pair
                    q[j] ^= pair
        self.q = q[n:]
        self.rim = [a & b for a, b in zip(rim[n:], self.q)]
        cut = 0
        promoted = {}
        for i, m in enumerate(q[:n]):
            if not m:
                continue
            x, y = divmod(i, (d + 1) // 2)
            x += 1
            mark = m & rim[i]
            if x == d - 3:
                cut ^= mark
            m ^= mark
            if min(x, d - x) <= self.exit_width:
                if x > d // 2:
                    cut ^= m
            elif m:
                promoted[x, y] = m
        return promoted, cut


def split(fields, w):
    """Outward drift towards the two physical exits on this scale."""
    out = [{} for _ in fields]
    cut = 0
    for k, field in enumerate(fields):
        for (x, y), ages in field.items():
            if k and x in (w // 2, w // 2 + 1):
                out[k][x, y] = ages
            dest = x + (1 if x > w // 2 else -1)
            if 0 < dest <= w:
                out[k][dest, y] = ages
            elif not k and dest > w:
                cut ^= union(ages.values())
    return out, cut


def points(masks):
    return [[x - 1, y] for (x, y), v in sorted(masks.items()) if v & 1]


class Hierarchy:
    def __init__(self, d, *, timer=10, gait="walk", exit_width=1):
        self.d = d
        self.layout = levels(d, timer)
        self.bottom = Filter(d, gait, exit_width)
        self.fields = [[{} for _ in range(4)] for _ in self.layout]
        self.inbox = [{} for _ in self.layout]
        self.pipes = [[{}, {}] for _ in self.layout]
        self.t = self.cut = 0
        self.reached = [0] * len(self.layout)

    def push(self, hits, trace=False):
        t = self.t
        inputs, flip = self.bottom.push(t, hits)
        self.cut ^= flip
        return self.advance(inputs, union(self.bottom.q), hits if trace else None)

    def advance(self, inputs, busy=0, hits=None):
        """One clock of the hierarchy given the filter output."""
        t = self.t
        trace = hits is not None
        self.inbox[0] = inputs
        info = []
        for k, l in enumerate(self.layout):
            fire = t % l.stride == 0
            shift = fire and (t // l.stride) % 10 == 1
            incoming, up = {}, {}
            fields = self.fields[k]
            if fire:
                incoming, self.inbox[k] = self.inbox[k], {}
                self.reached[k] |= union(incoming.values())
                if shift:
                    fields, flip = split(fields, l.w)
                    self.cut ^= flip
                for sub in range(3):
                    fields, leaving, unused = _step(
                        fields,
                        {} if sub else incoming,
                        l.w + 1,
                        False,
                        l.timer or None,
                        bool(sub),
                        True,
                        height=l.h,
                    )
                    assert not unused
                    if not sub:
                        up = leaving
                self.fields[k] = fields
                if l.timer:
                    # One slot per child firing, delay = parent stride.
                    arrived, other = self.pipes[k]
                    self.pipes[k] = [other, up]
                    inbox = self.inbox[k + 1]
                    for q, m in arrived.items():
                        p = l.parent(q)
                        inbox[p] = inbox.get(p, 0) ^ m
                        if not inbox[p]:
                            del inbox[p]
            charges = _occupied(fields[0])
            busy |= union(charges.values()) | union(self.inbox[k].values())
            for pipe in self.pipes[k]:
                busy |= union(pipe.values())
            if trace:
                info.append(
                    dict(
                        fire=fire,
                        shift=shift,
                        charge=points(charges),
                        message=points(
                            {q: 1 for f in fields[1:] for q, v in _occupied(f).items() if v & 1}
                        ),
                        incoming=points(incoming),
                        up=points(up),
                        flight=sum(len(points(p)) for p in self.pipes[k]),
                        pending=len(points(self.inbox[k])),
                    )
                )
        self.t += 1
        if not trace:
            return busy
        cells = self.layout[0].sites
        bottom = {q: a | b for q, a, b in zip(cells, self.bottom.q, self.bottom.q[len(cells) :])}
        return busy, dict(
            t=t,
            hits=points(dict(zip(cells, hits))),
            bottom=points(bottom),
            cut=self.cut & 1,
            levels=info,
        )


def packed(phi):
    bits = np.packbits(phi, axis=0, bitorder="little").transpose(1, 2, 3, 0)
    for row in bits:
        yield [int.from_bytes(b, "little") for b in row.reshape(-1, bits.shape[-1])]


def unpack(bits, n):
    return np.unpackbits(
        np.frombuffer(bits.to_bytes((n + 7) // 8, "little"), np.uint8), bitorder="little", count=n
    ).view(bool)


def deadline(layout, last):
    """Last possible clearing tick for a closed input ending at last.

    A collision may keep the youngest charge, never a younger one. Use
    latest possible expiry, two slots of transit, then round up to the
    parent's next firing. A final outward shift must be strictly later
    than the last intake since that shift precedes arrival.
    """
    t = last + 2
    for child, parent in zip(layout, layout[1:]):
        t += child.timer * child.stride + parent.stride
        t += (-t) % parent.stride
    s = layout[-1].stride
    assert layout[-1].w == 2
    return t + 1 + (s - t - 1) % (10 * s)


def trace(phi, truth, title, note, **opts):
    d = phi.shape[1] + 1
    ca = Hierarchy(d, **opts)
    frames = []
    for hits in packed(phi[None]):
        busy, frame = ca.push(hits, True)
        frames.append(frame)
    for _ in range(ca.t, deadline(ca.layout, ca.t - 1) + 1):
        if not busy:
            break
        busy, frame = ca.push([0] * ca.bottom.n, True)
        frames.append(frame)
    return dict(
        d=d,
        circumference=2 * d + 2,
        title=title,
        note=note,
        truth=int(truth),
        levels=[asdict(l) for l in ca.layout],
        frames=frames,
        end=len(phi) - 1,
        unfinished=bool(busy),
    )


def run(phi, **opts):
    n, t, w, h = phi.shape
    d = w + 1
    assert h == (d + 1) // 2 and t > 0
    ca = Hierarchy(d, **opts)
    for hits in packed(phi):
        busy = ca.push(hits)
    tails = [busy.bit_count()]
    for _ in range(ca.t, deadline(ca.layout, ca.t - 1) + 1):
        if not busy:
            break
        busy = ca.push([0] * ca.bottom.n)
        tails.append(busy.bit_count())
    return unpack(ca.cut, n), unpack(busy, n), [m.bit_count() for m in ca.reached], tails
