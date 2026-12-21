"""Verify the two pictured schedules at the physical gate and detector levels."""

import unittest
from importlib.util import find_spec


@unittest.skipUnless(find_spec("stim") and find_spec("numpy"), "requires walk extras")
class HookRecordTests(unittest.TestCase):
    def test_faults_on_same_cx_gates(self):
        from php.walk_hook_records import replay

        def gate(f):
            g = next(link for link in f["links"] if link["layer"] == f["layer"])
            return f["t"], g["a"], g["b"]

        native, swapped = replay()["orders"]
        self.assertEqual([native["distance"], swapped["distance"]], [5, 3])
        for a, b in zip(native["faults"], swapped["faults"]):
            self.assertEqual(gate(a), gate(b))
            self.assertEqual(a["data"], b["data"])
            self.assertEqual(len(a["data"]), 1)
        a, b, c = swapped["faults"]
        self.assertEqual([f["hits"] for f in native["faults"]], [[614, 619], [658, 665], [658]])
        self.assertEqual([a["hits"], b["hits"], c["hits"]], [[614], [614, 658], [658]])
        self.assertEqual([a["signs"], b["signs"], c["signs"]], [[1, 0, 0], [0, 0, 0], [0, 1, 0]])
        self.assertTrue(a["reports"][0]["seam"])
        self.assertFalse(b["reports"][0]["seam"])
        self.assertEqual([f["reports"][0]["basis"] for f in (a, b, c)], ["Z", "Z", "X"])
