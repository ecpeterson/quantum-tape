"""Regression tests for the ordinary-walk decoder diagnosis."""

import unittest
from importlib.util import find_spec

HAVE = find_spec("stim") and find_spec("pymatching")
if HAVE:
    from php.walk_dual_witness import examples, trial


@unittest.skipUnless(HAVE, "needs walk extras")
class WitnessTests(unittest.TestCase):
    def test_d7_physical_triples(self):
        cases = examples()
        for name, row in cases.items():
            with self.subTest(name=name):
                self.assertEqual(len(row["faults"]), 3)
                self.assertEqual(row["rolling"], 1)
                self.assertEqual(row["actual"], 0)
                self.assertEqual(row["matching"], 0)
                self.assertFalse(row["trace"][-1]["pending"])
                self.assertFalse(row["trace"][-1]["promoted"])
        pair = cases["two_exits"]
        self.assertEqual(pair["hits"], [12029, 12042])
        self.assertFalse(any(row["promoted"] for row in pair["trace"]))
        self.assertEqual(pair["trace"][2]["x0"], 1)
        hint = cases["ignored_hint"]
        self.assertEqual(len(hint["hits"]), 5)
        rows = {row["round"]: row for row in hint["trace"]}
        self.assertEqual(rows[49]["hints"], {11561: [0]})
        self.assertEqual(rows[50]["pending"], [12032])
        self.assertEqual(rows[52]["promoted"], [12032])
        self.assertEqual(rows[57]["x0"], 1)

    def test_d5_bulk_accounting(self):
        row = trial(5, 0, 500)
        self.assertEqual(row["noisy_rounds"], 74)
        self.assertEqual(sum(row["reduced_edges"].values()), row["rolling_wrong"])
        self.assertEqual(sum(row["triple_hits"].values()), row["reduced_edges"].get(3, 0))
        self.assertEqual(sum(row["triple_promotions"].values()), row["reduced_edges"].get(3, 0))
        for mode in ("matching", "pooled"):
            self.assertEqual(
                row[mode + "_wrong"],
                row["rolling_wrong"] - row[mode + "_rescues"] + row[mode + "_new_errors"],
            )
