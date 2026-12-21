"""Regenerate the physical adaptive support audit from the bundled circuits."""
from importlib.util import find_spec
import json
from pathlib import Path
import unittest


HAVE = find_spec("stim") and find_spec("pymatching")
if HAVE:
    from php.walk_causal_support import audit


@unittest.skipUnless(HAVE, "requires the walking-circuit environment")
class CausalSupportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = audit()

    def test_record(self):
        path = Path(__file__).resolve().parents[1] / "docs" / "walk-causal-support.json"
        self.assertEqual(self.report, json.loads(path.read_text()))

    def test_projected_flows(self):
        self.assertEqual(len(self.report["scans"]), 6)
        for case in self.report["scans"]:
            d, name, flows = case["d"], case["template"], case["flows"]
            with self.subTest(d=d, name=name):
                t = name == "T+Y"
                end = d+1 if t else d-1
                self.assertEqual(case["fault_rows"], [0, end])
                self.assertEqual(case["incident_detector_rows"], [0, end + int(t)])
                self.assertEqual(case["decision_bits"], [10] if t else [10, 11, 12, 13])
                for bit in case["decision_bits"]:
                    flow = flows[str(bit)]
                    self.assertEqual(flow["raw_rows"], [0, end])
                    self.assertEqual(flow["inputs"], ["Z4", "Z5"] if t else [f"X{bit-9}"])
                    self.assertEqual(flow["outputs"], [])
                for bit in ([4, 9, 13] if t else [0, 5]):
                    self.assertEqual(flows[str(bit)]["raw_rows"][1], case["width"]-1)

    def test_capture(self):
        self.assertEqual(self.report["resident_laps"], 35)
        j, check = (self.report["resident_d7"][name] for name in ("T+Y", "CHECK"))
        self.assertEqual(j["laps"], list(range(3, 32, 2)))
        self.assertEqual(check["laps"], [33])
        self.assertEqual((j["future_from_fault"], j["future_from_detector"]), (84, 83))
        self.assertEqual((check["future_from_fault"], check["future_from_detector"]), (154, 154))


if __name__ == "__main__":
    unittest.main()
