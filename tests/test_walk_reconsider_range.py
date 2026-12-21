"""Exercise the physical finite-reach witness and validate the stored larger distances."""

import json
import unittest
from importlib.util import find_spec
from pathlib import Path
from shutil import which

HAVE = find_spec("stim") and find_spec("pymatching") and which("c++")
DATA = Path(__file__).resolve().parents[1] / "docs/walk-reconsider-range.json"


class RangeTests(unittest.TestCase):
    @unittest.skipUnless(HAVE, "needs walking dependencies and a C++ compiler")
    def test_physical_d9(self):
        from php.walk_reconsider_range import witness

        replay = witness(9)
        self.assertEqual(json.loads(json.dumps(replay)), json.loads(DATA.read_text())["runs"][0])
        (case,) = replay["cases"]
        self.assertEqual(case["wires"], [81, 82, 83, 84])
        self.assertEqual(case["positions"], [(18, 2, 0), (18, 6, 0)])

    def test_stored_signs_and_distances(self):
        data = json.loads(DATA.read_text())["runs"]
        self.assertEqual([run["d"] for run in data], [9, 11, 13])
        for run in data:
            d = run["d"]
            self.assertEqual(run["retirement"], run["round"] + d)
            self.assertEqual([r["faults"] for r in run["cases"]], [4] if d == 9 else [4, 5])
            for row in run["cases"]:
                n = row["faults"]
                self.assertLess(2 * n, d)
                self.assertEqual(row["pair_distance"], n)
                self.assertEqual(sum(row["boundary_distances"]), d - n)
                hits = set()
                for edge in row["single_hits"]:
                    hits.symmetric_difference_update(edge)
                self.assertEqual(sorted(hits), row["hits"])
                a, b = row["hits"]
                self.assertEqual(row["true_x0"], row["matching_x0"])
                for radius in (3, 4):
                    result = row["radii"][str(radius)]
                    self.assertEqual(result["predicted_x0"] ^ row["true_x0"], int(radius < n))
                    exits = [[a, None], [b, None]]
                    pair = [[a, b], [b, a]]
                    self.assertEqual(result["chosen"], exits if radius < n else pair)
                    if radius == n - 1:
                        self.assertEqual(result["wrong_proper_subsets"], 0)
