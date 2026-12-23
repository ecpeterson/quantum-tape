"""Live signed interface for padded CSS instruments, with local high-lip charts."""

from collections import defaultdict
from dataclasses import asdict

from .walk_lake_compact import _Column
from .walk_lake_overlap import Decoder, Stage
from .walk_lake_patient import Calendar
from .walk_lake_rect import PARKED, Sampler, _plan
from .walk_lake_route import Contact, Life


def wire(i, s):
    return 1 << (3 * i + s)


def meter(c):
    return wire(c.a, 2)


def parity(word, mask):
    return (word & mask).bit_count() & 1


class LocalGeometry:
    def __init__(self, d):
        self.d = d
        self.resident = False
        self.life, self.contacts, self.faces = [], [], {}
        self.time = _Column(lambda v: v[0])
        self.site = _Column(lambda v: v[1:])
        self.phi = _Column(self.entry)

    def entry(self, v):
        _, i, s, _, _ = v
        for c in self.contacts:
            if (i, s) == (c.a, c.axis):
                return wire(c.b, s)
        return 0

    def lip(self, i, s, side, t):
        for c in self.contacts:
            if i not in (c.a, c.b):
                continue
            a, b = wire(c.a, s), wire(c.b, s)
            if s != c.axis:
                return a if side < 0 else 0
            if (i == c.a) == (side > 0):
                return b ^ (meter(c) if t < c.stop else 0)
            return a ^ b if side < 0 else 0
        return wire(i, s) if side < 0 else 0


class _ResidentSplit(Stage):
    """At the L1 split settle isolated seam charges by their existing age."""

    def clean(self, fields, arrivals, exit_at, *, trace=None):
        for c in self.geom.contacts:
            if c.stop != self.t or c.axis != 1 or c.stop - c.start != 2 * self.geom.d + 2:
                continue
            # L1 opens at J+2*delay. At the pre-motion cut t=S+delay
            # the L1 birth tick is t-1-age. Settle a seam resident on
            # the old edge if born before the first open gait finished.
            # This includes older charges that drifted onto the seam.
            delay = self.t - self.birth_time
            threshold = c.stop - c.start - delay - 2
            for q, ages in list(fields[0].items()):
                if q[:3] != (c.a, c.axis, self.geom.d):
                    continue
                mask = self.geom.lip(c.a, c.axis, 1, c.start)
                for age in list(ages):
                    if age >= threshold:
                        if trace is not None:
                            trace.edge(0, "exit", q, None, age, mask)
                        exit_at(mask, ages.pop(age))
                if not ages:
                    del fields[0][q]
        super().clean(fields, arrivals, exit_at, trace=trace)


class OnlinePlanes:
    """Compile only occupied ticks. A port stencil is valid until a switch."""

    def __init__(self, sched):
        self.sched = sched
        self.ports = {}
        self._wiring = None

    @property
    def resident(self):
        return self.sched.geom.resident

    def __getitem__(self, t):
        sched = self.sched
        planes = [
            (_ResidentSplit if k == 1 and self.resident else Stage)(
                sched.geom, t, delay, grace, sched.multiplier
            )
            for k, (delay, grace) in enumerate(zip(sched.delta, sched.timers))
        ]
        # span() resets the cache at physical boundaries. Fine's transverse
        # links can also expire *inside* the split guard, even while an
        # empty stream skips ticks. Check the actual wiring on next use.
        fine = planes[0]
        wiring = tuple(fine.seams.items()), tuple(fine.links.items())
        if wiring != self._wiring:
            self.ports = {}
            self._wiring = wiring
        fine.ports = self.ports
        return planes


