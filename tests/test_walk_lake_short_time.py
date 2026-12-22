"""Time strings and a divider witness on the forward XX contact."""

import unittest
from collections import defaultdict
from itertools import accumulate

from tests.test_walk_lake_loop_bell import HAVE

if HAVE:
    from php.walk_lake_channel import Channel, Contact, meter
    from php.walk_lake_overlap import Decoder
    from php.walk_lake_patient import Calendar
    from php.walk_lake_rect import _plan


def _trial(d, duration, phase, errors, trace=None, *, resident=False):
    class Injection:
        def batch(self, t, n, shape, **opts):
            if opts["join"]:
                for offset, f in errors:
                    yield t + offset, f

    ch = Channel(d, phase=phase, sampler=Injection(), trace=trace, resident=resident)
    a, b = (ch.prep(q, "Z") for q in ("W5", "D5"))
    ch.span(ch.h, prep={"W5": "Z", "D5": "Z"})
    c = Contact(ch.t, ch.t + duration, a, b, 1)
    ch.geo.contacts = [c]
    ch.change(True)
    ch.span(duration, joined=True)
    ch.span(ch.h)
    ch.change(False)
    return ch, c


def _minimum_weight(d, *, resident=False):
    """Min-plus transfer over all 2**p masks on one reset site.

    The seam never drifts. An eastgoing field can't get west of its
    source, nor a northgoing one south, so neither vote can move it.
    Only an arrival, expiry or boundary change affects the charge.
    Zero means absent, otherwise store the age plus one.
    """
    p = 2 * d + 2
    timers = Calendar.scaled(d).timers
    planes = [(delta, timer) for delta, timer in zip(accumulate(timers, initial=0), timers)
              if delta < p]
    empty = (0,) * len(planes)
    costs = {(empty, 0, 0): 0}
    for t in range(p + planes[-1][0] + 1):
        after = {}
        for (ages, previous, discrepancy), weight in costs.items():
            for bit in ((0, 1) if t < p else (0,)):
                arrival = (bit ^ previous) if 0 < t < p else 0
                bad = discrepancy ^ (bit if t == 0 else 0)
                updated = []
                for age, (delta, timer) in zip(ages, planes, strict=True):
                    if t >= p + delta:
                        # Compare the arrival's birth time (stored age + 1)
                        # with the first complete gait on L1.
                        if resident and delta == timers[0] and age and t - age < 2*delta + 2:
                            bad ^= 1
                        age = arrival = 0
                    elif t < 2 * delta:
                        bad ^= arrival  # The old lip pays the meter.
                        age = arrival = 0
                    else:
                        up = int(age == timer)
                        if up:
                            age = 0
                        if arrival:
                            age = 0 if age else 1
                        elif age:
                            age += 1
                        arrival = up
                    updated.append(age)
                if arrival:
                    raise AssertionError("promoted into a skipped plane")
                key = tuple(updated), bit, bad
                after[key] = min(after.get(key, p + 1), weight + bit)
        costs = after
    return costs[empty, 0, 1]


