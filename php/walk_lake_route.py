"""A physical-sheet Lake experiment for the entire moving NARROW circuit.

The compiler sees the fixed signed circuit graph once. Only the detector
site and its XOR tap enter the live automaton. Bit j of each int is an
independent experiment. No graph traversal, fault oracle, chart selection,
or early decision in the online rule. Both CSS sectors use the same cell.
"""

from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache

from .walk_ca import _minimum, _occupied, _put, _younger_down, union
from .walk_dual import WIDTH, sheet
from .walk_hierarchy import levels
from .walk_program import SLOTS, start_slots, windows
from .walk_surgery import flip


@dataclass
class Life:
    slot: int
    birth: int
    prep: str = ""
    end: int | None = None
    read: str = ""


@dataclass(frozen=True)
class Contact:
    start: int
    stop: int
    a: int
    b: int
    axis: int  # 0 horizontal ZZ, 1 vertical XX


def history(d, schedule=None):
    life = [Life(slot, 0) for slot in start_slots("NARROW", "")]
    active = {p.slot: i for i, p in enumerate(life)}
    rows, contacts = [], []
    for win in windows(d, "NARROW") if schedule is None else schedule:
        t = len(rows)
        n = win.rounds or d
        for slot, basis in win.prep.items():
            if slot in active:
                raise ValueError("slot occupied")
            active[slot] = len(life)
            life.append(Life(slot, t, basis))
        for a, b in win.joins:
            contacts.append(
                Contact(t, t + n, active[a], active[b], int(b - a == SLOTS))
            )
        rows.extend([active.copy()] * n)
        for slot, basis in win.read.items():
            p = life[active.pop(slot)]
            p.end, p.read = t + n, basis
    return life, contacts, [*rows, active]


def potentials(g):
    """Offline sign gauge. An internal path pays just its endpoint taps."""
    phi = [None] * len(g.pos)
    count = 0
    for seed in range(len(g.pos)):
        if phi[seed] is not None:
            continue
        count += 1
        phi[seed] = 0
        comp = [seed]
        for a in comp:
            for b, label in g.near[a].items():
                expected = phi[a] ^ label
                if phi[b] is None:
                    phi[b] = expected
                    comp.append(b)
                if phi[b] != expected:
                    raise ValueError("non-flat signed graph")
    return phi, count


