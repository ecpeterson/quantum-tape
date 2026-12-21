"""Physical T-station comparison through the first moving contraction."""
from importlib.util import find_spec
from shutil import which
import unittest

HAVE = find_spec("stim") and find_spec("numpy") and find_spec("pymatching")
SIM = which("iverilog") and which("vvp")
if HAVE:
    from php.walk_wedge_rtl import packed_taps, record, verify


@unittest.skipUnless(HAVE, "requires the walking-circuit environment")
class WedgeRTLTest(unittest.TestCase):
    def test_packed_first_comparisons(self):
        taps = packed_taps(7)
        self.assertEqual([i for i, _, _ in taps], list(range(240, 261)))
        self.assertEqual(len({wire for _, wire, _ in taps}), 21)
        self.assertEqual(len({bit for _, _, bit in taps}), 21)
        self.assertEqual(taps[3::6], ((243, 158, 141), (249, 160, 147), (255, 162, 153)))

    @unittest.skipUnless(SIM, "requires Icarus Verilog")
    def test_station_to_merge(self):
        for d in (3, 5, 7):
            with self.subTest(d=d):
                out = verify(d, noisy=3)
                self.assertEqual(out["first_detectors"], d*(d-1)//2)
                self.assertEqual(out["seed_wire"], 25*(d+1)//2)
                self.assertEqual(out["parked_checks"], d*d-1)
                self.assertEqual(out["comparisons_per_shot"], (d+1)*(d*d-1)+d*(d-1)//2)
                self.assertEqual(out["readout_probe_hits"], 2*(d*d-1)+d*(d-1)//2)
                self.assertEqual(out["legacy_silent_columns"], list(range(d)))
                self.assertEqual(out["revised_top_z_ids"][0], ())
                self.assertEqual([len(ids) for ids in out["revised_top_z_ids"][1:]], [1]*(d-1))
        self.assertEqual(out["revised_top_z_ids"][1:], [(243,)]*2+[(249,)]*2+[(255,)]*2)

    @unittest.skipUnless(SIM, "requires Icarus Verilog")
    def test_decoder_ids(self):
        self.assertEqual(record(3), (41,))
        self.assertEqual(record(3, 0), ())
        with self.assertRaises(ValueError):
            record(3, 3)


if __name__ == "__main__":
    unittest.main()
