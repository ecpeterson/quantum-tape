"""Closed Z memory flow identities and undecomposed Stim signatures."""
from importlib.util import find_spec
import unittest

from php.walk_memory_locality import certificate, verify_step


class LocalityTests(unittest.TestCase):
    def test_all_local_windows(self):
        result = certificate()
        self.assertEqual(result["steps"], 27)
        self.assertEqual(result["flows"], 7920)
        self.assertEqual(result["observables"], 54)

    def test_larger_templates(self):
        for s in (0, 1, -1):
            self.assertEqual(verify_step(29, s), 29**2 - 1)

    @unittest.skipUnless(find_spec("stim") and find_spec("pymatching"), "walking packages")
    def test_physical_detector_signatures(self):
        from php.walk_bridge import bridge

        for d, rounds, walking in ((19, 3, False), (19, 3, True), (7, 114, True)):
            circuit = bridge(d, rounds, 0.001, walking=walking).circuit
            coords = circuit.get_detector_coordinates()
            for op in circuit.detector_error_model():
                if op.type != "error":
                    continue
                terms = op.targets_copy()
                hits = [coords[z.val] for z in terms if z.is_relative_detector_id()]
                obs = [z.val for z in terms if z.is_logical_observable_id()]
                self.assertTrue(hits)
                x, y, t = zip(*hits)
                self.assertLessEqual(max(t)-min(t), 1)
                self.assertLessEqual(max(x)-min(x), 8)
                self.assertLessEqual(max(y)-min(y), 8)
                if len(hits) % 2:
                    self.assertIn(x[0], (1, d-1))
                    self.assertEqual(obs, [0] if x[0] == d-1 else [])
                else:
                    self.assertFalse(obs)
