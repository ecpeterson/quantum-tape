"""Check moving logical roles at the physical cuts of each adaptive shot."""

import json
import unittest
from pathlib import Path

from php.walk_lake_labels import labels
from tests.test_walk_lake_labels import _active

SAVED = Path(__file__).resolve().parents[1] / "docs" / "walk-lake-auto-traces.json"


class AutoRoleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runs = json.loads(SAVED.read_text())["runs"]
        for run in cls.runs:
            run.update(labels(run))

    def test_resource_crosses_at_read(self):
        for r in self.runs:
            i = next(i for i, s in enumerate(r["steps"]) if s["right"] == "TAKE")
            take, swap = r["steps"][i : i + 2]
            end = next(
                p["end"]
                for p in r["life"]
                if p["slot"] == "D5" and take["start"] < p["end"] < take["stop"]
            )
            before, after = _active(r, end - 1), _active(r, end)
            self.assertEqual((before["D4"], before["D5"]), ("|+⟩", "T"))
            self.assertNotIn("D5", after)
            self.assertEqual(after["D4"], "T")
            self.assertEqual(swap["right"], ["SWAP", 3, 4])
            through = next(
                p["end"]
                for p in r["life"]
                if p["slot"] == "V3" and swap["start"] <= p["birth"] < swap["stop"]
            )
            middle = _active(r, through)
            self.assertEqual((middle["D3"], middle["V4"]), ("T", "D"))
            self.assertEqual(_active(r, swap["stop"] - 1)["D4"], "D")

    def test_measured_and_replacement_lifetimes(self):
        bases = set()
        for r in self.runs:
            x = "C′" if "readout" in r else "C"
            prep, a, b = [d for d in r["decisions"] if d["kind"] == "MR"]
            bases.add(b["basis"])
            for d, old, new in (
                (prep, "D", "Y+"),
                (a, x + "⊕T", "|0⟩"),
                (b, x + "⊕Y+", "|0⟩"),
            ):
                slot = f"D{d['wire']}"
                self.assertEqual(_active(r, d["read"])[slot], old)
                birth = r["life"][d["fresh"]]["birth"]
                if d["basis"] == "X" and d["reset"] == "Z":
                    self.assertEqual(birth, d["read"] + 1)
                else:
                    self.assertNotIn(slot, _active(r, birth - 1))
                self.assertEqual(_active(r, birth)[slot], new)
            self.assertEqual(_active(r, b["t"])["D2"], x)
        self.assertEqual(bases, {"X", "Z"})

    def test_copy_and_uncompute_after_h(self):
        (r,) = (r for r in self.runs if "readout" in r)
        h = next(s for s in r["steps"] if s["right"] == ["H", 4, 4])
        change = next(
            p["end"]
            for p in r["life"]
            if p["slot"] == "V4" and h["start"] < p["birth"] < h["stop"]
        )
        self.assertEqual(_active(r, change - 1)["D4"], "C")
        self.assertEqual(_active(r, change)["D4"], "C′")
        copy = next(s for s in r["steps"] if s["right"] == ["CX", 3, 4])
        copied = _active(r, copy["stop"] - 1)
        self.assertEqual([copied[q] for q in ("D2", "D3", "D4")], ["C′"] * 3)
        final = _active(r, r["steps"][-1]["start"])
        self.assertEqual(
            [final[f"D{i}"] for i in range(5)], ["A", "B", "C′", "|0⟩", "|0⟩"]
        )
