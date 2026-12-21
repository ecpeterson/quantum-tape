"""Check the offline role annotations on both recorded factory programs."""

import json
import unittest
from importlib.util import find_spec
from itertools import pairwise
from pathlib import Path

from php.walk_lake_labels import labels

SAVED = Path(__file__).resolve().parents[1] / "docs" / "walk-lake-traces.json"
HAVE = all(find_spec(k) for k in ("stim", "numpy", "pymatching"))


def _active(r, t):
    return {
        p["slot"]: next(name for tick, name in reversed(history) if tick <= t)
        for p, history in zip(r["life"], r["roles"], strict=True)
        if p["birth"] <= t < (p["end"] or float("inf"))
    }


class LabelsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runs = json.loads(SAVED.read_text())["runs"]
        for r in cls.runs:
            r.update(labels(r))
        cls.programs = [r for r in cls.runs if r["steps"]]

    def test_sparse_lifetimes(self):
        for r in self.runs:
            if not r["steps"]:
                self.assertEqual(r["rotations"], [])
            for p, history in zip(r["life"], r["roles"], strict=True):
                self.assertEqual(history[0][0], p["birth"])
                for (t, x), (u, y) in pairwise(history):
                    self.assertLess(t, u)
                    self.assertNotEqual(x, y)
                if p["end"] is not None:
                    self.assertLess(history[-1][0], p["end"])

    def test_hold_through_retry_and_return(self):
        covered = set()
        for r in self.programs:
            data = list("ABCDE")
            for s in r["steps"]:
                if s["right"] == "CX":
                    data[4] = "A⊕E"
                elif s["right"].startswith("FIX"):
                    data[4] = "E"
                covered.add((s["left"], s["right"]))
                roles = _active(r, s["stop"] - 1)
                self.assertEqual([roles[f"D{i}"] for i in range(5)], data)
        for pair in [
            ("PORT", "CX"),
            ("REJECT", "CX"),
            ("PORT", "WAIT"),
            ("INIT+NARROW", "FIX0"),
            ("INIT+NARROW", "FIX1"),
        ]:
            self.assertIn(pair, covered)

    def test_sources_and_bell_measurement(self):
        for r in self.programs:
            for s in r["sources"]:
                name = "T" if s["kind"] == "T" else "Y+"
                self.assertEqual(r["roles"][s["i"]], [[s["t"], name]])
            for decision in r["decisions"]:
                if decision["kind"] == "CHECK":
                    t = decision["t"]
                    self.assertEqual(_active(r, t - 1)["F0"], "T?")
                    self.assertEqual(
                        _active(r, t)["F0"], "T?" if decision["value"] else "T"
                    )
            port = next(s["start"] for s in r["steps"] if s["left"] == "PORT")
            end = next(
                p["end"] for p in r["life"] if p["slot"] == "W0" and p["birth"] == port
            )
            before = _active(r, end - 1)
            self.assertEqual(
                [before[q] for q in ("W6", "W0", "W5", "D5")], ["β", "β", "γ", "γ"]
            )
            self.assertEqual(_active(r, end)["D5"], "T")

    @unittest.skipUnless(HAVE, "original compiler dependencies")
    def test_all_cx_windows_and_rotation_terms(self):
        from php.walk_pair_labels import computer
        from php.walk_program import tour

        rotations = [
            "⊕".join(x for i, x in enumerate("abcde") if b >> i & 1) for b in tour()
        ]
        for r in self.programs:
            self.assertEqual(r["rotations"], rotations)
            actual = [
                _active(r, s["start"])["F4"] for s in r["steps"] if s["left"] == "T+Y"
            ]
            self.assertEqual(actual, rotations * len(r["attempts"]))
            for s in r["steps"]:
                name = {"CX": "first", "FIX0": "DUMP", "FIX1": "S"}.get(s["right"])
                if not name:
                    continue
                starts = sorted(
                    {
                        c["start"]
                        for c in r["contacts"]
                        if s["start"] <= c["start"] < s["stop"]
                        and r["life"][c["a"]]["slot"][0] in "DV"
                        and r["life"][c["b"]]["slot"] != "D5"
                    }
                )
                for t, frame in zip(starts, computer(r["d"], name)[:-1], strict=True):
                    roles = _active(r, t)
                    for i, x in frame["patches"].items():
                        q = "DV"[i // 7] + str(i % 7)
                        self.assertEqual(roles[q], "Y+" if x == "Y" else x)
