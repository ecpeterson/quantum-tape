"""Protect an intact one-edge pair from an older two-edge proposal."""

import unittest
from importlib.util import find_spec

HAVE = find_spec("stim") and find_spec("pymatching")
if HAVE:
    from php.walk_dual_guard import compare, triple


@unittest.skipUnless(HAVE, "needs walk extras")
class GuardTests(unittest.TestCase):
    def test_three_physical_faults(self):
        row = triple()
        self.assertEqual(row["hits"], [1682, 1921, 1923])
        self.assertEqual(row["rolling"], 32)
        self.assertEqual(row["matching"], 0)
        self.assertEqual(row["truth"], 0)
        self.assertEqual(row["guard"], row["truth"])
        self.assertEqual(row["guard_delay_promote"], row["truth"])

    def test_paired_memory_accounting(self):
        rows = compare(5, shots=128, seed=991)["rows"]
        for trial in rows.values():
            self.assertEqual(trial["hits"], rows["rolling"]["hits"])
            self.assertEqual(
                trial["wrong"], rows["rolling"]["wrong"] - trial["recovered"] + trial["introduced"]
            )
            self.assertEqual(
                trial.get("promotions", 0),
                2 * trial.get("wave_pairs", 0) + trial.get("wave_exits", 0),
            )
