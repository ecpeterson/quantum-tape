"""Time a single seam detection relative to every condensing switch.

These are diagnostic inputs, not a sample of physical faults. A string
from either temporal end may have the same single interior endpoint.
"""

import argparse
import json

from .walk_lake_overlap import batch
from .walk_lake_patient import Calendar
from .walk_lake_repeat import compile_walk
from .walk_program import SLOTS


def address(geo, c):
    d = geo.d
    slot = geo.life[c.a].slot
    v = d // 4
    # One of the two physical checks folded onto the same seam cell.
    x, y = (d, 2 * v + 1) if not c.axis else (2 * v, d)
    x += (slot % SLOTS) * (d + 1)
    y += (slot // SLOTS) * (d + 1)
    return x, y, v


def probe(s, c, phase, *, offsets=None):
    geo = s.geom
    d = geo.d
    x, y, v = address(geo, c)
    old = geo.lip(c.a, c.axis, 1, c.start)
    new = geo.lip(c.a, c.axis, 1, c.stop)
    duration = c.stop - c.start
    b = s.delta[-1]
    late = duration - max(s.timers)
    if late <= b:
        raise ValueError("overlapping receiver and split windows")
    expected_reject = 0
    expected_seam = 0
    events = []
    for n, j in enumerate(range(1, duration) if offsets is None else offsets):
        if not 1 <= j < duration:
            raise ValueError("no comparison at that seam offset")
        q = geo.vertex(c.start + j, x, y)
        if geo.site[q] != (c.a, c.axis, d, v):
            raise AssertionError("wrong seam")
        # For an accepted input, predict the entire resulting sign.
        events.append(([q], geo.phi[q] ^ (old if j < b else new)))
        if b <= j < late:
            expected_reject |= 1 << n
        if s.delta[-2] <= j < b:
            expected_seam |= 1 << n
    wrong, ca = batch(s, events, phase)
    if (
        wrong & ~ca.rejected
        or ca.rejected != expected_reject
        or ca.seam != expected_seam
    ):
        raise AssertionError(
            (
                "incorrect temporal routing",
                c,
                phase,
                (wrong & ~ca.rejected).bit_count(),
                (ca.rejected ^ expected_reject).bit_count(),
                (ca.seam ^ expected_seam).bit_count(),
            )
        )
    if ca.received != expected_reject | expected_seam or any(ca.residual()):
        raise AssertionError("unexpected expiry or late field")
    return {
        "join": c.start,
        "sector": "ZX"[c.axis],
        "phase": phase,
        "old_mask": old,
        "new_mask": new,
        "tested": len(events),
        "levels": [v.bit_count() for v in ca.reached],
        "receiver_seam": ca.seam.bit_count(),
        "reject": ca.rejected.bit_count(),
        "last_activity": ca.t - 1 - c.start,
    }


def run(d=17, *, endpoints=False):
    calendar = Calendar.scaled(d)
    s = calendar.schedule()
    circuit = compile_walk(d, calendar.windows(), p=0.0001, idle=0.00001)
    for c in s.geom.contacts:
        x, y, _ = address(s.geom, c)
        for t in range(c.start, c.stop):
            if circuit.rows[t].count((x, y)) != int(t > c.start):
                raise AssertionError("seam comparison disagrees with the circuit")
    extra = {}
    offsets = None
    contacts = s.geom.contacts
    if endpoints:
        # One vertical and one horizontal contact, bracketing both
        # changes of decision. Include the first and last comparisons.
        contacts = contacts[:2]
        b = calendar.drain
        late = calendar.slot - max(s.timers)
        offsets = [1, b - 1, b, late - 1, late, calendar.slot - 1]
        extra = {"offsets": offsets}
    return {
        **extra,
        "d": d,
        "timers": list(s.timers),
        "duration": calendar.slot,
        "old_from": 1,
        "reject_from": calendar.drain,
        "new_from": calendar.slot - max(s.timers),
        "cases": [
            probe(s, c, phase, offsets=offsets)
            for c in contacts
            for phase in range(s.period)
        ],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--distance", type=int, default=17)
    parser.add_argument("--endpoints", action="store_true")
    args = parser.parse_args()
    print(json.dumps(run(args.distance, endpoints=args.endpoints), indent=2))
