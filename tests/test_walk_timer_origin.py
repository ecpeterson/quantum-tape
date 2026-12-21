"""Regression for the origin of the four-update timer failure."""

import unittest
from importlib.util import find_spec
from shutil import which

HAVE = all(find_spec(p) for p in ("numpy", "stim", "pymatching"))
if HAVE:
    from php.walk_hierarchy import Hierarchy
    from php.walk_hierarchy_probe import phase_probe
    from php.walk_timer_origin import (
        direct,
        filtered,
        full_resolution,
        rotated,
        unrotated,
    )


@unittest.skipUnless(HAVE, "requires the walking dependencies")
class TestOrigin(unittest.TestCase):
    def test_stim(self):
        expected = unrotated(17, 2, 4)
        self.assertEqual(expected["hits"], [(4, 2, 0), (4, 15, 0)])
        self.assertEqual(expected["truth"], 1)
        for walking in (False, True):
            observed = rotated(17, walking)
            self.assertEqual(observed["hits"], expected["hits"])
            self.assertEqual(observed["truth"], expected["truth"])

    def test_unfiltered(self):
        self.assertEqual(unrotated(17, 1, 6)["truth"], 1)
        for m in range(3, 8):
            d = 2**m + 1
            row = direct(d, 1, 6, 4)
            self.assertEqual(row["landings"], [[2 ** (m - k), 6 * 2**k, 6] for k in range(m - 1)])
            self.assertEqual(row["finish"], 9 * 2 ** (m - 2))
            self.assertEqual(row["prediction"], 0)
            self.assertEqual(direct(d, 1, 6, 10)["prediction"], 1)
            self.assertEqual(direct(d, 1, 6, 4, shrink=False)["prediction"], 1)

    def test_filter(self):
        self.assertEqual(direct(17, 2, 4, 4)["prediction"], 0)
        for timer in (4, 10):
            self.assertEqual(filtered(17, 1, timer), direct(17, 2, 6, timer))
            self.assertEqual(filtered(17, 2, timer)["prediction"], 1)

    def test_extra_residence(self):
        self.assertEqual(phase_probe(17, 10)["wrong"], 16)
        self.assertEqual(phase_probe(17, 20)["wrong"], 24)
        spaced = phase_probe(33, 20)
        self.assertEqual(spaced["wrong"], 0)
        self.assertEqual(spaced["ever"], [80, 0, 0, 0, 0])

    def test_two_level_exit(self):
        # Period 20 covers every relative phase of the two active grids.
        # Exercise both rounded and exact parent widths. Each bit is one
        # independent pair entering the fine grid at a different time.
        for d in (33, 35, 37, 63, 65, 129):
            grid = Hierarchy(d)
            expected = {}
            for t in range(20):
                parent = (t + 10 + 2 + 1) // 2
                tick = 2 * (parent + 1 + (-parent) % 10)
                expected[tick] = expected.get(tick, 0) | (1 << t)
            for now in range(max(expected) + 1):
                inputs = {(2, 0): 1 << now, (d - 2, 0): 1 << now} if now < 20 else {}
                old = grid.cut
                busy = grid.advance(inputs)
                self.assertEqual(grid.cut ^ old, expected.get(now, 0))
            self.assertEqual(busy, 0)
            self.assertEqual(grid.cut, (1 << 20) - 1)
            self.assertEqual(grid.reached[:2], [grid.cut, grid.cut])
            self.assertFalse(any(grid.reached[2:]))

    @unittest.skipUnless(which("c++"), "requires native benchmark compiler")
    def test_full_resolution(self):
        for faults in full_resolution(17).values():
            self.assertFalse(faults["wrong_times"])
            self.assertFalse(faults["unfinished_times"])


if __name__ == "__main__":
    unittest.main()
