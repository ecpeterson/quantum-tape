"""Cross-check the deformation proof against compiled record parities."""
from importlib.util import find_spec
import unittest


@unittest.skipUnless(all(find_spec(p) for p in ("stim", "pymatching", "numpy")), "walking packages")
class CleanFlows(unittest.TestCase):
    def test_abstract_program(self):
        from php.walk_clean_flow import logical_certificate
        info = logical_certificate()
        self.assertEqual(len(info["pairs"]), 13)
        self.assertEqual(info["blocks"]["NARROW"]["joins"], 10)
        self.assertEqual(info["blocks"]["S+NARROW"]["joins"], 11)
        self.assertEqual(info["blocks"]["S+NARROW"]["incoming"]["X5"], 256)
        self.assertEqual(info["blocks"]["S+NARROW"]["incoming"]["Z5"], 1024)

    def test_actual_instruments(self):
        from php.walk_clean_flow import audit
        for name in ("INIT", "T+Y", "S+NARROW", "CHECK"):
            info = audit(5, name, [(0,0,0), (4,1,3), (2,4,4)])
            self.assertGreater(info["max_pivots"], 0)

    def test_detects_non_equivalence(self):
        from php.walk_clean_flow import reduce_records
        with self.assertRaises(ValueError):
            reduce_records({2: 4}, {2: {2, 0}}, 3)
