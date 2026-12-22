"""Signed Bell contacts with the L1 resident correction and negative controls."""

import unittest

from tests.test_walk_lake_loop_bell import HAVE

if HAVE:
    from php.walk_lake_channel import Channel, Contact, OnlinePlanes, meter, wire
    from php.walk_lake_rect import _plan
    from php.walk_lake_seam_time import Extended, Resident
    from php.walk_lake_short import Bell, _pack
    from tests.test_walk_lake_short_time import _minimum_weight, _trial


def _experiment(errors, phase, rule, d=7, length=16):
    """Scalar replay. Each input is (offset, rectangle, layer, gate, sites, Pauli)."""
    class Faults:
        def __init__(self):
            self.slots = iter(("D5", "W5", "XX", "D5", "W5"))

        def batch(self, t, n, shape, **opts):
            name = next(self.slots)
            for dt, slot, layer, gate, sites, pauli in errors:
                if slot != name or not t <= h + dt < t + n:
                    continue
                plan = _plan(d, shape, dt % 2, None, None, dt == 0, dt == length - 1)
                loc = layer, gate, sites
                if loc not in plan.locations:
                    raise AssertionError(loc)
                yield h + dt, plan.fault(loc, pauli)

    ch = Channel(d, phase=phase, sampler=Faults(), resident=rule == "resident")
    if rule == "extended":
        ch.ca.schedule.planes = Extended(ch.ca.schedule)
    h = ch.h
    a, b = (ch.prep(slot, "Z") for slot in ("W5", "D5"))
    ch.span(h, prep={"W5": "Z", "D5": "Z"})
    c = Contact(h, h + length, a, b, 1)
    ch.geo.contacts = [c]
    ch.change(True)
    ch.span(length, joined=True)
    ch.span(h)
    ch.change(False)
    if ch.faults != len(errors):
        raise AssertionError("unapplied fault")
    truth, fix = ch.readings([wire(a, 0) ^ wire(b, 0), wire(a, 1) ^ wire(b, 1) ^ meter(c)])
    if ch.ca.rejected:
        return "reject"
    return "pass" if truth == fix else "wrong"