class FrameDecoder(Decoder):
    def __init__(self, cal, phase, trace):
        geo = LocalGeometry(cal.d)
        geo.times = 0
        sched = cal.decoder_schedule(geo)
        sched.planes = OnlinePlanes(sched)
        super().__init__(sched, phase, trace=trace)
        self.word = 0

    def exit(self, mask, bits):
        if bits:
            self.word ^= mask

    def change(self, c, opening):
        # Re-reference the open ends of all chains on A. The high lip
        # changes 0 -> B+m before join and B -> 0 after delayed split.
        if opening:
            self.exit(
                meter(c), parity(self.word, wire(c.a, c.axis) | wire(c.b, c.axis))
            )
        odd = sum(q[:2] == (c.a, c.axis) for plane in self.fields for q in plane[0]) % 2
        mask = wire(c.b, c.axis) ^ (meter(c) if opening else 0)
        self.exit(mask, odd)
        return mask if odd else 0

    def stream(self, rows, end):
        """Skip only intervals with no messages, charges or inputs."""
        for tick in [*sorted(rows), end]:
            if tick < self.t:
                raise ValueError("noncausal input")
            while self.t < tick and any(map(any, self.fields)):
                self.push({})
            self.t = tick
            if tick < end:
                self.push({(tick, *q): 1 for q in sorted(rows[tick])})


def site(d, a, b, x, y):
    """Rectangle check center in units of half the doubled coordinates."""
    s = (x + y) % 2
    p = d + 1
    i = b if x >= p or y >= p else a
    u, v = (y % p, x % p) if s else (x % p, y % p)
    if u in (0, d):
        if b is None:
            raise ValueError("unconnected seam check")
        return a, s, d, v // 2
    return i, s, u, v // 2


def toggle(row, q):
    if q in row:
        row.remove(q)
    else:
        row.add(q)


