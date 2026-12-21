"""Static handoff orientation and response preservation."""

import json
import os
import unittest
from importlib.util import find_spec
from pathlib import Path

HAVE = all(find_spec(lib) for lib in ("stim", "numpy", "pymatching"))
if HAVE:
    from php.walk_atlas_align import (
        _changed,
        _controller_masks,
        aligned_atlas,
        check_join,
    )
    from php.walk_parity_atlas import compile_atlas


class Handoffs(unittest.TestCase):
    @unittest.skipUnless(HAVE, "Requires walking memory dependencies")
    def test_signed_incoming_edges(self):
        first = ("CX0", False, "")
        second = ("XC1", False, "")
        result = check_join(5, first, second)["data"]
        self.assertEqual(
            (result["common"], result["bad_before"], result["bad_after"]), (350, 70, 0)
        )
        for key in first, second:
            raw = compile_atlas(5, key)
            fixed = aligned_atlas(5, key)
            self.assertEqual(fixed.last, raw.last)
            for (a, m, p), (b, n, q) in zip(raw.entries, fixed.entries, strict=True):
                self.assertEqual(m, n)
                if a == b:
                    self.assertEqual(p, q)
                else:
                    self.assertEqual(a ^ b, m)
                    self.assertEqual(q, (5 - p[0], p[1]))

    @unittest.skipUnless(HAVE and os.environ.get("GIDNEY_Y_ZIP"), "requires Y-source circuits")
    def test_dock(self):
        key = ("WAIT", True, "T")
        result = check_join(5, key, ("S", False, ""))["dock"]
        self.assertEqual((result["common"], result["bad_before"], result["bad_after"]), (21, 21, 0))
        self.assertEqual(result["changed"], 60)
        self.assertEqual(result["categories"]["single_to_binary"]["disjoint"], 14)
        self.assertEqual(result["categories"]["different_nonzero"]["intersect"], 24)
        witness = result["first_disjoint"]
        self.assertEqual(witness["transferred"], [512])
        self.assertEqual(witness["receiver"], [0, 1024])
        quotient = result["controller_on_disjoint"]
        self.assertEqual((quotient["intersect"], quotient["disjoint"]), (14, 0))
        self.assertEqual(check_join(5, key, ("DUMP", False, ""))["dock"]["common"], 0)
        # A single precompiled orientation serves both adaptive branches.
        raw = compile_atlas(5, key)
        fixed = aligned_atlas(5, key)
        for (a, m, p), (b, n, q) in zip(raw.entries, fixed.entries, strict=True):
            if m == 8192:
                self.assertEqual((b, n, q), (a ^ m, m, (5 - p[0], p[1])))
            else:
                self.assertEqual((a, m, p), (b, n, q))

    @unittest.skipUnless(HAVE, "Requires walking memory dependencies")
    def test_projection_overlap(self):
        self.assertEqual(_controller_masks("S", [0, 512, 1024, 1536]), [0, 512])
        self.assertEqual(_controller_masks("S", [3, 1027]), [3, 515])
        for key in ("T", "CHECK", "DUMP", "WAIT", "CX0"):
            self.assertEqual(_controller_masks(key, [0, 512, 1024, 1536]), [0, 512, 1024, 1536])
        # A single completion can become disjoint after conjugation.
        zero = (0, 0, None)
        target = (0, 1024, (1, 0))
        self.assertEqual(
            _changed(zero, target, 8192, "S"), ("single_to_binary", [512], [0, 1024], False)
        )
        self.assertEqual(
            _changed((8192, 8192, (1, 0)), target, 0, "S"),
            ("different_nonzero", [0, 512], [0, 1024], True),
        )
        self.assertEqual(
            _changed((0, 8192, (1, 0)), zero, 8192, "DUMP"), ("erased_to_single", [0], [0], True)
        )

    def test_recorded_all_handoffs(self):
        docs = Path(__file__).resolve().parents[1] / "docs"
        rows = json.loads((docs / "walk-atlas-align.json").read_text())
        self.assertEqual([row["d"] for row in rows], [5, 7])
        for row in rows:
            self.assertEqual(len(row["joins"]), 17)
            self.assertEqual(row["data"]["bad_after"], 0)
            self.assertGreater(row["data"]["bad_before"], 0)
            self.assertEqual(row["flipped"]["SWAP3"], [])
            self.assertEqual(row["flipped"]["T"], [])
            self.assertEqual(row["flipped"]["WAIT+Y"], [8192])
            docks = [j["dock"] for j in row["joins"] if "dock" in j]
            self.assertEqual(sum(x["common"] for x in docks), {5: 21, 7: 44}[row["d"]])
            self.assertEqual(sum(x["bad_after"] for x in docks), 0)
            data = row["categories"]["data"]
            dock = row["categories"]["dock"]
            self.assertEqual(sum(x["edges"] for x in data.values()), row["data"]["changed"])
            self.assertEqual(sum(x["disjoint"] for x in data.values()), 0)
            totals = {5: (141, 127, 14, 24), 7: (298, 265, 33, 49)}[row["d"]]
            self.assertEqual(
                tuple(
                    sum(x[key] for x in dock.values()) for key in ("edges", "intersect", "disjoint")
                ),
                totals[:3],
            )
            self.assertEqual(dock["single_to_binary"]["disjoint"], totals[2])
            results = [s["controller_on_disjoint"] for s in docks if "controller_on_disjoint" in s]
            self.assertEqual(len(results), 1)
            self.assertEqual(results[0]["intersect"], totals[2])
            self.assertEqual(results[0]["disjoint"], 0)
            self.assertEqual(len(results[0]["patterns"]), 1)
            self.assertEqual(results[0]["patterns"][0]["intersection"], [512])
            self.assertEqual(dock["different_nonzero"]["intersect"], totals[3])


if __name__ == "__main__":
    unittest.main()
