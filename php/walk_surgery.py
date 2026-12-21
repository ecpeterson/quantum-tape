"""Local cancellation through the birth and retirement of a moving ZZ seam.

All graph compilation is independent of shots. Runtime input is one comparison
slice per clock. Python integer bits are parallel independent simulation lanes.
The live meter and the closed output tests use different end conditions.
"""

from dataclasses import dataclass

import stim

from .walk_ca import Schedule, _drift, _step, union
from .walk_faults import _noisy
from .walk_head import parity_head
from .walk_prefix import prefix
from .walk_ring import Ring
from .walk_surgery_distance import _edges


def noisy(circuit, p):
    """Same per-location channels as a factory lap, including occupied idles."""
    if not 0 < p <= 0.1:
        raise ValueError("expected positive noise rate up to 0.1")
    gates, annotations = [], []
    remaining = circuit.num_measurements
    for op in circuit:
        if op.name in ("DETECTOR", "OBSERVABLE_INCLUDE"):
            args = str(op).split(" rec")[0]
            refs = [f"rec[{m.value - remaining}]" for m in op.targets_copy()]
            annotations.append(" ".join([args, *refs]))
        elif op.name != "QUBIT_COORDS":
            gates.append(str(op))
            if op.name in ("M", "MX"):
                remaining -= len(op.targets_copy())
    lines, _ = _noisy(gates, p, p / 10, [], None, [])
    return stim.Circuit("\n".join(lines + annotations))