class Channel:
    def __init__(self, d=7, p=0, seed=1, *, phase=0, trace=None, sampler=None, strips=None,
                 resident=False):
        from .walk_lake_strips import Motion

        self.motion = Motion(strips, d) if strips is not None else None
        self.cal = Calendar.scaled(d)
        self.ca = FrameDecoder(self.cal, phase, trace)
        self.geo = self.ca.schedule.geom
        self.geo.resident = resident
        self.h = self.cal.slot
        self.truth = 0
        self.active = {}
        self.pending = set()
        # Optional observation of both physical half-rows, *before* site(),
        # temporal comparison selection or either seam-side XOR.
        self.pin_tap = None
        self.fault_tap = None
        self.idle_faults = []
        self.terminal_tick = None
        self.log, self.links, self.hits, self.changes = [], [], [], []
        self.sources = []
        self.readers = []
        self._reader_guards = {}
        # Replacements run in the free V decoder bank for one guard.
        # Keys are lifetime IDs, never the physical D addresses.
        self.spare_until = {}
        self.p = p
        self.faults = 0
        self.sampler = sampler or (Sampler(d, p, seed=seed) if p else None)

    @property
    def t(self):
        return self.ca.t

    def prep(self, slot, basis=""):
        if slot in self.active:
            raise ValueError(f"{slot} occupied")
        if self.t < self._reader_guards.get(slot, 0):
            raise ValueError(f"{slot} still reserved by Y read")
        i = len(self.geo.life)
        self.active[slot] = i
        self.geo.life.append(Life(slot, self.t, basis))
        for s in (0, 1):
            self.geo.faces["birth", i, s] = self.geo.faces["end", i, s] = 0
        return i

    def _port(self, slot, i, shot):
        """Combine an open instrument face with the adjacent walking half."""
        if self.pin_tap is not None:
            self.pin_tap(self.t, slot, ((x // 2, y // 2) for x, y in shot.checks), ())
        for x, y in shot.checks:
            toggle(self.pending, site(self.cal.d, i, None, x // 2, y // 2))
        self.truth ^= shot.raw_x * wire(i, 0) ^ shot.raw_z * wire(i, 1)
        self.ca.word ^= shot.correct_x * wire(i, 0) ^ shot.correct_z * wire(i, 1)

    def source(self, slot, kind, shot):
        i = self.prep(slot)
        self._port(slot, i, shot)
        self.sources.append(dict(t=self.t, i=i, kind=kind, **asdict(shot)))
        if shot.reject:
            raise ValueError("unavailable source")

    def read_y(self, slot, seed):
        """Park a walking patch at an even cut and consume it in the Y reader.

        Finish the last ordinary walking span first, including any concurrent
        destructive X/Z reads. The upstream slot must now be empty. The caller
        runs the usual H-round guard before collecting the returned mask.

        The isolated patch's final CSS comparison has logical time E, even
        though the station only returns its half after a pitch. Model the
        decoder as suspended at E until then. Its drain takes at most B more
        steps. The cost of local matching must fit the remaining guard or
        the physical schedule must stall. Other patches continue walking.
        """
        from .walk_lake_y_read import readout

        if self.terminal_tick is not None or self.t % 2 or self.geo.contacts:
            raise ValueError("Y read needs an even, open walking cut")
        if slot not in self.active:
            raise ValueError("missing Y read input")
        upstream = slot[0] + str((int(slot[1]) - 1) % 7)
        if upstream in self.active:
            raise ValueError("occupied upstream Y read runway")
        shot = readout(self.cal.d).sample(self.p, seed)
        if shot.rounds + self.cal.drain >= self.h:
            raise ValueError("insufficient Y read guard")
        i = self.active.pop(slot)
        life = self.geo.life[i]
        life.end, life.read = self.t, "Y"
        for q in (slot, upstream):
            self._reader_guards[q] = self.t + shot.rounds
        # The preceding expansion is still in pending. Its XOR with
        # the checked read face is the last input to both CSS sectors.
        self._port(slot, i, shot)
        self.readers.append(dict(t=self.t, i=i, kind="Y", seed=seed, **asdict(shot)))
        return wire(i, 0) | wire(i, 1)

    def change(self, opening):
        for c in self.geo.contacts:
            if opening:
                # Strip of incoming expansions from A's low to facing line.
                strip = sum(q[:2] == (c.a, c.axis) for q in self.pending) & 1
                bit = parity(self.truth, wire(c.a, c.axis) | wire(c.b, c.axis))
                self.truth ^= (strip ^ bit) * meter(c)
            mask = self.ca.change(c, opening)
            if mask:
                self.changes.append((self.t, c.a, c.axis, mask))

    def _fault(self, rows, t, end, c, i, f, prep, read):
        self.faults += 1
        if self.fault_tap is not None:
            self.fault_tap(t, i, c, f)
        if self.pin_tap is not None:
            self.pin_tap(t, self.geo.life[i].slot, f.u, f.v)
        d = self.cal.d
        b = c.b if c else None
        self.truth ^= f.z * wire(i, 0) ^ f.x * wire(i, 1)
        if c:
            self.truth ^= f.b * wire(b, c.axis)
        for xy in f.u:
            q = site(d, i, b, *xy)
            if t == self.t:
                if prep and "ZX"[q[1]] != prep:
                    continue
                if q[2] == d:
                    self.truth ^= meter(c)
                    continue
            toggle(rows[t], q)
        for xy in f.v:
            q = site(d, i, b, *xy)
            if t + 1 == end:
                if q[2] == d:
                    continue
                if read:
                    if "ZX"[q[1]] == read:
                        toggle(rows[t], q)
                    continue
            toggle(rows[t + 1], q)

    def add_idle_fault(self, t, slot, site, pauli):
        """Test stimulus at a final-layer idle in a memory round."""
        if type(t) is not int or t < self.t or pauli not in ("X", "Y", "Z"):
            raise ValueError("invalid time or Pauli for a memory fault")
        plan = _plan(self.cal.d, "single", t % 2, None, None, False, False)
        location = (5, "I", (site,))
        if location not in plan.locations and (
            not self.motion or location not in _plan(
                self.cal.d, "single", PARKED, None, None, False, False
            ).locations
        ):
            raise ValueError("expected an occupied idle")
        # The branch deciding whether this strip will park can still be pending.
        self.idle_faults.append((t, slot, location, pauli))

    def span(self, n, *, prep=None, read=None, joined=False, walk=15):
        """One interval with fixed physical rectangles, including idle data."""
        if self.terminal_tick is not None:
            raise ValueError("cannot walk past the terminal probe")
        if n <= 0:
            raise ValueError("empty span")
        prep, read = prep or {}, read or {}
        if "Y" in read.values():
            raise ValueError("use read_y at the end of an ordinary walking span")
        start, end = self.t, self.t + n
        if self.motion:
            self.motion.advance(start, n, walk)
        self.ca.schedule.planes.ports = {}
        rows = defaultdict(set)
        if self.pending:
            rows[start] = self.pending
        for slot, basis in read.items():
            p = self.geo.life[self.active[slot]]
            p.end, p.read = end, basis
        if self.sampler:
            contacts = self.geo.contacts if joined else ()
            head = {c.a: c for c in contacts}
            skip = {c.b for c in contacts}
            for slot, i in sorted(self.active.items()):
                if i in skip:
                    continue
                c = head.get(i)
                shape = ("horizontal", "vertical")[c.axis] if c else "single"
                birth, retirement = prep.get(slot), read.get(slot)
                for t, f in self.sampler.batch(
                    start,
                    n,
                    shape,
                    prep=birth,
                    read=retirement,
                    join=bool(c),
                    split=bool(c),
                    **({"stationary": True} if self.motion and not walk & (1 << "FWDV".index(slot[0])) else {}),
                ):
                    self._fault(rows, t, end, c, i, f, birth, retirement)
        if self.idle_faults:
            for t, slot, location, pauli in self.idle_faults:
                if t >= end:
                    continue
                i = self.active.get(slot)
                if (
                    t < start
                    or i is None
                    or (slot in prep and t == start)
                    or (slot in read and t + 1 == end)
                    or (joined and any(i in (c.a, c.b) for c in self.geo.contacts))
                ):
                    raise ValueError("test fault needs a live memory rectangle")
                phase = t % 2 if not self.motion or walk & (1 << "FWDV".index(slot[0])) else PARKED
                plan = _plan(self.cal.d, "single", phase, None, None, False, False)
                if location not in plan.locations:
                    raise ValueError("target is not idle in the selected gait")
                self._fault(rows, t, end, None, i, plan.fault(location, pauli), None, None)
            self.idle_faults = [item for item in self.idle_faults if item[0] >= end]
        self.pending = rows.pop(end, set())
        self.consume(rows, end)
        for slot in read:
            del self.active[slot]

    def consume(self, rows, end):
        for t in sorted(rows):
            self.hits.extend((t, *q) for q in sorted(rows[t]))
        self.ca.stream(rows, end)

    def align(self, ops):
        if self.geo.contacts or self.motion is None:
            raise ValueError("unexpected strip alignment")
        for n, mask in self.motion.plan(ops):
            self.span(n, walk=mask)

    def join(self, ops, *, guard=None, read=None, split_prep=None):
        # A disjoint X/Z read can end at the split. Its retirement
        # then shares the post-split walk, with both guards intact.
        if read and (self.motion or guard not in (None, self.h)
                     or any(q not in self.active or b not in ("X", "Z") for q, b in read.items())
                     or any(q in read for op in ops for q in op[2:])):
            raise ValueError("concurrent read requires disjoint patches and a full guard")
        # A new disjoint CSS lifetime can also start at the split. It
        # must already be vacant before the join, even with a parallel
        # retirement, and its preparation guard may not be shortened.
        if split_prep and (self.motion or guard not in (None, self.h)
                           or any(q in self.active or b not in ("X", "Z")
                                  for q, b in split_prep.items())):
            raise ValueError("split preparation requires vacant slots and a full guard")
        walk = self.motion.enter(ops) if self.motion else 15
        cs = [
            Contact(
                self.t,
                self.t + self.h,
                self.active[a],
                self.active[b],
                "ZX".index(basis),
            )
            for _, basis, a, b in ops
        ]
        if len({i for c in cs for i in (c.a, c.b)}) != len(cs) * 2:
            raise ValueError("overlapping joints")
        self.geo.contacts = cs
        self.links.extend(cs)
        self.change(True)
        self.span(self.h, joined=True, walk=walk, read=read)
        for q, b in (split_prep or {}).items():
            self.prep(q, b)
        self.span(self.h if guard is None else guard, prep=split_prep)
        self.change(False)
        self.geo.contacts = []
        return [meter(c) for c in cs]

    def finish(self):
        """A single ideal end probe for the entire experiment, then drain."""
        if self.terminal_tick is not None:
            raise ValueError("repeated terminal probe")
        self.terminal_tick = self.t
        self.ca.schedule.planes.ports = {}
        self.consume({self.t: self.pending}, self.t + 1 + 2 * self.h)
        self.pending = set()
        if any(map(any, self.ca.fields)):
            raise ValueError("did not drain")

    def readings(self, masks):
        return [[parity(word, m) for m in masks] for word in (self.truth, self.ca.word)]

    def clear(self, masks):
        mask = sum(masks)
        self.truth &= ~mask
        self.ca.word &= ~mask
