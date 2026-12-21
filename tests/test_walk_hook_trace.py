"""Outgoing weight versus the sign transported to the next round."""

import unittest
from importlib.util import find_spec
from shutil import which

HAVE = find_spec("stim") and find_spec("pymatching")
if HAVE:
    from php.walk_bottom_circuit import locations
    from php.walk_circuit import checks
    from php.walk_hook_trace import Round, project, run, scan
    from php.walk_lake_path import physical


@unittest.skipUnless(HAVE, "needs walk extras")
class WalkingHooks(unittest.TestCase):
    def test_pair_and_sign(self):
        r = Round(7, 0)
        self.assertIn(((5, 3), (6, 2)), r.layer.cx[1])
        tr = r.trace(2, [(5, 3)])
        self.assertEqual(tr["outgoing"], [(4, 4), (6, 4)])
        self.assertEqual(tr["weight"], 2)
        self.assertEqual(tr["flipped_records"], [(3, 3)])
        self.assertEqual(tr["earlier"], [(4, 4)])
        self.assertEqual(tr["outgoing_syndrome"], [(3, 3), (7, 3)])
        self.assertEqual(tr["expansion_flips"], [(3, 3)])
        self.assertEqual(tr["later"], [(7, 3)])
        self.assertEqual(r.signature(0, tr), ((17, 36), False))
        self.assertEqual(r.span(tr), 1)

    def test_weight_modulo_stabilizers(self):
        for b in "XZ":
            r = Round(7, 1, b)
            for basis, row in checks(7, 2).values():
                if basis == b:
                    self.assertEqual(r.trace(4, row)["weight"], 0)
                    self.assertEqual(r.trace(4, sorted(row)[1:])["weight"], 1)

    def test_static_ancilla(self):
        r = Round(7, 0, stationary=True)
        self.assertEqual(r.layer.reset[8, 6], "X")
        self.assertIn(((8, 6), (9, 5)), r.layer.cx[1])
        tr = r.trace(2, [(8, 6)])
        self.assertEqual(tr["outgoing"], [(7, 5), (7, 7)])
        self.assertEqual(tr["weight"], 2)
        self.assertEqual(r.span(tr), 0)
        exp = physical(5, 0.001, "static_idle")
        sigs, gates = locations(exp.circuit)
        project(exp, {s: i for i, s in enumerate(sigs)}, gates, stationary=True)

    def test_merged_interior(self):
        for t in (0, 1):
            for b in "XZ":
                r = Round(7, t, b, width=15)
                row = scan(r)
                self.assertEqual(row["max_span"], 1)
                self.assertGreater(row["pair_1_leg"], 0)
                self.assertEqual(row["pair_1_leg"] + row["pair_2_leg"], row["pair_span_1"])

    @unittest.skipUnless(which("c++"), "needs C++17")
    def test_physical_witnesses(self):
        result = run()
        self.assertEqual(result["checked_locations"], 3143)
        self.assertEqual(result["checked_outcomes"], 22589)
        cases = result["rotated"]["failed"]
        self.assertEqual(cases["pairs"], 719)
        self.assertEqual(cases["always_involves_pair_spread"], 505)
        self.assertEqual(cases["never_involves_pair_spread"], 213)
        self.assertEqual(cases["mixed"], 1)
        self.assertEqual(cases["admits_measurements_only"], 31)
        self.assertEqual(cases["outcomes_without_pair_spread"], 78998)
        self.assertEqual(cases["outcomes"], 165502)
        self.assertEqual(result["propagated_control"]["detectors"], [17, 36])
        pair = result["measurement_pair"]
        self.assertEqual(pair["detectors"], [1, 28, 44])
        self.assertTrue(all(f["noise"] == "M" and f["weight"] == 0 for f in pair["faults"]))
        self.assertEqual(pair["logical"], 1)
        self.assertEqual(pair["rotated"], {"predicted": 0, "pending": False})
        self.assertEqual(pair["spacetime"], {"predicted": 1, "pending": False})
        triple = result["final_idle_triple"]
        self.assertEqual(triple["detectors"], [176, 184, 188])
        self.assertTrue(all(f["tick"] == 42 and f["weight"] == 1 for f in triple["faults"]))
        self.assertEqual(triple["spacetime"], {"predicted": 0, "pending": False})
        self.assertEqual(triple["logical"], 1)
        self.assertEqual(triple["matching"], 1)
