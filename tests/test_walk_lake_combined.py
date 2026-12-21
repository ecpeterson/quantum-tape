"""Exercise simultaneous and separated temporal faces on physical schedules."""

import unittest
from collections import Counter
from importlib.util import find_spec

HAVE = all(find_spec(x) for x in ("stim", "numpy", "pymatching"))


@unittest.skipUnless(HAVE, "walking dependencies")
class CombinedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from php.walk_lake_combined import combined
        from php.walk_lake_overlap import compile_schedule, settling_schedule

        # At distance three this duration aligns the join times for both pads.
        def model(pad):
            g, s = compile_schedule(3, 20, 18, pad)
            return g, settling_schedule(s.geom)

        cls.simultaneous = model(0)
        cls.padded = model(9)
        cls.results = combined(cls.simultaneous, cls.padded)

    def test_all_distinct_corner_pairs(self):
        r = self.results
        self.assertEqual(r["phases"], 6)
        self.assertEqual(
            Counter(c["operation"] for c in r["corners"]), {"prep": 8, "read": 8}
        )
        for c in r["corners"]:
            self.assertEqual(
                c["padded"] - c["switch"], -9 if c["operation"] == "prep" else 9
            )
        self.assertEqual(r["differences"], {"changed_status": 0, "changed_truth": 2544})
        for name, extra in (("simultaneous", 20340), ("padded", 12006)):
            self.assertEqual(r["paired"][name]["trials"], 31002)
            self.assertEqual(r["unmatched"][name]["trials"], extra)
            for group in ("paired", "unmatched"):
                self.assertEqual(r[group][name]["failed"], 0)
                self.assertGreater(r[group][name]["level2"], 0)

    def test_frame_change_against_unsplit_gate_signatures(self):
        import stim

        from php.walk_lake_spaced import circuit

        witness = self.results["examples"]["changed_truth"]
        self.assertEqual((witness["slot"], witness["switch"]), (1, 120))
        for name, pad, mask in (("simultaneous", 0, 0), ("padded", 9, 64)):
            case = witness[name]
            self.assertEqual((case["truth"], case["output"]), (mask, mask))
            self.assertFalse(case["pending"] or case["rejected"])
            self.assertEqual(case["positions"], [[(121 - pad, 4, 1)], [(121, 4, 3)]])
            query = stim.DetectorErrorModel()
            for (v,), label in case["edges"]:
                targets = [stim.target_relative_detector_id(v)]
                targets += [
                    stim.target_logical_observable_id(j)
                    for j in range(10)
                    if label >> j & 1
                ]
                query.append("error", 0.001, targets)
            actual = circuit(3, 20, 18, pad).explain_detector_error_model_errors(
                dem_filter=query
            )
            self.assertEqual(len(actual), 2)
            self.assertTrue(all(e.circuit_error_locations for e in actual))

    def test_require_separated_aligned_reference(self):
        from php.walk_lake_combined import combined
        from php.walk_lake_overlap import Schedule

        with self.assertRaisesRegex(ValueError, "padded"):
            combined(self.simultaneous, self.simultaneous)
        g, s = self.padded
        with self.assertRaisesRegex(ValueError, "drift periods"):
            combined(self.simultaneous, (g, Schedule(s.geom)))
