"""Read the recorded three-patch run without Simulator or RTL dependencies."""

import json
import unittest
from pathlib import Path

from php.walk_carry_records import validate


def recording():
    return json.loads(Path("docs/walk-carry-trace.json").read_text())


class CarryRecordTests(unittest.TestCase):
    def test_overlap(self):
        trace = recording()
        validate(trace)
        frames = trace["frames"]
        third = trace["starts"][2]
        self.assertIsNone(frames[third]["committed"][0])
        self.assertIsNotNone(frames[third + 1]["committed"][0])
        self.assertTrue(any(f["up"] for f in frames))
        self.assertTrue(any(any(f["layers"]) for f in frames))
        for j, (pair, t) in enumerate(zip(trace["pairs"], trace["starts"], strict=True)):
            prev = frames[t - 1]["correction"]
            self.assertEqual(prev[j], prev[3 + pair] ^ prev[4 + pair])
            self.assertIsNone(frames[t - 1]["raw"][j])
            self.assertIsNotNone(frames[t]["raw"][j])
        self.assertEqual(frames[-1]["committed"], trace["truth"])

    def test_no_changed_decisions(self):
        trace = recording()
        trace["frames"][-1]["committed"][0] ^= 1
        with self.assertRaisesRegex(ValueError, "changed a committed"):
            validate(trace)
