"""Physical gate drive for co-moving tapes on a cylindrical strip.

A moving slot selects one of six local masks. A nonblank mask specifies each
site's reset, control directions and measurement for both gaits. At the
end of a round all labels translate one diagonal hardware hop. The sparse
arrays and cached placements below simulate those labels in groups. The
window command and its distribution to the slots belong to the caller.

The strip uses doubled coordinates with x == y (mod 2). Slots 0..n-1
occupy the top tape, slots n..2n-1 the next, and so on. By default there
are two rows. A slot number identifies a co-moving position, even as its
physical coordinates cross x = 0.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache

from .walk_circuit import Site, Step, Support, data_sites, step


@dataclass(frozen=True)
class Window:
    """An instruction lasting d rounds by default.

    Ordered joins are left to right (ZZ) or top to bottom (XX). Existing
    patches not named in joins walk as memories. Prep and read occur in
    the first reset and last measurement layers. Load supplies encoded
    blocks immediately before the window, separately from the six layers.
    Park uses a stationary T source for d+1 rounds at a lap boundary,
    timed to hand off to a vacant top slot as it passes.
    """

    joins: tuple[tuple[int, int], ...] = ()
    prep: dict[int, str] = field(default_factory=dict)
    read: dict[int, str] = field(default_factory=dict)
    load: tuple[int, ...] = ()
    rounds: int | None = None
    park: int | None = None


@dataclass(frozen=True)
class Frame:
    """Physical layers and occupancy for one quantum round.

    Step carries only gates, without detector or logical annotations.
    T and Y resets are single-site state preparations. Emit these explicitly
    if using walk_circuit.emit_round, which only emits X and Z preparations.
    """

    t: int
    roles: str
    step: Step
    before: Support  # Stored data just before any external load.
    load: Support
    active: Support  # After load and reset, throughout the four CX layers.
    live: Support    # After measurement. Includes any unretired bridge.

    def check(self, width, height):
        """Audit all site, time and connectivity constraints for this round."""
        used = self.before | self.load | self.step.reset.keys()
        if any(not (0 <= x < width and 0 <= y < height and (x-y) % 2 == 0)
               for x, y in used):
            raise ValueError("gate outside device")
        if used != self.active or len(used) != len(self.before)+len(self.load)+len(self.step.reset):
            raise ValueError("load or reset overlaps stored data")
        if len(self.step.cx) != 4:
            raise ValueError("expected four CX layers")
        for pairs in self.step.cx:
            touched = {q for pair in pairs for q in pair}
            if not touched <= used or len(touched) != 2*len(pairs):
                raise ValueError("CX uses an absent or already busy site")
            if any((x-u) % width not in (1, width-1) or abs(y-v) != 1
                   for (x, y), (u, v) in pairs):
                raise ValueError("nonlocal CX")
        if not self.step.measure.keys() <= used or used - self.step.measure.keys() != self.live:
            raise ValueError("invalid retiring measurement")


# Separate entry/exit overlays keep the same mask throughout the window.
@dataclass(frozen=True)
class _Mask:
    reset: dict
    cx: tuple
    measure: dict
    opening: dict
    closing: dict
    incoming: tuple
    outgoing: tuple


@lru_cache(maxsize=64)
def _mask(d, phase, role):
    """One slot's labels, anchored at its top-left check at round entry.

    Partition a rectangle by *driving site* (control for a CX), including
    the gap on the east and south. A bridge's last readouts can belong to
    a different slot than its resets, because the rectangle walked.
    """
    if role == "P":
        g = step(d, stationary=True)
        support = tuple(sorted(data_sites(d)))
        return _Mask(g.reset, g.cx, g.measure, {}, {}, support, support)
    pitch = 2*d+2
    h = 2*d+1 if role in ("S", "N") else d
    w = 2*d+1 if role in ("E", "W") else d
    g = step(h, phase, width=w)
    ox = phase + pitch*(role == "W")
    oy = phase + pitch*(role == "N")

    def local(q):
        return q[0]-ox, q[1]-oy

    def here(q):
        return ox <= q[0] < ox+pitch and oy <= q[1] < oy+pitch

    def bridge(t):
        if role == "I":
            return {}
        vertical = h > d
        sites = data_sites(h, t, width=w)
        first = data_sites(d, t)
        second = {(x + (0 if vertical else pitch), y + (pitch if vertical else 0))
                  for x, y in first}
        return {local(q): "Z" if vertical else "X" for q in sites - first - second if here(q)}

    return _Mask(
        {local(q): b for q, b in g.reset.items() if here(q)},
        tuple(tuple((local(c), local(t)) for c, t in layer if here(c)) for layer in g.cx),
        {local(q): b for q, b in g.measure.items() if here(q)},
        bridge(phase), bridge(phase+1),
        tuple(sorted((x-phase, y-phase) for x, y in data_sites(d, phase))),
        tuple(sorted((x-phase, y-phase) for x, y in data_sites(d, phase+1))),
    )


class Drive:
    """Expand a sequence of windows into physical six-layer frames.

    Initial live slots represent arbitrary encoded inputs already on the
    strip. Run a window to completion before issuing the next one.
    """

    def __init__(self, d, slots=6, start=0, live=(), *, rows=2):
        if type(d) is not int or d < 3 or d % 2 != 1:
            raise ValueError("distance must be odd and at least three")
        if type(slots) is not int or slots < 2 or type(start) is not int or start < 0:
            raise ValueError("use at least two slots and a nonnegative start round")
        if type(rows) is not int or rows < 2:
            raise ValueError("use at least two tape rows")
        self.d = d
        self.slots = slots
        self.rows = rows
        self.pitch = 2*d+2
        self.width = slots*self.pitch
        self.height = rows*self.pitch
        self.t = start
        self._rows = [[(x, y) for x in range(y%2, self.width, 2)] for y in range(self.height)]
        self.ids = {q: y*(self.width//2) + x for y, row in enumerate(self._rows)
                    for x, q in enumerate(row)}
        self._placed = {}
        self._busy = False
        self.live = self._slots(live)
        self.physical = frozenset(q for i in self.live for q in self.data(i))

    def _slots(self, values):
        values = tuple(values)
        if any(type(i) is not int or not 0 <= i < self.rows*self.slots for i in values):
            raise ValueError("slot outside the tapes")
        if len(set(values)) != len(values):
            raise ValueError("duplicate slot")
        return frozenset(values)

    def _block(self, i, t, role):
        if role == "P":
            # Exactly half a pitch downstream. Since d+1 is even, both
            # coordinates line up with the walking slot at departure.
            t = self.d+1
        row, column = divmod(i, self.slots)
        x0 = (column*self.pitch+t) % self.width
        y0 = row*self.pitch+t%2
        key = x0, y0, role
        if key not in self._placed:
            def place(q):
                return self._rows[q[1]+y0][((q[0]+x0) % self.width)//2]

            def mapping(m):
                return {place(q): b for q, b in m.items()}

            a = _mask(self.d, t%2, role)
            self._placed[key] = _Mask(
                mapping(a.reset),
                tuple(tuple((place(c), place(v)) for c, v in layer) for layer in a.cx),
                mapping(a.measure), mapping(a.opening), mapping(a.closing),
                tuple(map(place, a.incoming)), tuple(map(place, a.outgoing)),
            )
        return self._placed[key]

    def data(self, i, t=None):
        """Unmerged data support for slot i at the start of round t."""
        self._slots((i,))
        t = self.t if t is None else t
        if type(t) is not int or t < 0:
            raise ValueError("expected nonnegative integer round")
        return frozenset(self._block(i, t, "I").incoming)

    def _roles(self, w, slots):
        roles = ["I" if i in slots else "." for i in range(self.rows*self.slots)]
        n = self.slots
        for a, b in w.joins:
            if not self._slots((a, b)) <= slots or roles[a] != "I" or roles[b] != "I":
                raise ValueError("joined slots must be live and disjoint")
            if a//n == b//n and b%n == (a+1)%n:
                roles[a], roles[b] = "E", "W"
            elif b == a+n:
                roles[a], roles[b] = "S", "N"
            else:
                raise ValueError("expected ordered horizontal or vertical neighbors")
        return "".join(roles)

    def run(self, window):
        """Yield a frame and advance the drive on each iteration."""
        if self._busy:
            raise ValueError("the preceding window has not ended")
        duration = self.d if window.rounds is None else window.rounds
        if type(duration) is not int or duration < 1:
            raise ValueError("use a positive integer number of rounds")
        prep, read = dict(window.prep), dict(window.read)
        loads = self._slots(window.load)
        park = window.park
        if park is not None:
            self._slots((park,))
            if self.t % self.width or duration != self.d+1:
                raise ValueError("park for d+1 rounds starting at a lap boundary")
            if prep or read or loads or window.joins:
                raise ValueError("other slots walk as memories during parking")
            if park >= self.slots or (park+1) % self.slots in self.live:
                raise ValueError("station requires an empty top slot and downstream guard")
            prep[park] = "T"
        new = self._slots(prep)
        if (loads | new) & self.live or loads & new:
            raise ValueError("cannot overwrite an occupied slot")
        slots = self.live | loads | new
        if not self._slots(read) <= slots:
            raise ValueError("cannot read a vacant slot")
        if not set(prep.values()) <= {"X", "Z", "Y", "T"} or not set(read.values()) <= {"X", "Z"}:
            raise ValueError("unsupported preparation or readout basis")
        roles = self._roles(window, slots)
        if any(roles[i] != "I" and b in ("T", "Y") for i, b in prep.items()):
            raise ValueError("project a raw injection in its own square before merging")
        if park is not None:
            roles = roles[:park] + "P" + roles[park+1:]
        sources = tuple((i, roles[i]) for i in sorted(slots))
        self._busy = True
        for k in range(duration):
            first, last = k == 0, k == duration-1
            reset, measure, load = {}, {}, set()
            cx = [[], [], [], []]
            for i, role in sources:
                block = self._block(i, self.t, role)
                reset.update(block.reset)
                measure.update(block.measure)
                for pairs, part in zip(cx, block.cx):
                    pairs.extend(part)
                if first:
                    reset.update(block.opening)
                    if i in loads:
                        load.update(block.incoming)
                    if i in prep:
                        b = prep[i]
                        if b in ("T", "Y"):
                            # NW is the intersection of both logical strings.
                            # Stabilizer projection commutes with these
                            # representatives and preserves their input signs.
                            for (x, y), q in zip(_mask(self.d, self.t%2, role).incoming,
                                                 block.incoming):
                                reset[q] = b if x == y == 1 else ("X" if y == 1 else "Z")
                        else:
                            reset.update(dict.fromkeys(block.incoming, b))
                if last:
                    measure.update(block.closing)
                    if i in read:
                        measure.update(dict.fromkeys(block.outgoing, read[i]))
            gates = Step(reset, tuple(map(tuple, cx)), measure, {}, {}, {})
            active = self.physical.union(load, reset)
            live = active.difference(measure)
            frame = Frame(self.t, roles, gates, self.physical, frozenset(load), active, live)
            self.t += 1
            self.physical = live
            self.live = slots.difference(read) if last else slots
            self._busy = not last
            yield frame