@unittest.skipUnless(HAVE, "walking dependencies")
class ShortTimeTests(unittest.TestCase):
    def test_time_strings(self):
        # Each next pair crosses either an opening transition or a stack growth.
        for d in (7, 9, 17, 19, 25, 27):
            p = 2 * d + 2
            timers = Calendar.scaled(d).timers
            delays = list(accumulate(timers, initial=0))
            cut = min(max(delta, p - timer) for delta, timer in zip(delays, timers))
            loc = 0, "RX", ((4, 2 * d),)
            flips = []
            for j in range(p):
                plan = _plan(d, "vertical", j % 2, None, None, j == 0, j == p - 1)
                self.assertIn(loc, plan.locations)
                f = plan.fault(loc, "Z")
                self.assertEqual((f.u, f.v), (((2, d),), ((2, d),)))
                self.assertFalse(f.x or f.z or f.b)
                flips.append((j, f))

            # One bit per circuit. Build every raw input from the
            # physical faults, then decode all offsets in parallel.
            ch = Channel(d)
            a, b = (ch.prep(q, "Z") for q in ("W5", "D5"))
            ch.span(ch.h, prep={"W5": "Z", "D5": "Z"})
            c = Contact(ch.t, ch.t + p, a, b, 1)
            ch.geo.contacts = [c]
            hits = defaultdict(dict)
            old = truth = 0
            weights = []
            for j in range(1, p):
                for prefix, errors in ((True, flips[:j]), (False, flips[j:])):
                    ch.truth = 0
                    rows = defaultdict(set)
                    for offset, fault in errors:
                        ch._fault(rows, c.start + offset, c.stop, c, a, fault, None, None)
                    tick = c.start + j
                    hit = (tick, a, 1, d, 1)
                    self.assertEqual([(t, *q) for t, r in rows.items() for q in r], [hit])
                    self.assertEqual(ch.truth, meter(c) if prefix else 0)
                    bit = 1 << len(weights)
                    hits[tick][hit] = hits[tick].get(hit, 0) | bit
                    if j < cut:
                        old |= bit
                    if ch.truth:
                        truth |= bit
                    weights.append(len(errors))

            for phase in range(3):
                ca = Decoder(ch.ca.schedule, phase)
                ca.t = c.start
                while ca.t < c.stop or any(map(any, ca.fields)):
                    self.assertLess(ca.t, c.stop + ch.h)
                    ca.push(hits.get(ca.t, {}).copy())
                self.assertEqual(ca.output[meter(c).bit_length() - 1], old)
                self.assertEqual(sum(ca.output), old)
                self.assertFalse(ca.rejected or any(ca.residual()))
                self.assertTrue(all(not r or delta < p for r, delta in zip(ca.reached, delays)))
                weight = min(w for i, w in enumerate(weights) if (truth ^ old) >> i & 1)
                self.assertEqual(weight, min(cut, p - cut + 1))
                self.assertGreaterEqual(3 * weight, p + 2)

    def test_sparse_temporal_minimum(self):
        # A minimum-weight witness at these distances is one reset
        # fault every seven ticks. At d=7 this leaves hits 1,7,8. The
        # first two cancel, so only the last survives to promote.
        for d, weight in ((7, 2), (9, 2), (11, 3), (13, 4), (17, 4),
                          (19, 4), (25, 4), (27, 4), (29, 5)):
            self.assertEqual(_minimum_weight(d), weight)
            p = 2 * d + 2
            for duration in (p, Calendar.scaled(d).slot):
                errors = []
                for j in range(0, 7 * weight, 7):
                    plan = _plan(d, "vertical", j % 2, None, None, j == 0, False)
                    loc = 0, "RX", ((4, 2 * d),)
                    self.assertIn(loc, plan.locations)
                    errors.append((j, plan.fault(loc, "Z")))
                for phase in range(3):
                    with self.subTest(d=d, duration=duration, phase=phase):
                        ch, c = _trial(d, duration, phase, errors)
                        self.assertEqual(ch.faults, weight)
                        self.assertEqual(ch.truth, meter(c))
                        self.assertEqual(ch.ca.word, 0 if duration == p else meter(c))
                        self.assertFalse(ch.ca.rejected or any(ch.ca.residual()))
                        if d == 7 and duration == p:
                            self.assertEqual([t - c.start for t, *_ in ch.hits], [1, 7, 8])
                            self.assertEqual(ch.ca.reached, [1, 1, 0, 0])

    def test_divider_chain(self):
        # An opening string from a folded seam check to the central
        # column of A. Its one visible endpoint can reach skipped planes.
        for d in (7, 17):
            plan = _plan(d, "vertical", 0, None, None, True, False)
            x, y = 2, d
            errors = []
            for j in range(d // 2):
                step = 1 - 2 * (j % 2)
                loc = 0, "I", ((2 * x + step, 2 * y - 1),)
                self.assertIn(loc, plan.locations)
                f = plan.fault(loc, "Z")
                self.assertEqual(set(f.u), {(x, y), (x + step, y - 1)})
                self.assertFalse(f.v or f.x or f.z or f.b)
                errors.append((0, f))
                x, y = x + step, y - 1
            for duration in ((16, 328) if d == 7 else (36, 38, 328)):
                for phase in range(3):
                    exits = []

                    def trace(tag, **e):
                        if tag == "edge" and e["kind"] in ("exit", "high", "reject"):
                            exits.append((e["t"] - 328, e["k"], e["kind"]))

                    ch, c = _trial(d, duration, phase, errors, trace)
                    self.assertEqual(ch.hits, [(328, c.a, 1, y, 1)])
                    self.assertEqual(ch.truth, meter(c))
                    if phase != 2:  # Pinned on the divider for every duration.
                        self.assertTrue(ch.ca.rejected)
                        self.assertEqual(exits, [(163, 4, "reject")])
                        continue
                    self.assertFalse(ch.ca.rejected)
                    # L2 at d=7,P=16 and L3 at d=17,P=38 never open.
                    # Both still supply the correct old label at the exit.
                    if d == 7:
                        self.assertEqual(exits, [(25, 2, "high")])
                    elif duration == 36:
                        # L2 split and expiry coincide. The split wins.
                        self.assertEqual(exits, [(55, 2, "exit")])
                        self.assertEqual(ch.ca.word, 0)
                        continue
                    else:
                        self.assertEqual(exits, [(55, 3, "exit")])
                    self.assertEqual(ch.ca.word, meter(c))
