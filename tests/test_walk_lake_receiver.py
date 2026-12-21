"""Terminal wall and label checks for the all-timed walking decoder."""

import unittest
from importlib.util import find_spec
from types import SimpleNamespace

HAVE = all(find_spec(x) for x in ("stim", "numpy", "pymatching"))
if HAVE:
    from php.walk_lake_overlap import Decoder, Schedule
    from php.walk_lake_route import Contact, Life


@unittest.skipUnless(HAVE, "walking dependencies")
class ReceiverTests(unittest.TestCase):
    def setUp(self):
        # The same physical seam is used twice with three different labels.
        self.seam = (0, 0, 9, 1)
        self.interior = (2, 0, 4, 1)
        self.geom = SimpleNamespace(
            d=9,
            contacts=[Contact(10, 30, 0, 1, 0), Contact(40, 60, 0, 1, 0)],
            life=[Life(0, 0), Life(1, 0), Life(2, 10, "X", 30, "X")],
            faces={("birth", 2, 0): 0, ("end", 2, 0): 8},
            times=80,
            site=[self.seam, self.interior],
            phi=[0, 0],
            time=[0, 0],
            lip=lambda i, s, side, t: 1 if t < 30 else 2 if t < 60 else 4,
        )
        self.s = Schedule(self.geom, timers=(2, 3), drift_periods=(0, 0), receiver=True)

    def replay(self, t, hits):
        self.geom.time = [t, t]
        ca = Decoder(self.s)
        ca.run({t: hits})
        self.assertEqual(ca.residual(), (0, 0))
        self.assertLessEqual(ca.t, t + sum(self.s.timers) + 1)
        return ca

    def test_only_stored_levels_are_timed_and_counted(self):
        self.assertEqual((self.s.tops, self.s.intervals), ([], {}))
        self.assertEqual(self.s.delta, [0, 2, 5])
        ca = self.replay(16, {0: 1, 1: 2})
        # Open seam and live interior both fail closed on tick 21.
        self.assertEqual(ca.t, 22)
        self.assertEqual(ca.reached, [3, 3])
        self.assertEqual((ca.received, ca.rejected), (3, 3))
        self.assertEqual((ca.seam, ca.prepared, ca.read), (0, 0, 0))
        self.assertFalse(any(ca.output))

    def test_half_open_join_and_zero_label(self):
        # At t=19 the last real seam and new patch are open. The virtual
        # receiver opens both at 20. Zero is a valid preparation label.
        before = self.replay(14, {0: 1, 1: 2})
        self.assertEqual((before.received, before.rejected), (3, 0))
        self.assertEqual((before.seam, before.prepared, before.read), (1, 2, 0))
        self.assertEqual(before.output[:4], [1, 0, 0, 0])
        at = self.replay(15, {0: 1, 1: 2})
        self.assertEqual((at.received, at.rejected), (3, 3))
        self.assertFalse(any(at.output))

    def test_split_wins_over_expiry_and_reuse_changes_label(self):
        # The real top closes at 32 before promotion. Pay its new lip
        # and end labels without ever sending those sites to the receiver.
        ca = self.replay(27, {0: 1, 1: 2})
        self.assertEqual(ca.reached, [3, 3])
        self.assertEqual((ca.received, ca.rejected), (0, 0))
        self.assertEqual(ca.output[:4], [0, 1, 0, 2])
        later = self.replay(44, {0: 4})
        self.assertEqual((later.received, later.seam, later.rejected), (4, 4, 0))
        self.assertEqual(later.output[:4], [0, 4, 0, 0])

    def test_virtual_split_read_and_repeated_exit(self):
        # Probe the receiver independently including sites normally erased
        # by an earlier real wall. Parity XOR and lane flags are distinct.
        ca = Decoder(self.s)
        ca._receive(34, {self.seam: 1, self.interior: 2})
        self.assertEqual((ca.received, ca.rejected), (3, 3))
        ca._receive(35, {self.seam: 4, self.interior: 8, (2, 0, 4, 2): 8})
        self.assertEqual((ca.received, ca.rejected), (15, 3))
        self.assertEqual((ca.seam, ca.prepared, ca.read), (4, 0, 8))
        self.assertEqual(ca.output[:4], [0, 4, 0, 0])
        ca._receive(65, {self.seam: 16})
        self.assertEqual(ca.output[:4], [0, 4, 16, 0])

    def test_center_copies_and_retained_departures_on_last_plane(self):
        from php.walk_lake_drift import memory_schedule

        geom = memory_schedule(65, 5, (6,), 2, row=False, fine=True).geom
        s = Schedule(
            geom,
            timers=(7, 6),
            drift_periods=(0, 10),
            live_radii=(5, 2, 1),
            receiver=True,
            retain_departures=True,
        )
        ca = Decoder(s, phase=2)
        origin = (0, 0, 16, 6)
        for f in ca.fields[-1]:
            f.update({origin: {0: 1}, (0, 0, 12, 7): {0: 1}})
        for _ in range(4):
            ca.push({})
        self.assertEqual([f[origin] for f in ca.fields[-1][1:]], [{4: 1}] * 3)
        # On a drift, the stationary copy pulls the charge back to column 33.
        ca = Decoder(s, phase=1)
        center = (0, 0, 33, 6)
        for f in ca.fields[-1]:
            f[center] = {0: 1}
        ca.push({})
        self.assertEqual(ca.fields[-1][0], {center: {1: 1}})
        for _ in range(5):
            ca.push({})
        self.assertEqual((ca.received, ca.rejected), (1, 1))
        self.assertEqual(ca.residual(), (0, 0))

    def test_staggered_overflow_matches_isolated_stack(self):
        from php.walk_lake_stack import inputs, simulate

        rows, _ = inputs(5, 4, 4, shots=64)
        events = {}
        geom = SimpleNamespace(
            d=129,
            life=[Life(0, 0)],
            contacts=[],
            times=len(rows),
            site=[],
            time=[],
            phi=[],
        )
        for t, row in rows.items():
            events[t] = {}
            for (x, y), bits in row.items():
                events[t][len(geom.site)] = bits
                geom.site.append((0, 0, 64 + x, 30 + y))
                geom.time.append(t)
                geom.phi.append(0)
        s = Schedule(
            geom,
            timers=(6, 12),
            drift_periods=(3, 3),
            receiver=True,
            retain_departures=True,
        )
        for phase in range(3):
            ref = simulate(rows, s.timers, 3, phase)
            ca = Decoder(s, phase)
            ca.run(events)
            self.assertEqual([b.bit_count() for b in ca.reached], ref["reached"])
            self.assertEqual(ca.received.bit_count(), ref["overflow"])
            self.assertGreater(ca.received, 0)
            self.assertEqual(ca.received, ca.rejected)
            self.assertEqual(ca.residual(), (0, 0))
            self.assertLessEqual(ca.t, len(rows) + s.delta[-1])
