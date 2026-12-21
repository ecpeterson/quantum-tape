import json
import unittest
from importlib.util import find_spec
from shutil import which

from php.walk_failure_records import REPORT, packet


@unittest.skipUnless(
    find_spec("stim") and find_spec("pymatching") and which("c++"),
    "requires the walking simulator and native decoder",
)
class TestFailureRecord(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = packet(json.loads(REPORT.read_text()))

    def test_all_combinations(self):
        self.assertEqual(list(self.data["cases"]), ["two_exits", "ignored_hint", "six_hits"])
        for example in self.data["cases"].values():
            self.assertEqual(len(example["subsets"]), 8)
            for mask, sample in enumerate(example["subsets"]):
                final = sample["frames"][-1]
                self.assertEqual(sample["expected"], 0)
                self.assertEqual(final["x0"], int(mask == 7))
                self.assertEqual(final["late"], 0)
                remaining = set(sample["hits"])
                for step in sample["frames"]:
                    for first, partner in step["delayed"]:
                        self.assertEqual(step["round"] - example["positions"][first][0], 7)
                        remaining.remove(first)
                        if isinstance(partner, int):
                            remaining.remove(partner)
                    self.assertEqual(
                        set(step["live"]),
                        {v for v in remaining if example["positions"][v][0] <= step["round"]},
                    )
                self.assertFalse(remaining)

    def test_decisions(self):
        sample = self.data["cases"]["two_exits"]["subsets"][7]
        self.assertEqual(sample["hits"], [12029, 12042])
        self.assertEqual(sample["frames"][2]["rolling"], [[12029, "L"], [12042, "R"]])
        self.assertEqual(sample["frames"][-1]["delayed"], [[12029, 12042]])
        frames = self.data["cases"]["ignored_hint"]["subsets"][7]["frames"]
        self.assertEqual(frames[2]["hints"], {"11561": [0]})
        self.assertEqual(frames[3]["rolling"], [[11561, 11796]])
        self.assertEqual(frames[3]["pending"], [12032])
        self.assertEqual(frames[-1]["rolling"], [[12032, "L"]])
