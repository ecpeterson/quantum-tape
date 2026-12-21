"""End-to-end invariants for rolling banks on the resident job."""

import unittest
from importlib.util import find_spec
from unittest.mock import patch

HAVE = find_spec("stim") and find_spec("pymatching")
if HAVE:
    import numpy as np

    from php.walk_blind import replay, verify
    from php.walk_dual import DualMachine, forward
    from php.walk_dual_rtl import _keys
    from php.walk_noisy import Machine, attempt


@unittest.skipUnless(HAVE, "requires the walk extras")
class DualTests(unittest.TestCase):
    def test_late_transport(self):
        for m in range(1024):
            for op in ["CX0", "XC1", "SWAP2", "SWAP3"]:
                self.assertEqual(forward(forward(m, op), op), m)
            self.assertEqual(forward(m, "T"), m | ((m & 16) << 6))
            self.assertEqual(forward(m | 8192, "S"), forward(m, "T") ^ 512)
            self.assertEqual(forward(m | 8192, "DUMP"), m)
            self.assertEqual(forward(m, "CHECK"), (m & 33) | ((m >> 6) << 10))
        with self.assertRaises(ValueError):
            forward(1024, "SWAP1")

    def test_continuous_overlaps(self):
        # Changing every bit of a prefix already consumed by the previous
        # clock must be completely inert. Split lanes, then reorder them.
        a = DualMachine(3, 0, 0, 13)
        b = DualMachine(3, 0, 0, 13)
        rng = np.random.default_rng(80)
        for i, (key, following) in enumerate(list(_keys())[:6]):
            g = a.make_decoder(key, following)
            words = (rng.random((17, g.end)) < 0.02).astype(np.uint8)
            n = len(g.a.outgoing)
            expect = a.decode(key, following, words, n)
            if i:
                words[:, : g.cuts[3]] ^= 1
            for ids in np.array_split(rng.permutation(17), 3):
                actual = b.decode_rows(key, following, words[ids], n, ids)
                np.testing.assert_array_equal(actual, expect[ids])
            self.assertEqual(a.stats, b.stats)
            self.assertEqual(a.live, b.live)

    def test_real_branches_and_blind_replay(self):
        engine = DualMachine(3, 0.0001, 0.00001, 860, raw=True)
        with patch.object(Machine, "make_decoder", side_effect=AssertionError("matching")):
            report = attempt(engine, 19, 860, raw_p=0.025, capture=True)
            self.assertEqual(report["events"], report["resources"]["hits"])
            self.assertEqual(report["resources"]["packets"], 19 * 124 + report["accepted"])
            self.assertNotEqual(report["accepted"], 0)
            self.assertNotEqual(report["accepted"], 19)
            self.assertFalse(engine.live)
            self.assertGreater(engine.stats["straddling_pairs"], 0)
            self.assertGreater(engine.stats["pending_packets"], 0)
            words = verify(report)
            report["first"] = {"trace": [{"packed": r["packed"]} for r in report["first"]["trace"]]}
            self.assertEqual(replay(report), words)

    def test_seed_rejection_and_release(self):
        for seed, rate in [(12, 0), (12, 1)]:
            report = attempt(DualMachine(3, 0, 0, seed), 4, seed, raw_p=rate)
            self.assertEqual(report["accepted"], 4)
            self.assertEqual(report["wrong_s"], 0)
            self.assertEqual(report["orthogonal" if rate else "perfect"], 4)