def color(a, b):
    """Disjoint parallel edges, also at the two staggered seam columns."""
    _t, x, y = a
    dt, dx, dy = tuple(v - u for u, v in zip(a, b))
    stripe = 0 if dt else (x // dx if dx else y // dy) % 2
    return dt, dx, dy, stripe


@dataclass
class Slice:
    sites: list
    unit: list
    double: list


class Geometry:
    """Compile the signed detector graph to per-site tables.

    Gauge away internal edge labels. In ZZ bit order (1,2,4) the boundary
    masks are 1 at the old inner lips, 0 at the new lips, 2 and 4 outside.
    Verify the anchoring and locality of the edges on each actual circuit.
    """

    def __init__(self, d, trial):
        if d < 5 or trial not in ("live", "ZZ", "XX", "XZ"):
            raise ValueError("use d >= 5 and live, ZZ, XX or XZ")
        r = self.ring = Ring(d)
        self.trial = trial
        self.live = trial == "live"
        self.circuit = c = (
            prefix(r, d) if self.live else parity_head(d, trial[0], readout=trial[1], **r.head_args)
        )
        self.n = c.num_observables
        self.nt = r.before + d if self.live else r.steps + 1
        self.xx = trial == "XX"
        self.outside = (2, 4) if trial == "ZZ" else (0, 0)
        self.inner = (int(trial in ("live", "ZZ")), int(trial == "XZ"))
        self._compile()

    def _boundary(self, a):
        t, x, j = self.pos[a]
        d = self.ring.distance
        if self.xx:
            return int(j == 1)
        if x in (1, 2 * d):
            return self.outside[x == 2 * d]
        if self.live and t == self.nt - 1:
            return 0
        return self.inner[t >= self.ring.before + d - 1]

    def _compile(self):
        """Share the same signed compiler across single and successive surgeries."""
        r, c = self.ring, self.circuit
        self.pos = {
            i: (int(t), int(x - t) % r.width // 2, int(y - t % 2) // 2)
            for i, (x, y, t, b) in c.get_detector_coordinates().items()
            if b == self.xx
        }
        edges, _ = _edges(c, "X" if self.xx else "Z")
        self.signatures = {}
        self.adj = adj = {v: set() for v in self.pos}
        bound = {}
        for a, b, m in edges:
            vs = (a,) if b < 0 else (b, a)
            if a < 0 or self.signatures.setdefault(vs, m) != m:
                raise ValueError("ambiguous projected fault")
            if b < 0:
                bound[a] = m
            else:
                dt, dx, dy = (abs(i - j) for i, j in zip(self.pos[a], self.pos[b]))
                if dt > 1 or dx + dy > 2:
                    raise ValueError("long fault edge")
                adj[a].add(b)
                adj[b].add(a)
        # Anchor each connected piece, including any idle spectator patch.
        self.gauge = phi = {v: m ^ self._boundary(v) for v, m in bound.items()}
        todo = list(phi)
        while todo:
            a = todo.pop()
            for b in adj[a]:
                label = phi[a] ^ self.signatures[min(a, b), max(a, b)]
                if b not in phi:
                    todo.append(b)
                if phi.setdefault(b, label) != label:
                    raise ValueError("inconsistent internal edge")
        if phi.keys() != adj.keys():
            raise ValueError("disconnected sector")
        self.bound = {v: m ^ phi[v] for v, m in bound.items()}
        self.slices = [Slice([], [], []) for _ in range(self.nt)]
        self.exit = {}
        for a, near in adj.items():
            t = self.pos[a][0]
            if a in bound:
                self.exit[a] = self.bound[a]
            else:
                options = {self.bound[b] for b in near if b in bound}
                if len(options) > 1:
                    raise ValueError("ambiguous two-edge exit")
                if options:
                    self.exit[a] = options.pop()
            row = self.slices[t]
            row.sites.append(a)
            two = set().union(*(adj[b] for b in near)) - near - {a}
            for group, ends in ((row.unit, near), (row.double, two)):
                for b in ends:
                    if self.pos[b] > self.pos[a]:
                        group.append((color(self.pos[a], self.pos[b]), a, b))
        for row in self.slices:
            for group in (row.unit, row.double):
                group.sort()


def flip(words, mask, bits):
    while mask:
        words[mask.bit_length() - 1] ^= bits
        mask &= (1 << (mask.bit_length() - 1)) - 1


class Front:
    """Three detector slices. Never connect sites via a common boundary."""

    def __init__(self, g):
        self.g = g
        self.q = {}
        self.hints = {}
        self.pred = [0] * g.n
        self.promoted = 0

    def push(self, t, events):
        """Push events at time t. Return the unpaired events from t-2."""
        g, q = self.g, self.q
        for a, bits in events.items():
            if bits:
                q[a] = bits
                flip(self.pred, g.gauge[a], bits)
        if t < 2 or not q:
            return {}
        row = g.slices[t - 2]
        counts = {}
        for v in q:
            if g.pos[v][0] == t:
                continue
            one = two = three = 0
            for u in g.adj[v]:
                b = q.get(u, 0)
                three |= two & b
                two |= one & b
                one |= b
            counts[v] = (two, three)
        candidates = [(a, b) for _, a, b in row.unit if a in q and b in q]
        for i in range(3):
            for a, b in candidates:
                take = q[a] & q[b]
                if not take:
                    continue
                if i < 2:
                    take &= ~(counts[a][i] & counts[b][i])
                if not take:
                    continue
                q[a] ^= take
                q[b] ^= take
                # If a-b swallowed a possible boundary hit a, the alternative
                # explanation a->edge, b-c is a valid exit hint for c.
                for u, v in ((a, b), (b, a)):
                    if u in g.bound:
                        m = g.bound[u]
                        for c in g.adj[v]:
                            hit = take & q.get(c, 0)
                            if hit:
                                hint = self.hints.setdefault(c, {})
                                hint[m] = hint.get(m, 0) | hit
        for _, a, b in row.double:
            if a not in q or b not in q:
                continue
            take = q[a] & q[b]
            if a in g.bound and g.pos[b][0] != t - 2:
                if take:
                    m = g.bound[a]
                    hint = self.hints.setdefault(b, {})
                    hint[m] = hint.get(m, 0) | take
                continue
            q[a] ^= take
            q[b] ^= take
        out = {}
        for a in row.sites:
            bits = q.pop(a, 0)
            if not bits:
                continue
            for m, hint in sorted(self.hints.get(a, {}).items()):
                flip(self.pred, m, bits & hint)
                bits &= ~hint
            if a in g.exit:
                flip(self.pred, g.exit[a], bits)
            elif bits:
                out[a] = bits
                self.promoted |= bits
        self.q = {v: b for v, b in q.items() if b}
        self.hints = {v: h for v, h in self.hints.items() if v in self.q}
        return out


class Stack:
    """The timed layers above Front, with two delayed changes of boundary.

    In Z each layer sees two patches, a joined rectangle, then two patches.
    Before/after absorption on the inner boundary has a different label.
    In X the physical rule already handles the enlarged checks. Route its
    remaining promotions in two separate rectangles with a common XX sign.
    """

    def __init__(self, g, depth=5):
        self.g = g
        self.d = g.ring.distance
        self.clock = Schedule(
            tuple(4 << i for i in range(depth - 1)), split_phase=1, prefer_young=True
        )
        self.layers = [[{}, {}, {}, {}] for _ in self.clock.timers]
        # A lone event has spent 2,6,14,30 clocks at promotion. Delay
        # formation by up to that much again, capped at the nearer time
        # boundary. A late lone charge must not run back into the old lip.
        self.travel = [2 + dt // 2 for dt in self.clock.cuts[:-1]]
        self.lags = [t + min(t, (self.d + 1) // 2) for t in self.travel]
        self.pred = [0] * g.n

    def push(self, t, promoted):
        g, d = self.g, self.d
        cells = {}
        for a, bits in promoted.items():
            _, x, j = g.pos[a]
            if g.xx:
                q = (d - j if x <= d else d + j, (x % (d + 1)) // 2)
            else:
                q = (x - int(x > d), j // 2)
            cells[q] = cells.get(q, 0) ^ bits
        for sub in range(1 + self.clock.extra_moves):
            arriving = {} if sub else cells
            for k, fields in enumerate(self.layers):
                age = t - g.ring.before - self.lags[k]
                joined = not g.xx and age >= 0 and (g.live or age < d)
                inner = 1 if g.xx else g.inner[age >= d]
                if not sub and not g.live and not g.xx and age == d:
                    # The seam is a sink again. Absorb charges parked on
                    # it and remove the retired sites' attraction messages.
                    for i, field in enumerate(fields):
                        for q in [q for q in field if q[0] == d]:
                            bits = union(field.pop(q).values())
                            if not i:
                                flip(self.pred, inner, bits)
                if not sub and self.clock.splitting(t):
                    for (x, _), ages in fields[0].items():
                        if x in (1, 2 * d - 1):
                            flip(self.pred, g.outside[x > 1], union(ages.values()))
                    fields, absorbed = _drift(fields, d, joined)
                    flip(self.pred, inner, absorbed)
                limit = self.clock.timers[k] if k + 1 < len(self.layers) else None
                fields, arriving, absorbed = _step(
                    fields, arriving, d, joined, limit, bool(sub), True
                )
                flip(self.pred, inner, absorbed)
                self.layers[k] = fields

    def occupied(self):
        return union(
            union(ages.values()) for charges, *_ in self.layers for ages in charges.values()
        )


class Decoder:
    """Local streamed corrections. A live run never ingests a split detector."""

    def __init__(self, g):
        self.g = g
        self.front = Front(g)
        self.stack = Stack(g)
        self.t = 0

    def push(self, events):
        if self.t >= self.g.nt:
            raise ValueError("past last input")
        if any(self.g.pos[a][0] != self.t for a in events):
            raise ValueError("wrong detector slice")
        self._clock(events)

    def _clock(self, events):
        self.stack.push(self.t, self.front.push(self.t, events))
        self.t += 1

    def finish(self):
        g = self.g
        if self.t != g.nt:
            raise ValueError("incomplete stream")
        self._clock({})
        self._clock({})
        if g.live:
            # Once all layers joined, every future termination is unmarked.
            # This models a free time boundary and *only* answers incoming ZZ.
            for t in range(self.t, g.ring.before + self.stack.lags[-1]):
                self.stack.push(t, {})
            pending = 0
        else:
            pending = self.stack.occupied()
            for t in range(self.t, self.t + 30 * g.ring.distance + self.stack.lags[-1]):
                if not pending:
                    break
                self.stack.push(t, {})
                pending = self.stack.occupied()
        return [x ^ y for x, y in zip(self.front.pred, self.stack.pred)], pending


def decode(g, words):
    decoder = Decoder(g)
    for row in g.slices:
        decoder.push({v: words[v] for v in row.sites if words[v]})
    pred, pending = decoder.finish()
    return pred, pending, decoder.front.promoted
