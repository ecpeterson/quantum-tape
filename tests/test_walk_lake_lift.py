"""Boundary labels and short paths in the fine-to-upper reduction."""

import unittest
from copy import copy
from importlib.util import find_spec
from types import SimpleNamespace

HAVE = all(find_spec(x) for x in ("stim", "numpy", "pymatching"))


@unittest.skipUnless(HAVE, "walking dependencies")
class LiftTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from php.walk_lake_overlap import compile_schedule, guarded_schedule

        cls.g, o = compile_schedule(7)
        cls.schedule = guarded_schedule(o.geom)
        cls.upper = [row[1] for row in cls.schedule.planes]

    def test_narrow(self):
        from php.walk_lake_lift import lift

        out = lift(self.g, self.schedule)
        self.assertEqual((out["max_length"], out["max_time"]), (16, 8))
        self.assertEqual(
            out["raw_pair"]["edges"] + out["raw_single"]["edges"], len(self.g.arcs)
        )
        self.assertEqual(out["raw_pair"]["routes"]["detour"], 1010)
        self.assertEqual(out["motion"]["routes"]["detour"], 420)
        self.assertEqual(out["wait"]["max_length"], 1)
        self.assertEqual(out["absorption"]["edges"], 232)

    def test_wait_for_transverse_link(self):
        from php.walk_lake_lift import _pair

        c = self.schedule.geom.contacts[0]
        q, h = (c.a, 0, 3, 3), (c.b, 0, 3, 0)
        args = self.upper, c.start, q, c.start, h
        self.assertEqual(_pair(*args, 7), ("detour", 15, 7))
        with self.assertRaisesRegex(ValueError, "missing local path"):
            _pair(*args, 6)

    def test_distinct_seam_epochs(self):
        from php.walk_lake_lift import _face

        geom = self.schedule.geom
        c = geom.contacts[0]
        q = (c.a, c.axis, geom.d, 0)
        old, new = (geom.lip(c.a, c.axis, 1, t) for t in (c.start, c.stop))
        self.assertNotEqual(old, new)
        self.assertEqual(_face(self.upper, c.start, q, old, 7), ("vanish", 0, 0))
        self.assertEqual(_face(self.upper, c.start + 14, q, old, 7), ("temporal", 1, 1))
        self.assertEqual(_face(self.upper, c.stop - 1, q, new, 7), ("temporal", 8, 8))
        with self.assertRaisesRegex(ValueError, "unequal closed labels"):
            _face(self.upper, c.start, q, new, 7)

    def test_no_time_wrap_or_truncated_tail(self):
        from php.walk_lake_lift import _face, lift

        q = (1, 0, 3, 1)
        terminal = self.upper[-1].wall(q)
        self.assertIsNotNone(terminal)
        with self.assertRaisesRegex(ValueError, "missing local tap"):
            _face(self.upper, 0, q, terminal, 7)
        schedule = copy(self.schedule)
        schedule.planes = schedule.planes[: schedule.geom.times + 7]
        with self.assertRaisesRegex(ValueError, "missing upper drain interval"):
            lift(self.g, schedule)

    def test_reject_bad_fault_label(self):
        from php.walk_lake_lift import lift

        g = copy(self.g)
        g.bound = dict(g.bound)
        g.bound[min(g.bound)] ^= 1 << 16
        with self.assertRaisesRegex(
            ValueError, "missing local tap|unequal closed labels"
        ):
            lift(g, self.schedule)

    def test_intact_two_sector_signs(self):
        import stim

        from php.walk_lake_lift import intact

        c = stim.Circuit("""
            CORRELATED_ERROR(0.01) X0 X1 X2
            M 0 1 2
            DETECTOR rec[-3]
            DETECTOR rec[-2]
            DETECTOR rec[-1]
            OBSERVABLE_INCLUDE(0) rec[-1]
        """)
        geom = SimpleNamespace(site=[(0, 0), (0, 0), (0, 1)])
        g = SimpleNamespace(
            near=[{1: 3}, {0: 3}, {}],
            bound={2: 2},
            pos=[(1, 2, 3), (2, 4, 3), (1, 3, 4)],
        )
        out = intact(g, geom, c)
        self.assertEqual(out["max_span_txy"], [1, 2, 1])
        self.assertEqual(out["sectors"], {"2Z 1X": 1})
        g.bound[2] = 0
        with self.assertRaisesRegex(ValueError, "sign mismatch"):
            intact(g, geom, c)
