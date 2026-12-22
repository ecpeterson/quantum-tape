"""One-pitch contact. These tests include known finite-size failures."""

import unittest

from tests.test_walk_lake_loop_bell import HAVE


@unittest.skipUnless(HAVE, "walking dependencies")
class ShortContactTests(unittest.TestCase):
    def test_cut_is_linear_and_only_condensing_seams_disappear(self):
        from php.walk_lake_short import Bell

        for d in (7, 9, 17, 19, 25, 27, 79, 81):
            bell = Bell(d)
            cal, link = bell.schedule, bell.c
            cut = cal.delta[bell.cut]
            p = 2 * d + 2
            self.assertLessEqual(p, cut)
            self.assertLess(cut, 3 * p - 2)
            for i, timer in enumerate(cal.timers):
                delay = cal.delta[i]
                for t in (link.start + delay, link.start + 2 * delay,
                          link.stop + delay - 1, link.stop + delay,
                          link.stop + delay + timer - 1, link.stop + delay + timer):
                    plane, forced = (model[t][i] for model in bell.planes)
                    self.assertEqual(bool(plane.seams), link.start + 2*delay <= t < link.stop + delay)
                    self.assertEqual(bool(plane.links),
                                     link.start + delay <= t < link.stop + delay + timer)
                    self.assertEqual(plane.links, forced.links)
                    self.assertEqual(plane.t, forced.t)
                    if i < bell.cut:
                        self.assertEqual(plane.seams, forced.seams)
                    else:
                        self.assertFalse(plane.seams)
                        self.assertEqual(bool(forced.seams), link.start <= t-delay < link.stop)

    def test_actual_reset_masks(self):
        # Exercise the full motion rule on all 65,536 masks. Independently
        # check the reduced transfer calculation and the two-flip witness.
        from php.walk_lake_short import Bell, _pack
        from tests.test_walk_lake_short_time import _minimum_weight

        b = Bell(7)
        location = 0, "RX", ((4, 14),)
        masks = (1 << 65536) - 1
        items = []
        for j in range(16):
            t = b.c.start + j
            q, (z, x) = b.effect([(t, b.plan(t).fault(location, "Z"))])
            self.assertFalse(z)
            step = 1 << j
            word = (masks // ((1 << step) + 1)) << step
            items.append(((q, x), word))
        hits, truth = _pack(items, 1)
        outcomes = [b.decode(hits, truth, phase)[:4] for phase in range(3)]
        self.assertEqual(outcomes[0], outcomes[1])
        self.assertEqual(outcomes[1], outcomes[2])
        z, wrong, reject, reach = outcomes[0]
        self.assertFalse(z or reject or reach)
        self.assertTrue(wrong & (1 << 129))  # faults at offsets 0 and 7
        for j in range(16):
            self.assertFalse(wrong & (1 << (1 << j)))
        self.assertEqual(_minimum_weight(7), 2)

    def test_opposite_effects_of_forcing_a_skipped_plane_open(self):
        # Verify two outcomes of the packed row sweep by scalar replay.
        from php.walk_lake_channel import Channel, Contact, meter, wire
        from php.walk_lake_rect import _plan
        from php.walk_lake_short import _Forced

        def replay(offset, points, force):
            class Idles:
                def batch(self, t, n, shape, **opts):
                    if opts["join"]:
                        plan = _plan(25, "vertical", 0, None, None, not offset, False)
                        for u in points:
                            loc = (0, "I", ((5, 2*u + 1),))
                            if loc not in plan.locations:
                                raise AssertionError("not a physical idle")
                            yield t + offset, plan.fault(loc, "Z")

            payments = []

            def trace(tag, **e):
                if tag == "edge" and e["mask"] is not None:
                    payments.append((e["t"] - c.start, e["k"], e["mask"]))

            ch = Channel(25, phase=1, trace=trace, sampler=Idles())
            a, b = (ch.prep(slot, "Z") for slot in ("W5", "D5"))
            ch.span(ch.h, prep={"W5": "Z", "D5": "Z"})
            c = Contact(ch.t, ch.t + 52, a, b, 1)
            ch.geo.contacts = [c]
            if force:
                ch.ca.schedule.planes = _Forced(ch.ca.schedule)
            ch.change(True)
            ch.span(52, joined=True)
            ch.span(ch.h)
            ch.change(False)
            self.assertTrue(ch.ca.reached[3])
            self.assertFalse(ch.ca.rejected)
            raw, decoded = ch.readings([wire(a, 0) ^ wire(b, 0), wire(a, 1) ^ wire(b, 1) ^ meter(c)])
            self.assertEqual(raw[0], decoded[0])
            return raw[1] ^ decoded[1], payments

        # As the physical join runs from 0 to 52, L3's delayed wall changes
        # at 107. Old and new payment masks differ by the XX bit (4).
        for j, points, earlier, bad in ((26, range(33, 40), 95, 1), (0, range(8, 14), 55, 0)):
            original, old = replay(j, points, False)
            forced, new = replay(j, points, True)
            self.assertEqual(original, bad)
            self.assertEqual(old[:-1], new[:-1])
            self.assertEqual(old[-1], (earlier, 3, 20))
            self.assertEqual(new[-1], (107, 3, 16))
            self.assertEqual(forced, bad ^ 1)

    def test_lifted_sample_failures(self):
        # Subsets of independent sampled failures, translated relative
        # to the nearer divider and the high transverse end of a patch.
        from php.walk_lake_short import Bell
        from tests.test_walk_lake_short_time import _trial

        cases = [
            (9, 1, ("R.R", "..."), [
                (13, 5, "M", ((17, 7),), "X"),
                (15, 1, "CX", ((12, 14), (13, 13)), "YI"),
                (15, 2, "CX", ((10, 12), (11, 13)), "YI"),
            ]),
            (17, 3, ("XX.", "XX.", "..."), [
                (15, 4, "CX", ((26, 54), (25, 55)), "ZZ"),
                (16, 5, "MX", ((23, 53),), "Z"),
                (19, 4, "CX", ((29, 49), (30, 48)), "ZZ"),
                (20, 5, "MX", ((21, 51),), "Z"),
            ]),
            (17, 3, ("..X", "..X", "..."), [
                (8, 5, "MX", ((9, 59),), "Z"),
                (9, 5, "MX", ((15, 55),), "Z"),
                (9, 5, "MX", ((23, 55),), "Z"),
                (12, 3, "CX", ((33, 51), (32, 52)), "YY"),
            ]),
            (27, 1, ("XXX", "...", "..."), [
                (40, 5, "MX", ((31, 29),), "Z"),
                (42, 2, "CX", ((36, 34), (37, 33)), "YZ"),
                (42, 4, "CX", ((28, 28), (27, 27)), "ZX"),
                (44, 5, "MX", ((27, 25),), "Z"),
                (47, 2, "CX", ((28, 22), (29, 23)), "IZ"),
            ]),
        ]
        for start, scale, outcomes, faults in cases:
            for j, expected in enumerate(outcomes):
                d = start + 4*j
                bell = Bell(d)
                physical = []
                for dt, layer, op, sites, pauli in faults:
                    plan = bell.plan(bell.c.start + dt)
                    shifted = tuple((x + 8*j, y + 4*j*scale) for x, y in sites)
                    location = layer, op, shifted
                    self.assertIn(location, plan.locations)
                    physical.append((dt, plan.fault(location, pauli)))
                for phase, outcome in enumerate(expected):
                    ch, _ = _trial(d, 2*d + 2, phase, physical)
                    truth, fix = ch.readings(bell.masks)
                    self.assertEqual("R" if ch.ca.rejected else "X" if truth != fix else ".", outcome)
