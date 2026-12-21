"""Adversarial triples exercising the upper decoder and both kinds of handoff."""

import unittest
from importlib.util import find_spec

HAVE = find_spec("stim") and find_spec("pymatching")
if HAVE:
    from php.walk_dual_wave import example


@unittest.skipUnless(HAVE, "needs walk extras")
class WaveTests(unittest.TestCase):
    def test_pending_promotion_during_register_handoff(self):
        row = example(5)
        self.assertEqual(row["hits"], [10775, 10885])
        self.assertEqual(row["counts"]["promotions"], 2)
        self.assertEqual(row["counts"]["wave_pairs"], 1)
        handoff = row["packets"][0]
        self.assertEqual(handoff["promotions_in_flight"], [323])
        self.assertEqual(handoff["pending_hits"], [433])
        self.assertEqual(row["expected"], 0)
        self.assertEqual(row["predicted"], 0)

    def test_upper_pair_crosses_cnot_laps(self):
        row = example(7)
        self.assertEqual(row["hits"], [27742, 28570])
        self.assertEqual(row["counts"]["promotions"], 2)
        self.assertEqual(row["counts"]["straddling_wave_pairs"], 1)
        self.assertEqual(row["packets"][0]["next_packet"], 64)
        self.assertEqual([p["frame"] for p in row["packets"]], [0, 64, 128, 256, 512])
        self.assertEqual(row["expected"], 512)
        self.assertEqual(row["predicted"], 512)
