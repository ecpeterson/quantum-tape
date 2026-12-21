"""Clock and branch checks for the short resident program."""

import json
import unittest
from importlib.util import find_spec
from pathlib import Path

BUILD = Path(__file__).resolve().parents[1] / "build"
HAVE = all(find_spec(lib) for lib in ("stim", "pymatching", "numpy"))
if HAVE:
    from php.walk_scope_wire import _code, wire


@unittest.skipUnless(HAVE, "requires walking dependencies")
class OverlapWires(unittest.TestCase):
    def test_latched_words(self):
        for op, word in (("NARROW", "011001"), ("DUMP+NARROW", "011101"), ("S+NARROW", "011111")):
            self.assertEqual(_code(7, op), word)

    def test_checked_recordings(self):
        for stem, reply, hits in (
            ("overlap-low7", "1100", 2108),
            ("overlap-noisy7", "1000", 19184),
        ):
            with self.subTest(stem=stem):
                path = BUILD / f"{stem}.json"
                folder = BUILD / "walk-rtl" / "overlap" / stem
                if not path.exists() or not (folder / "trace.json").exists():
                    self.skipTest("generate the two distance-7 overlap replays")
                data = wire(json.loads(path.read_text()), folder)
                self.assertEqual((data["reply"], data["clocks"]), (reply, 5828))
                self.assertEqual(sum(map(len, data["detectors"])), hits)
                self.assertEqual(len(data["detectors"]), 5600 + 7 * int(reply[1]))
                laps = data["laps"]
                self.assertEqual(len(laps), 50)
                decisions = [f for f in laps if f["decision"]]
                self.assertEqual([f["lap"] for f in decisions], list(range(3, 49, 3)))
                self.assertEqual(
                    [f["decision"]["spare"] for f in decisions], [99, 75, 91, 67, 83] * 3 + [99]
                )
                for f in decisions:
                    consumer = laps[f["lap"] + 1]
                    self.assertEqual(f["decision"]["action"], consumer["op"])
                    self.assertEqual(f["commit"] + 1, consumer["dispatch"])
                if reply == "1000":
                    # T sign bit 10 flips at lap 9 with incoming X4 = 0.
                    self.assertEqual(laps[7]["x"] >> 4, 0)
                    self.assertEqual((laps[8]["raw"] >> 10, laps[8]["decoded"] >> 10), (0, 1))
                    self.assertEqual(laps[10]["op"], "S+NARROW")