@unittest.skipUnless(HAVE, "walking dependencies")
class SeamTimeTests(unittest.TestCase):
    def test_age_rule_matches_isolating_the_seam(self):
        # Exercise packed ages 0..11, on and off the seam. At closure
        # only the resident can be given the old label. The normal wall
        # absorbs a same-tick arrival with the new label.
        for d in (7, 9, 11, 17, 25, 27):
            bell = Bell(d, Resident)
            c = bell.c
            t = c.stop + 7
            ordinary, revised = (m[t][1] for m in bell.planes)
            self.assertFalse(ordinary.seams or revised.seams)
            self.assertEqual(ordinary.links, revised.links)
            q = (c.a, 1, d, 1)
            neighbor = (c.a, 1, d - 1, 1)
            self.assertIsNone(revised.neighbor(neighbor, 1, 0))
            ages = {age: 1 << age for age in range(12)}
            fields = [{q: ages.copy(), neighbor: ages.copy()}, {q: ages.copy()}, {}, {}]
            out = [0, 0]

            def pay(mask, bits):
                self.assertIn(mask, (wire(c.b, 1), wire(c.b, 1) ^ meter(c)))
                out[int(bool(mask & meter(c)))] ^= bits

            revised.clean(fields, {q: 1 << 12}, pay)
            # Isolated L1 charges would promote at (entry tick)+12.
            expected = 0
            for age, bits in ages.items():
                expiry = t - 1 - age + 12
                if expiry < c.start + 28:
                    level = bell.planes[0][expiry][2]
                    self.assertEqual(level.wall(q), wire(c.b, 1) ^ meter(c))
                    expected |= bits
            self.assertEqual(out, [((1 << 13) - 1) ^ expected, expected])
            self.assertEqual(fields, [{neighbor: ages}, {}, {}, {}])

    def test_sparse_reset_tradeoff(self):
        for d, weight in ((7, 3), (9, 3), (11, 3), (13, 4), (17, 4), (25, 4), (29, 5)):
            self.assertEqual(_minimum_weight(d, resident=True), weight)
        for d in (7, 9):
            pitch = 2*d + 2
            bell = Bell(d, Resident)
            faults = []
            for offset in range(pitch):
                t = bell.c.start + offset
                f = bell.plan(t).fault((0, "RX", ((4, 2*d),)), "Z")
                faults.append((offset, f))
            for phase in range(3):
                for first, bad in (([0, 7], False), ([0, 7, 14], True)):
                    errors = [faults[j] for j in first]
                    ch, c = _trial(d, pitch, phase, errors, resident=True)
                    self.assertEqual(ch.truth, meter(c))
                    self.assertEqual(ch.ca.word, 0 if bad else meter(c))
                    self.assertFalse(ch.ca.rejected)
                # A real regression. One hit promotes, one is caught
                # on Fine. Old and new labels differ by exactly XX.
                offset = 7 if d == 7 else 8
                errors = faults[offset:offset + 7]
                for rule in (False, True):
                    ch, c = _trial(d, pitch, phase, errors, resident=rule)
                    self.assertEqual(ch.truth, 0)
                    self.assertEqual(ch.ca.word, meter(c) if rule else 0)
                    self.assertFalse(ch.ca.rejected)

    def test_all_reset_masks(self):
        bell = Bell(7, Resident)
        items = []
        for j in range(16):
            t = bell.c.start + j
            loc = 0, "RX", ((4, 14),)
            taps, (_, x) = bell.effect([(t, bell.plan(t).fault(loc, "Z"))])
            step = 1 << j
            bits = (((1 << 65536) - 1) // ((1 << step) + 1)) << step
            items.append(((taps, x), bits))
        taps, truth = _pack(items, 1)
        for phase in range(3):
            z, x, reject, reach, _ = bell.decode(taps, truth, phase, True)
            self.assertFalse(z or reject or reach)
            self.assertEqual(min(i.bit_count() for i in range(65536) if x >> i & 1), 3)

    def test_full_timer_extension_fails_at_arbitrary_scale(self):
        class Full(OnlinePlanes):
            def __getitem__(self, t):
                planes = super().__getitem__(t)
                c, = self.sched.geom.contacts
                for k, p in enumerate(planes):
                    if (k and self.sched.delta[k] < c.stop - c.start
                            and c.stop <= p.t < c.stop + self.sched.timers[k]):
                        p.seams[c.a, c.axis] = c.b
                        p.back[c.b, c.axis] = c.a
                return planes

        for d in (7, 9, 13, 17, 25, 27, 51, 81):
            b = Bell(d, Full)
            loc = 0, "RX", ((4, 2*d),)
            faults = [(t, b.plan(t).fault(loc, "Z")) for t in range(b.c.stop-8, b.c.stop)]
            row, signs = b.effect(faults)
            self.assertEqual(signs, (0, 0))
            self.assertEqual([q[0] for q in row], [b.c.stop-8])
            taps, truth = _pack([((row, 0), 1)], 1)
            self.assertEqual(b.decode(taps, truth, 0, True)[:3], (0, 1, 0))

    def test_physical_pairs(self):
        # The rejected control leaves links open until J+28. Compare
        # with the original and the resident-only label at normal close.
        for phase, errors, expected in [
            (0, [(-4, "W5", 0, "RX", ((14, 14),), "Z"),
                 (3, "XX", 2, "CX", ((12, 10), (13, 11)), "IY")],
             ["wrong", "pass", "pass"]),
            (0, [(14, "XX", 1, "CX", ((2, 16), (3, 17)), "IY"),
                 (16, "D5", 1, "CX", ((2, 12), (3, 13)), "IY")],
             ["pass", "wrong", "pass"]),
            (1, [(16, "D5", 0, "I", ((1, 1),), "Y"),
                 (18, "D5", 1, "CX", ((2, 12), (3, 13)), "IY")],
             ["pass", "wrong", "pass"]),
        ]:
            outcomes = [_experiment(errors, phase, rule)
                        for rule in ("original", "extended", "resident")]
            self.assertEqual(outcomes, expected)

    def test_program_meter_reads_the_revised_charge(self):
        from php.walk_lake_aperture import PAIR
        from php.walk_lake_flyby import _FlybyRun

        for d in (7, 9):
            pitch = 2 * d + 2

            class Resets:
                def batch(self, t, n, shape, **options):
                    if options["join"] and n == pitch:
                        for j in (0, 7):
                            plan = _plan(d, shape, j % 2, None, None, j == 0, False)
                            yield t+j, plan.fault((0, "RX", ((4, 2*d),)), "Z")

            run = _FlybyRun(d=d, p=0, reverse=False)
            ch = run.ch
            ch.sampler = Resets()
            ch.prep("W5", "Z")
            ch.prep("D5", "Z")
            ch.span(ch.h, prep={"W5": "Z", "D5": "Z"})
            exits = []

            def trace(tag, **e):
                if tag == "edge" and e["kind"] == "exit":
                    exits.append((e["t"], e["k"], e["age"], e["mask"]))

            ch.ca.trace = trace
            self.assertEqual(run.layer([PAIR]), [(1, 1)])
            c = run.aperture
            self.assertEqual(ch.faults, 2)
            self.assertEqual(ch.t, c.stop + ch.h)
            self.assertEqual(exits, [(c.stop+7, 1, pitch-9, wire(c.b, 1) ^ meter(c))])
            self.assertFalse(ch.ca.rejected or ch.ca.reached[2])

    def test_paired_noise_regressions(self):
        # Minimal harmful subsets of d7 shots 14280, 38645 and 77983.
        for phase, errors in [
            (0, [(0, "XX", 1, "CX", ((5, 13), (4, 12)), "IZ"),
                 (5, "XX", 1, "CX", ((9, 11), (8, 12)), "XZ"),
                 (15, "XX", 1, "CX", ((7, 29), (6, 30)), "ZI")]),
            (0, [(0, "XX", 1, "CX", ((8, 14), (9, 15)), "YX"),
                 (4, "XX", 3, "CX", ((6, 12), (5, 13)), "XY"),
                 (13, "XX", 4, "CX", ((13, 29), (14, 28)), "IY")]),
            (2, [(0, "XX", 5, "MX", ((3, 13),), "Z"),
                 (5, "XX", 3, "CX", ((3, 15), (2, 14)), "YY"),
                 (15, "XX", 5, "MX", ((5, 29),), "Z")]),
        ]:
            self.assertEqual(_experiment(errors, phase, "original"), "pass")
            self.assertEqual(_experiment(errors, phase, "resident"), "wrong")
            for j in range(3):
                self.assertEqual(_experiment(errors[:j] + errors[j+1:], phase, "resident"), "pass")

    def test_transverse_rejection_is_independent(self):
        for d, length in ((7, 16), (7, 328), (9, 20), (11, 24), (17, 36)):
            v = 2*d - 14
            for dt, y, layer, x0, y0, x1, y1 in (
                (2, 11, 1, 9, 1, 8, 0),
                (3, 13, 1, 9, 1, 8, 0),
                (3, 13, 2, 8, 2, 9, 1),
                (3, 13, 4, 10, 2, 9, 1),
            ):
                errors = [
                    (length+dt, "W5", 2, "CX", ((10+v, 12+v), (11+v, y+v)), "XI"),
                    (length+4, "D5", layer, "CX", ((x0+v, y0), (x1+v, y1)), "XI"),
                ]
                for rule in ("original", "resident"):
                    result = _experiment(errors, (16-length) % 3, rule, d, length)
                    self.assertEqual(result, "reject" if d == 7 else "pass")
