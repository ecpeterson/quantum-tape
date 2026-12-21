"""One stream for overlapping pairs of moving surface-code patches.

Geometry masks are an audit representation in the order of Stim observables.
Only raw measurement and detector bits, never simulated faults, are inputs.
"""

from .walk_ca import _drift, _step, union
from .walk_sequence import circuit, layout
from .walk_surgery import Front, Geometry, Stack, flip


class CarryGeometry(Geometry):
    """Compile local links including the seam formed with the next partner."""

    def __init__(self, d, trial="ZZ", pairs=(0, 1, 0), **options):
        if d < 5 or trial not in ("ZZ", "XX", "XZ"):
            raise ValueError("expected d >= 5 and ZZ, XX or XZ")
        r = self.ring = layout(d, pairs, **options)
        if r.prefix is not None:
            raise ValueError("use the continuous schedule, including the split")
        self.active_slots = r.slots
        self.trial = trial
        self.xx = trial == "XX"
        self.live = False
        self.circuit = circuit(d, r.pairs, basis=trial[0], readout=trial[1], **options)
        self.n = self.circuit.num_observables
        self.nt = r.steps + 1
        self._compile()

    def lip(self, i, t):
        """Mask where a Z check chain ends at interface i on round t."""
        r = self.ring
        out = ((1 << i) - 1) << len(r.pairs) if self.trial == "ZZ" else 0
        for k, (p, start) in enumerate(zip(r.pairs, r.starts)):
            if i == p + 1 and (t < start + r.distance - 1) == (self.trial == "ZZ"):
                out |= 1 << k
        return out

    def _boundary(self, a):
        t, x, j = self.pos[a]
        if self.xx:
            return int(j == 1)
        i = (x + (self.ring.distance + 1) // 2) // (self.ring.distance + 1)
        return self.lip(i, t)

    def upper(self, i, now, t):
        return self.lip(i, now + self.ring.distance - 1)

    def site(self, a):
        """Fold two staggered seam columns only at promotion to the automaton."""
        _, x, j = self.pos[a]
        d = self.ring.distance
        slot, col = divmod(x, d + 1)
        if self.xx:
            return (slot * d + d - j, col // 2)
        return (x - slot, j // 2)


class TapeStack(Stack):
    """CA on a strip. Each layer follows its own delayed copy of the joins.

    A local component is either a single patch (first half of an unjoined
    pair) or a merged pair. Translation into that local coordinate system
    lets us use exactly the existing CA step, including across partner changes.
    """

    def __init__(self, g, depth=5):
        super().__init__(g, depth)
        r = g.ring
        self.active = (
            {}
            if g.xx
            else {start + j: p for start, p in zip(r.starts, r.pairs) for j in range(self.d)}
        )

    def _component(self, x, partner):
        p = (x - 1) // self.d
        return p - 1 if partner is not None and p == partner + 1 else p

    def tick_layer(self, t, k, sub, arriving):
        g, d = self.g, self.d
        now = t - self.lags[k]
        partner = self.active.get(now)
        parts = {}

        def absorb(i, bits):
            if bits:
                m = 1 if g.xx else g.upper(i, now, t)
                flip(self.pred, m, bits)

        # Expire an old seam even when another seam opens on this clock.
        # Its charges go to the post-split boundary. Remove its messages.
        for field_id, field in enumerate([*self.layers[k], arriving]):
            for (x, y), value in field.items():
                if x % d == 0 and x // d - 1 != partner:
                    if field_id == 0:
                        absorb(x // d, union(value.values()))
                    if field_id == 4:
                        absorb(x // d, value)
                    continue
                p = self._component(x, partner)
                if p not in parts:
                    parts[p] = [{}, {}, {}, {}, {}]
                parts[p][field_id][x - p * d, y] = value
        placed = [{}, {}, {}, {}, {}]
        limit = self.clock.timers[k] if k + 1 < len(self.layers) else None
        for p, (*fields, incoming) in parts.items():
            joined = p == partner
            if not sub and self.clock.splitting(t):
                if not g.xx:
                    for (x, _), ages in fields[0].items():
                        if x == 1:
                            absorb(p, union(ages.values()))
                        if x == 2 * d - 1:
                            absorb(p + 2, union(ages.values()))
                fields, exits = _drift(fields, d, joined)
                absorb(p + 1, exits)
            fields, up, exits = _step(fields, incoming, d, joined, limit, bool(sub), True)
            absorb(p + 1, exits)
            for dest, src in zip(placed, [*fields, up], strict=True):
                for (x, y), value in src.items():
                    dest[x + p * d, y] = value
        self.layers[k] = placed[:4]
        return placed[4]

    def push(self, t, promoted):
        cells = {}
        for a, bits in promoted.items():
            q = self.g.site(a)
            cells[q] = cells.get(q, 0) ^ bits
        for sub in range(self.clock.extra_moves + 1):
            arriving = cells if not sub else {}
            for k in range(len(self.layers)):
                arriving = self.tick_layer(t, k, sub, arriving)


class RegisterGeometry:
    """Static audit masks compiled to a cyclic bank of result slots.

    The upper bits are per-patch Z frame changes. The lower bits label
    surgeries that can be pending while a local hint is in flight.
    """

    def __init__(self, g, lag):
        if g.trial != "ZZ":
            raise ValueError("the reusable result bank measures ZZ on Z inputs")
        r = self.ring = g.ring
        self.xx = False
        self.pos, self.adj, self.slices, self.site = g.pos, g.adj, g.slices, g.site
        self.nt = g.nt
        self.lag = lag
        # A hint given by a site in slice s can affect an exit between
        # s and s+4. Leave that much space between reuses of the same bit.
        period = min((b - a for a, b in zip(r.starts, r.starts[1:])), default=r.pitch)
        # For a hit at h, hint sources lie in [h-2,h+1]. If a seam's
        # labels can change within those three clocks, the two ends must
        # include identical future tags so that the later lip wins ties.
        overlap = r.distance - 2 <= 3
        last_pre = {s + 1 for s in r.starts} if overlap else set()
        self.bank = (lag + (7 if overlap else 4) + period - 1) // period
        self.n = self.bank + r.slots
        self.windows = [
            tuple(
                (j, 1 << (j % self.bank))
                for j, start in enumerate(r.starts)
                if start <= t + 4 + (3 if t in last_pre else 0) and t < start + lag
            )
            for t in range(g.nt + lag + 5)
        ]
        if any(len({s for _, s in window}) != len(window) for window in self.windows):
            raise ValueError("aliased parity slots")

        def compile_mask(mask, t):
            return ((mask >> len(r.pairs)) << self.bank) | sum(
                bit for j, bit in self.windows[t] if mask >> j & 1
            )

        self.gauge = {v: compile_mask(m, g.pos[v][0]) for v, m in g.gauge.items()}
        self.bound = {v: compile_mask(m, g.pos[v][0]) for v, m in g.bound.items()}
        self.exit = {v: compile_mask(m, g.pos[v][0]) for v, m in g.exit.items()}

    def upper(self, i, now, t):
        r = self.ring
        out = ((1 << i) - 1) << self.bank
        if t < len(self.windows):
            for j, bit in self.windows[t]:
                if r.pairs[j] + 1 == i and now < r.starts[j]:
                    out |= bit
        return out


class Carry:
    """Advance once per physical comparison. A returned decision is permanent.

    A full-record version checks each committed sign against the terminal
    correction. The streaming Z version recycles its slot as the tape runs.
    """

    def __init__(self, g, *, reuse=True):
        self.g = g
        self.t = 0
        self.reuse = reuse and g.trial == "ZZ"
        self.stack = TapeStack(g)
        self.lag = max(6, self.stack.lags[-1])
        self.compiled = RegisterGeometry(g, self.lag) if self.reuse else g
        self.front = Front(self.compiled)
        self.stack.g = self.compiled
        self.stack.pred = self.front.pred
        self.frame = self.front.pred
        self.offset = (
            self.compiled.bank if self.reuse else (len(g.ring.pairs) if g.trial == "ZZ" else 0)
        )
        self.start = {a: j for j, a in enumerate(g.ring.starts)} if g.trial == "ZZ" else {}
        self.deadline = {t + self.lag - 1: j for t, j in self.start.items()}
        self.up = {}
        self.last = self.g.nt + 2 + 30 * g.ring.distance + self.lag

    def slot(self, j):
        return j % self.offset if self.reuse else j

    def clock(self, events):
        """Process a physical slice or a single terminal drain tick."""
        t = self.t
        if any(self.g.pos[a][0] != t for a in events):
            raise ValueError("wrong detector slice")
        if t in self.start and self.reuse:
            j = self.start[t]
            a = self.offset + self.g.ring.pairs[j]
            self.frame[self.slot(j)] = self.frame[a] ^ self.frame[a + 1]
        self.up = self.front.push(t, events) if t < self.g.nt + 2 else {}
        self.stack.push(t, self.up)
        self.t += 1
        if t in self.deadline:
            j = self.deadline[t]
            return j, self.frame[self.slot(j)]
        return None

    def drained(self):
        return self.t >= max(self.g.nt + 2, max(self.deadline, default=-1) + 1) and (
            self.t == self.last or not self.stack.occupied()
        )

    def finish(self):
        if self.t != self.g.nt:
            raise ValueError("incomplete detector stream")
        emitted = []
        while not self.drained():
            result = self.clock({})
            if result is not None:
                emitted.append(result)
        return emitted, self.frame[self.offset :], self.stack.occupied()


def replay(g, words, *, reuse=True):
    """Host-side recorder. Emitted decisions never feed back into the model."""
    decoder = Carry(g, reuse=reuse)
    emitted = []
    for row in g.slices:
        result = decoder.clock({a: words[a] for a in row.sites if words[a]})
        if result is not None:
            emitted.append(result)
    tail, out, pending = decoder.finish()
    signs = [b for j, b in emitted + tail] + out
    if not decoder.reuse and signs != decoder.frame:
        raise ValueError("correction changed after commit")
    return signs, pending, decoder.front.promoted
