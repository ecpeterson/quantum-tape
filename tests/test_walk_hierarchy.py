"""Spatial hierarchy, timing bound, and lab-frame bitwise replay."""

import unittest
from importlib.util import find_spec
from shutil import which

BASE = all(find_spec(lib) for lib in ("stim", "pymatching", "numpy"))
if BASE:
    import numpy as np

    from php.walk_bottom_local import Bottom
    from php.walk_hierarchy import Filter, Hierarchy, deadline, levels, run
    from php.walk_hierarchy_probe import boundary, phase_probe
    from php.walk_hierarchy_rtl import verify


@unittest.skipUnless(BASE, "Requires walking memory dependencies")
class TestHierarchy(unittest.TestCase):
    def test_closed_deadline(self):
        # Vary the last input phase, even for uneven half-widths.
        rng = np.random.default_rng(418)
        self.assertEqual(deadline(levels(9), 140), 204)
        for d in (5, 7, 9, 11, 17):
            layout = levels(d)
            for low, high in zip(layout, layout[1:]):
                self.assertEqual(set(map(low.parent, low.sites)), set(high.sites))
                self.assertEqual(low.stride * 2, high.stride)
            for t in (1, 11, 16):
                phi = rng.random((21, t, d - 1, (d + 1) // 2)) < 0.09
                a, b, _, tail = run(phi)
                self.assertFalse(b.any())
                self.assertLessEqual(len(tail) - 1, deadline(layout, t - 1) - t + 1)
                # A further quiet interval cannot flip the cut.
                data = np.pad(phi, ((0, 0), (0, len(tail) + 2), (0, 0), (0, 0)))
                c, b, _, _ = run(data)
                self.assertFalse(b.any())
                np.testing.assert_array_equal(a, c)

    def test_bottom_against_existing_filter(self):
        for d in (5, 7, 9, 13):
            for gait in ("walk", "cross"):
                f = Filter(d, gait, 2)
                b = Bottom(d, gait)
                sites = levels(d)[0].sites
                for t, row in enumerate(np.random.default_rng(d).random((60, len(sites))) < 0.25):
                    promoted, cut = f.push(t, row.astype(int).tolist())
                    incoming = [(t, x, 2 * y + (x % 2 == 0)) for (x, y), m in zip(sites, row) if m]
                    self.assertEqual((set(promoted), cut), b.push(t, incoming))

    def test_timed_promotions(self):
        ca = Hierarchy(9)
        activity = []
        for t in range(85):
            hits = [0] * 40
            if t == 4:
                hits[15] = 1
            busy, frame = ca.push(hits, True)
            for k, step in enumerate(frame["levels"]):
                if step["incoming"]:
                    activity.append((t, k))
            if t == 16:
                self.assertTrue(busy)
                self.assertTrue(ca.pipes[0][1])
        self.assertEqual(activity, [(6, 0), (18, 1), (44, 2)])
        self.assertFalse(busy)

    def test_opposite_edges(self):
        # At d=9 the new timer still misses the four edge faults.
        for d in (9, 17, 33):
            phi = boundary(d)[None]
            for timer in (4, 10):
                wrong = timer == 4 or d == 9
                a, b, _, _ = run(phi, timer=timer)
                self.assertFalse(b[0])
                self.assertEqual(not a[0], wrong)
                self.assertEqual(phase_probe(d, timer)["wrong_at_four"], wrong)
        self.assertEqual(phase_probe(33, 10)["wrong"], 0)

    @unittest.skipUnless(which("iverilog") and which("vvp"), "requires Icarus")
    def test_clocked_ring(self):
        phi = np.zeros((6, 8, 5), bool)
        phi[4, 3, 0] = 1
        result = verify(9, [("single", phi, 0, 79), ("opposite edges", boundary(9), 1, 12)])
        self.assertEqual(result["cycles"], 69)
        self.assertEqual(result["cases"][0]["reached"], [1, 1, 1])
        self.assertEqual(result["cases"][1]["prediction"], 0)


if __name__ == "__main__":
    unittest.main()
