"""Graph and independent physical checks of the multi-boundary obstruction."""
from importlib.util import find_spec
from itertools import pairwise
import unittest


HAVE = all(find_spec(x) for x in ("stim", "numpy", "pymatching"))


@unittest.skipUnless(HAVE, "walking dependencies")
class AtlasWitnessTests(unittest.TestCase):
    def test_factory_phases(self):
        from php.walk_atlas_witness import witness

        for lap, clear in ((10, 76), (18, 60)):
            for name in ("S+NARROW", "DUMP+NARROW"):
                result = witness(7, name, lap=lap)
                self.assertEqual(result["clear_row"], clear)
                self.assertEqual(result["correction"], 16)
                self.assertEqual([(f["tick"], f["qubit"]) for f in result["faults"]],
                                 [(49, 8), (55, 64), (61, 9)])

    def test_local_stencil(self):
        from php.walk_atlas_witness import coordinates, routes
        from php.walk_bottom_local import neighbors

        for d in (*range(5, 34, 2), 65, 129, 257):
            k = d // 2
            for h in range(3, k+2):
                chain = coordinates(d, h)
                paths = routes(d, h)
                self.assertEqual([len(r) for r in paths], [k+1, k, k+1, k+1, k])
                self.assertEqual(paths[1][-1], (d, d-1, 0))
                self.assertEqual(paths[3][-1], (d+1, d-1, 2))
                self.assertEqual(paths[4][-1], (2*d-1, d-1, 0))
                for route in (chain, *paths):
                    for u, v in pairwise(route):
                        self.assertIn(v, neighbors(d, "walk", u))

    def test_reset_faults(self):
        from php.walk_atlas_witness import witness

        for h in (3, 4):
            with self.subTest(span=h):
                result = witness(7, span=h)
                self.assertEqual([f["tick"] for f in result["faults"]],
                                 list(range(67-6*h, 67, 6)))
                self.assertEqual(result["vertices"][-4:], (2352, 2648, 2944, 3240))
                self.assertEqual(result["endpoints"], [(16, 17, (3, 0)), (0, 16, (3, 0))])
                self.assertEqual(result["actual"], 0)
                self.assertEqual(result["correction"], 16)
