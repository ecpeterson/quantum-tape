"""A causal cut, the split, and the two-tick handoff at a moving ZZ seam."""

import unittest
from importlib.util import find_spec

HAVE = find_spec("stim") and find_spec("pymatching")
if HAVE:
    from php.walk_inline import pack
    from php.walk_surgery import Decoder, Geometry, Stack, decode, noisy
    from php.walk_surgery_audit import exhaustive, inspect_tables
    from php.walk_surgery_meter import run as hidden_inputs_run
    from php.walk_surgery_time import test_line as line_audit
    from php.walk_surgery_trials import verify_cut, verify_signatures


@unittest.skipUnless(HAVE, "needs walk extras")
class SurgeryTest(unittest.TestCase):
    def test_physical_tables(self):
        for trial in ("live", "ZZ", "XX", "XZ"):
            g = Geometry(5, trial)
            self.assertEqual(inspect_tables(g)["max_degree"], 12)
            verify_signatures(g, noisy(g.circuit, 0.001))
            results = exhaustive(g)
            self.assertGreater(results["near_pairs"]["trials"], 500000)
            self.assertEqual(results["near_pairs"]["wrong"], 0)
            self.assertEqual(results["near_pairs"]["promoted"], 0)

    def test_clock_cut(self):
        g = Geometry(5, "live")
        full = Geometry(5, "ZZ")
        verify_cut(g, full)
        dec = Decoder(g)
        with self.assertRaisesRegex(ValueError, "incomplete"):
            dec.finish()
        with self.assertRaisesRegex(ValueError, "wrong detector"):
            dec.push({g.slices[1].sites[0]: 1})
        for _ in range(g.nt):
            dec.push({})
        with self.assertRaisesRegex(ValueError, "past last"):
            dec.push({})
        self.assertEqual(dec.finish(), ([0], 0))

    def test_hidden_signs(self):
        row = hidden_inputs_run(5, 0, 256, 1044)
        self.assertGreater(row["odd"], 0)
        self.assertLess(row["odd"], row["shots"])
        self.assertLess(row["live_reports"], row["full_reports"])
        self.assertEqual(row["failed_live_or_output"], 0)

    def test_timing(self):
        row = line_audit(7)
        self.assertTrue(row["uncapped"]["last_three_wrong"])
        self.assertFalse(row["capped"]["last_three_wrong"])
        self.assertEqual(row["capped"]["wrong_by_weight"][:4], [0, 0, 0, 10])
        self.assertEqual(row["capped"]["lags"], [4, 10, 18, 34])

    def test_split_retires_seam(self):
        # Deposit a charge and a message exactly at the seam just before
        # it becomes a boundary in the second layer. Only the charge counts.
        for trial, signs in [("ZZ", [0, 0, 0]), ("XZ", [1])]:
            g = Geometry(5, trial)
            s = Stack(g)
            for field in s.layers[1]:
                field[5, 1] = {0: 1}
            s.push(g.ring.before + g.ring.distance + s.lags[1], {})
            self.assertEqual(s.occupied(), 0)
            self.assertEqual(s.pred, signs)
            self.assertTrue(all((5, 1) not in field for field in s.layers[1]))

    def test_independent_lanes(self):
        g = Geometry(7, "ZZ")
        x = noisy(g.circuit, 0.012).compile_detector_sampler(seed=911).sample(8)
        signs, pending, promoted = decode(g, pack(x))
        self.assertTrue(promoted)
        for lane in range(len(x)):
            a, b, c = decode(g, pack(x[lane : lane + 1]))
            self.assertEqual(a, [s >> lane & 1 for s in signs])
            self.assertEqual((b, c), (pending >> lane & 1, promoted >> lane & 1))
