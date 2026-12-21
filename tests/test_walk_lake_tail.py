"""Message cleanup after the final charge has gone."""

import unittest
from importlib.util import find_spec
from types import SimpleNamespace

from php.walk_lake_tail import box_trial, tail_bound, wrap_control

HAVE = all(find_spec(x) for x in ("stim", "numpy", "pymatching"))


class TailTests(unittest.TestCase):
    def test_bound_uses_coordinate_differences(self):
        self.assertEqual([tail_bound(s) for s in (0, 1, 2, 3, 14)], [8, 8, 16, 16, 64])
        for bad in (-1, 1.5, True):
            with self.assertRaises(ValueError):
                tail_bound(bad)

    @unittest.skipUnless(HAVE, "walking dependencies")
    def test_all_phases_with_central_copies(self):
        for cut, expected in (
            (False, [(4, 9), (5, 11), (4, 8), (4, 8), (4, 6)]),
            (True, [(4, 8), (5, 9), (4, 7), (4, 8), (3, 6)]),
        ):
            actual = [
                box_trial(4, 3, -1, period, phase, cut=cut)
                for period in (2, 3)
                for phase in range(period)
            ]
            self.assertEqual(actual, expected)

    @unittest.skipUnless(HAVE, "walking dependencies")
    def test_timer_and_periodic_counterexample(self):
        self.assertEqual(
            [box_trial(8, 8, -3, 2, 1, limit=6, age=a)[1] for a in range(6)],
            [5, 4, 3, 2, 1, 1],
        )
        self.assertEqual(
            wrap_control(), {"untimed_fixed_point": True, "timer_6_clearance": 5}
        )

    @unittest.skipUnless(HAVE, "walking dependencies")
    def test_narrow_contacts_preserve_unwrapped_coordinates(self):
        from php.walk_lake_lift import _xy
        from php.walk_lake_route import history

        d, h = 9, 5
        life, contacts, _ = history(d)
        geom = SimpleNamespace(d=d, life=life)
        self.assertTrue(contacts)
        for c in contacts:
            # The extra column between patches belongs to the first patch.
            x, y = _xy(geom, (c.a, c.axis, d, 0))
            self.assertEqual(_xy(geom, (c.b, c.axis, 1, 0)), (x + 1, y))
            x, y = _xy(geom, (c.a, 1 - c.axis, 1, h - 1))
            self.assertEqual(_xy(geom, (c.b, 1 - c.axis, 1, 0)), (x, y + 1))