class Geometry:
    """One coordinate per check, with distinct addresses across read/reset.

    u runs between condensing boundaries. v runs parallel to them. In the
    transposed sector the longitudinal direction is vertical on the tape.
    A joined seam folds the two staggered columns onto the high lip of a.
    """

    def __init__(self, d, g, schedule=None):
        self.d = d
        life, contacts, rows = history(d, schedule)
        self.life, self.contacts = life, contacts
        self.times = len(rows)
        assert len(rows) == g.nt + 1
        self.phi, self.components = potentials(g)
        self.site = []
        self.time = [p[0] for p in g.pos]
        self.cuts = [*g.cuts, len(g.pos)]
        # With the gauge fixed, collect the label of each absorbing face
        # between successive surgeries. All probes of that face must agree.
        self.faces = {}

        def put(key, m):
            if self.faces.setdefault(key, m) != m:
                raise ValueError(("inconsistent face", key, self.faces[key], m))

        p = d + 1
        self.lips = {
            (i, s, side): []
            for i in range(len(life))
            for s in range(2)
            for side in (-1, 1)
        }
        for c in contacts:
            self.lips[c.a, c.axis, 1].append(c)
            self.lips[c.b, c.axis, -1].append(c)
        # Key a free side by the number of completed contacts along it.
        # A split replaces the old lip. A temporal face on a newly prepared
        # or retired patch absorbs the whole patch in the opposite sector.
        for v, (t, x, y) in enumerate(g.pos):
            s = (x + y) % 2
            i = rows[t][x // p + SLOTS * (y // p)]
            a, b = (x % p, y % p) if not s else (y % p, x % p)
            u = a
            if a in (0, d):
                seam = next(
                    c for c in self.lips[i, s, 1 if a else -1] if c.start <= t < c.stop
                )
                i, u = seam.a, d
            self.site.append((i, s, u, b // 2))
            if v not in g.bound:
                continue
            tap = self.phi[v] ^ g.bound[v]
            tile = life[i]
            if u == d:
                put(
                    ("lip", i, s, 1, int(t >= seam.stop - 1) + self.epoch(i, s, 1, t)),
                    tap,
                )
                put(
                    (
                        "lip",
                        seam.b,
                        s,
                        -1,
                        int(t >= seam.stop - 1) + self.epoch(seam.b, s, -1, t),
                    ),
                    tap,
                )
                continue
            if tile.prep and tile.prep != "ZX"[s] and t <= tile.birth + 1:
                put(("birth", i, s), tap)
                continue
            if tile.read and tile.read != "ZX"[s] and t >= tile.end - 1:
                put(("end", i, s), tap)
                continue
            if u not in (1, d - 1):
                raise ValueError(("unexpected exit", v, t, x, y))
            side = -1 if u == 1 else 1
            put(("lip", i, s, side, self.epoch(i, s, side, t + 1)), tap)
        for i, tile in enumerate(life):
            for s in (0, 1):
                # At an immediately joined preparation or retirement the
                # temporal and side faces meet. There may be no bare round.
                for side in (-1, 1):
                    cs = self.lips[i, s, side]
                    for k in range(len(cs) + 1):
                        key = ("lip", i, s, side, k)
                        if key not in self.faces:
                            if k == 0 and ("birth", i, s) in self.faces:
                                put(key, self.faces["birth", i, s])
                            elif k == len(cs) and ("end", i, s) in self.faces:
                                put(key, self.faces["end", i, s])
                            else:
                                raise ValueError(("missing lip", key))
        # A one-comparison option at the input. Each color consists of
        # disjoint physical circuit links, incident on the expiring row.
        # A greedy coloring costs at most 2 * maximum degree - 1 phases.
        self.exits = {i: self.phi[i] ^ m for i, m in g.bound.items()}
        self.edges = []
        self.ncolors = 0
        for a, b in zip(self.cuts, self.cuts[1:]):
            used = defaultdict(set)
            stripes = []
            for v in range(a, b):
                for w in sorted(g.near[v]):
                    if w <= v:
                        continue
                    c = 0
                    while c in used[v] or c in used[w]:
                        c += 1
                    if c == len(stripes):
                        stripes.append([])
                    stripes[c].append((v, w))
                    used[v].add(c)
                    used[w].add(c)
            self.edges.append(stripes)
            self.ncolors = max(self.ncolors, len(stripes))

        # Reject a projection that hides a non-local graph edge.
        def physical(v):
            t, x, y = g.pos[v]
            s = (x + y) % 2
            if s:
                x, y = y, x
            return (s, t, x - x // p, y // 2)

        coord = list(map(physical, range(len(g.pos))))
        for v, near in enumerate(g.near):
            s, t, x, y = coord[v]
            for w in near:
                ss, tt, xx, yy = coord[w]
                if s != ss or max(abs(t - tt), abs(x - xx), abs(y - yy)) > 1:
                    raise ValueError(("nonlocal edge", v, w))

    def epoch(self, i, s, side, t):
        return sum(t >= c.stop for c in self.lips[i, s, side])

    def lip(self, i, s, side, t):
        return self.faces["lip", i, s, side, self.epoch(i, s, side, t)]


@lru_cache(maxsize=4)
def geometry(d):
    return Geometry(d, sheet(d, ("NARROW", False, "")))


def add(store, q, bits):
    if not bits:
        return
    store[q] = store.get(q, 0) ^ bits
    if not store[q]:
        del store[q]


class Plane:
    """Instantaneous links and absorbing faces of one coarse plane."""

    def __init__(self, geom, level, time, grace):
        self.geom = geom
        self.t = time
        self.w, self.h = level.w, level.h
        self.links = {}
        self.seams = {}
        for c in geom.contacts:
            for s in (0, 1):
                longitudinal = s == c.axis
                if c.start <= time < c.stop + (0 if longitudinal else grace):
                    if longitudinal:
                        self.seams[c.a, s] = c.b
                    elif (c.a, s, 1) in self.links or (c.b, s, -1) in self.links:
                        raise ValueError("overlapping transverse neighbors")
                    else:
                        self.links[c.a, s, 1] = c.b
                        self.links[c.b, s, -1] = c.a
        self.back = {(b, s): i for (i, s), b in self.seams.items()}

    def wall(self, q):
        i, s, u, _ = q
        if u > self.w:
            if (i, s) not in self.seams:
                return self.geom.lip(i, s, 1, self.t)
            return None
        p = self.geom.life[i]
        if p.prep and p.prep != "ZX"[s] and self.t <= p.birth:
            return self.geom.faces["birth", i, s]
        if p.read and p.read != "ZX"[s] and self.t >= p.end:
            return self.geom.faces["end", i, s]
        return None

    def neighbor(self, q, dx, dy):
        i, s, u, v = q
        if dy:
            v += dy
            if v < 0 or v >= self.h:
                if u > self.w or (i, s, dy) not in self.links:
                    return None
                i = self.links[i, s, dy]
                v %= self.h
        elif dx:
            u += dx
            if u == 0:
                if (i, s) not in self.back:
                    return None
                i, u = self.back[i, s], self.w + 1
            elif u == self.w + 1 and (i, s) not in self.seams:
                return None
            elif u == self.w + 2:
                i, u = self.seams[i, s], 1
        dest = (i, s, u, v)
        return dest if self.wall(dest) is None else None

    def clean(self, fields, arrivals, exit_at, *, trace=None):
        # A closing seam or an opposite-basis read is an absorbing wall.
        for n, field in enumerate([*fields, arrivals]):
            for q in list(field):
                mask = self.wall(q)
                if mask is not None:
                    old = field.pop(q)
                    if n in (0, 4):
                        if trace is not None:
                            if n == 4:
                                trace.edge(0, "in", None, q, 0)
                            trace.edge(
                                0, "exit", q, None, 0 if n else next(iter(old)), mask
                            )
                        exit_at(mask, old if n else union(old.values()))

    def drift(self, fields, exit_at, *, copy_center=True, trace=None):
        # Keep both inner halves drifting toward the formerly absorbing seam.
        out = [{} for _ in fields]
        odd = {}
        for k, field in enumerate(fields):
            for q, ages in field.items():
                i, s, u, _ = q
                if copy_center and k and u in (self.w // 2, self.w // 2 + 1):
                    out[k][q] = ages.copy()
                step = 0 if u > self.w else (-1 if u <= self.w // 2 else 1)
                dest = self.neighbor(q, step, 0)
                if dest is None:
                    if not k:
                        mask = self.geom.lip(i, s, step, self.t)
                        if trace is not None:
                            kind = "low" if step < 0 else "high"
                            trace.edge(0, kind, q, None, next(iter(ages)), mask)
                        exit_at(mask, union(ages.values()))
                    continue
                if not k:
                    if trace is not None:
                        trace.edge(0, "drift", q, dest, next(iter(ages)))
                    odd[dest] = odd.get(dest, 0) ^ union(ages.values())
                for age, bits in ages.items():
                    _put(out[k], dest, age, bits)
        return [_minimum(out[0], odd)] + [_minimum(f) for f in out[1:]]


def update(
    plane,
    fields,
    arrivals,
    limit,
    extra,
    *,
    timed=None,
    staggered=False,
    fresh=False,
    hops=None,
    retain_departures=False,
    trace=None,
    sub=1,
):
    """walk_ca._step with the four neighbor wires supplied by surgery."""
    old, *messages = fields
    m = list(map(_occupied, messages))
    inc = int(not extra)
    candidates, odd, up = {}, {}, {}

    def arrive(q, age, bits, src=None):
        if bits:
            if trace is not None:
                trace.edge(sub, "in" if src is None else "move", src, q, age)
            odd[q] = odd.get(q, 0) ^ bits
            _put(candidates, q, age, bits)

    for q, bits in arrivals.items():
        arrive(q, 0, bits)
    sources = {}
    timeout = limit
    for q, ages in old.items():
        limit = timeout if timed is None or q[:2] in timed else 0
        left, down = plane.neighbor(q, -1, 0), plane.neighbor(q, 0, -1)
        l = m[0].get(left, 0) | m[1].get(left, 0)
        b = m[0].get(down, 0) | m[2].get(down, 0)
        if fresh and 0 in ages:
            # New charges listen only to trails from this comparison
            # or its predecessor. Older charges use the full message field.
            l &= ~ages[0] | union(
                bits
                for j in (0, 1)
                for age, bits in messages[j].get(left, {}).items()
                if (age if hops is None else age[0]) < 2
            )
            b &= ~ages[0] | union(
                bits
                for j in (0, 2)
                for age, bits in messages[j].get(down, {}).items()
                if (age if hops is None else age[0]) < 2
            )
        if limit and l & b:
            l &= ~_younger_down(messages, left, down, l & b)
        direct = 0
        if staggered and left is not None:
            # The compressed transverse coordinate v really stands for
            # 2v + (s+u)%2. One of the two left diagonals is physically
            # adjacent. Route via the existing open links, even at a seam.
            step = 1 if (q[1] + q[2]) % 2 else -1
            dest = plane.neighbor(left, 0, step)
            direct = union(old.get(dest, {}).values())
        for age, bits in ages.items():
            a = age + inc if limit else 0
            if limit and a >= limit:
                up[q] = bits
                if trace is not None:
                    trace.edge(0, "up", q, q, a)
                continue
            if direct:
                # A direct mover emits no new trail at its old site.
                # The destination may itself move. Combine arrivals by XOR.
                arrive(dest, a, bits & direct, q)
                bits &= ~direct
            arrive(left, a, bits & l, q)
            arrive(down, a, bits & ~l & b, q)
            arrive(q, a, bits & ~(l | b), q)
            # A surviving west/south path then leaves a connected trail
            # even on substeps with no sends. Keep the charge's age.
            if not extra or retain_departures:
                _put(sources, q, a, bits)
    defects = _minimum(candidates, odd)
    for q, ages in defects.items():
        for age, bits in ages.items():
            _put(sources, q, age, bits)
    out = [defects]
    coupling = {}
    for k, (dx, dy) in enumerate(((1, 1), (1, -1), (-1, 1))):
        # A fine message can have a limited range along u. Among equally
        # young messages keep the one with the most range left.
        if hops is None:
            channel = {q: ages.copy() for q, ages in sources.items()}
        else:
            channel = {
                q: {(a, 0): b for a, b in ages.items()} for q, ages in sources.items()
            }
        for q, ages in messages[k].items():
            limit = timeout if timed is None or q[:2] in timed else 0
            votes = m[k].get(plane.neighbor(q, -dx, 0), 0) | m[k].get(
                plane.neighbor(q, 0, -dy), 0
            )
            if k == 0:
                coupling[q] = votes & m[0][q]
            for key, bits in ages.items():
                age, used = (key, 0) if hops is None else key
                if limit and age + 1 >= limit:
                    continue
                a = age + inc if limit else 0
                label = a if hops is None else (a, used)
                _put(channel, q, label, bits & (votes | coupling.get(q, 0)))
                if not extra:
                    v = plane.neighbor(q, 0, dy)
                    if v is not None:
                        _put(channel, v, label, bits)
                    if hops is None or used < hops:
                        u = plane.neighbor(q, dx, 0)
                        if u is not None:
                            _put(channel, u, a if hops is None else (a, used + 1), bits)
        out.append(_minimum(channel))
    if trace is not None:
        trace.state(sub, out)
    return out, up


class Route:
    """Clocked software model. Every tick accepts exactly one comparison."""

    def __init__(self, geom, *, timer=10, phase=0, lead=2, grace=1, micro=False):
        self.geom = geom
        self.micro = micro
        self.pending = {}
        self.layout = levels(geom.d, timer)
        self.phase, self.grace = phase, grace
        self.lag = []
        travel = 0
        for l in self.layout:
            self.lag.append(travel + lead * (l.stride - 1))
            travel += (l.timer + 2) * l.stride
        self.fields = [[{} for _ in range(4)] for _ in self.layout]
        self.inbox = [{} for _ in self.layout]
        self.pipes = [[{}, {}] for _ in self.layout]
        self.reached = [0] * len(self.layout)
        self.output = [0] * WIDTH
        self.t = 0

    def exit(self, label, bits):
        flip(self.output, label, bits)

    def inject(self, hits):
        for v, bits in hits.items():
            if (
                self.t >= self.geom.times
                or not self.geom.cuts[self.t] <= v < self.geom.cuts[self.t + 1]
            ):
                raise ValueError("input outside its comparison")
            flip(self.output, self.geom.phi[v], bits)
        if not self.micro:
            return hits
        old = self.pending
        self.pending = dict(hits)
        t = self.t - 1
        if not old:
            return {}
        rows = {**old, **hits}
        for stripe in self.geom.edges[t]:
            for a, b in stripe:
                if a in rows and b in rows:
                    v = rows[a] & rows[b]
                    rows[a] ^= v
                    rows[b] ^= v
        self.pending = {v: rows[v] for v in hits if rows[v]}
        residual = {}
        for v in old:
            if v in self.geom.exits:
                self.exit(self.geom.exits[v], rows[v])
            elif rows[v]:
                residual[v] = rows[v]
        return residual

    def push(self, hits):
        """Map detector ID to a bitset across shots of this comparison."""
        for v, bits in self.inject(hits).items():
            add(self.inbox[0], self.geom.site[v], bits)
        t = self.t - int(self.micro)
        if t < 0:
            self.t += 1
            return
        for k, l in enumerate(self.layout):
            if (t + self.phase) % l.stride:
                continue
            plane = Plane(self.geom, l, t - self.lag[k], self.grace * l.stride)
            fields = self.fields[k]
            arrivals, self.inbox[k] = self.inbox[k], {}
            self.reached[k] |= union(arrivals.values())
            plane.clean(fields, arrivals, self.exit)
            if ((t + self.phase) // l.stride) % 10 == 1:
                fields = plane.drift(fields, self.exit)
            fields, up = update(plane, fields, arrivals, l.timer, False)
            for _ in range(2):
                fields, _ = update(plane, fields, {}, l.timer, True)
            self.fields[k] = fields
            if l.timer:
                arrived, other = self.pipes[k]
                self.pipes[k] = [other, up]
                for (i, s, u, v), bits in arrived.items():
                    col, row = l.parent((u, v))
                    if u == l.w + 1:
                        col = self.layout[k + 1].w + 1
                    add(self.inbox[k + 1], (i, s, col, row), bits)
        self.t += 1

    def busy(self):
        return (
            union(self.pending.values())
            | union(union(a.values()) for f in self.fields for a in f[0].values())
            | union(union(b.values()) for b in self.inbox)
            | union(union(p.values()) for pipes in self.pipes for p in pipes)
        )

    def run(self, events):
        """Include the outgoing perfect syndrome, then a fixed clean tail."""
        end = self.geom.times + self.lag[-1] + 64 * self.layout[-1].stride
        for t in range(end):
            self.push(events.get(t, {}))
        return self.output, self.busy()


def batch(geom, cases, **params):
    """(detectors, observable mask) per shot. Keep truth out of Route."""
    events = defaultdict(dict)
    correct = [0] * WIDTH
    for i, (group, mask) in enumerate(cases):
        for v in group:
            add(events[geom.time[v]], v, 1 << i)
        flip(correct, mask, 1 << i)
    ca = Route(geom, **params)
    result, busy = ca.run(events)
    wrong = union(x ^ y for x, y in zip(result, correct))
    return wrong, busy, ca
