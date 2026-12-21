"""Publication gallery contracts. Run with Python site packages disabled."""
from pathlib import Path
import unittest

from php.release import describe
from php.walk_lake_gallery import compile_examples, gallery, programs
from php.walk_lake_program import pack_sequence, unpack_sequence
from php.walk_lake_view import recordings


class GalleryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = gallery(recordings())
        cls.runs = {r["id"]: r for r in cls.data["runs"]}

    def test_public_programs(self):
        expected = compile_examples()
        self.assertEqual(len(expected), 5)
        self.assertEqual(len(self.runs), 8)
        self.assertEqual({r["example"] for r in self.runs.values()}, set(expected))
        for run in self.runs.values():
            wire = bytes.fromhex(run["binary"])
            self.assertEqual(wire, expected[run["example"]])
            self.assertEqual(wire, pack_sequence(i.to_bytes() for i in unpack_sequence(wire)))
            self.assertEqual(run["kind"], "processor")
            self.assertTrue(run["station"]["inputs"])
            self.assertEqual(run["terminal"] % 112, 0)
            if run["example"] == "handoff":
                self.assertEqual(run["steps"][-1]["right"][:3], "FIX")
                self.assertEqual(len(programs()["handoff"]), 1)
            else:
                self.assertEqual(run["wire"], wire.hex())
        self.assertEqual(self.runs["dirRaw"]["terminal"], 4368)
        self.assertEqual(self.runs["dirRetry"]["checks"], [3, 0])
        self.assertTrue(self.runs["busy"]["residual"])
        self.assertEqual(self.runs["reuse"]["requests"][-1]["kind"], "Readout")

    def test_release_metadata(self):
        meta = {key: describe(r) for key, r in self.runs.items()}
        self.assertEqual(meta["dirRaw"]["gate_solver"], "bounded")
        self.assertEqual(meta["dirRaw"]["replay_solver"], "weighted")
        self.assertEqual(meta["dirRetry"]["seed_strikes"], [0])
        self.assertEqual(meta["busy"]["stress"]["seed"], 19)
        self.assertEqual(meta["busy"]["residual"], 32)
        self.assertEqual(meta["retry"]["controller_trial"]["upset_tick"], 12880)
        self.assertEqual(meta["retry"]["checks"], [3, 0])
        self.assertEqual(meta["burst"]["burst"]["t"], 203113)
        self.assertEqual(len({row["stimulus_sha256"] for row in meta.values()}), 8)

    def test_reject_different_program(self):
        old = self.runs["dirRaw"]
        altered = [dict(r, wire="00") if r is old else r for r in self.data["runs"]]
        with self.assertRaisesRegex(ValueError, "compiler disagrees"):
            gallery({"runs": altered})

    def test_reject_different_handoff(self):
        altered = [dict(r, wire="00") if r["id"] == "pass" else r for r in self.data["runs"]]
        with self.assertRaisesRegex(ValueError, "compiler disagrees"):
            gallery({"runs": altered})

    def test_only_two_html_entry_points(self):
        root = Path(__file__).resolve().parents[1] / "php"
        self.assertEqual({str(p.relative_to(root)) for p in root.rglob("*.html")},
                         {"web/index.html", "walk_lake.html"})
