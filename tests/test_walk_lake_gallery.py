"""Publication gallery contracts. Run with Python site packages disabled."""
from pathlib import Path
import unittest

from php.release import describe
from php.walk_lake_gallery import compile_examples, gallery, programs
from php.walk_lake_program import pack_sequence, unpack_sequence
from php.walk_lake_flyby_view import validate


class GalleryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = gallery()
        cls.runs = {r["id"]: r for r in cls.data["runs"]}

    def test_public_programs(self):
        expected = compile_examples()
        self.assertEqual(len(expected), 5)
        self.assertEqual(len(self.runs), 9)
        self.assertEqual({r["example"] for r in self.runs.values()}, set(expected))
        for run in self.runs.values():
            wire = bytes.fromhex(run["binary"])
            self.assertEqual(wire, expected[run["example"]])
            self.assertEqual(wire, pack_sequence(i.to_bytes() for i in unpack_sequence(wire)))
            self.assertEqual(run["kind"], "processor")
            self.assertTrue(run["station"]["inputs"])
            self.assertEqual(run["flyby"]["lengths"], [8, 8, 9, 9])
            self.assertEqual(run["rtl"]["pins"]["checked_hits"], run["hits"])
            self.assertEqual(run["rtl"]["spatial"]["stall_clocks"], 0)
            self.assertEqual(run["terminal"] % 112, 0)
            if run["id"].startswith("dir"):
                self.assertEqual(run["gateBus"]["format"], "flyby")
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
        self.assertEqual(meta["dirRaw"]["gate_solver"], "weighted")
        self.assertEqual(meta["dirRaw"]["replay_solver"], "weighted")
        self.assertEqual(meta["dirRetry"]["seed_strikes"], [0])
        self.assertEqual(meta["busy"]["stress"]["seed"], 3)
        self.assertEqual(meta["busy"]["residual"], 144)
        self.assertEqual(meta["retry"]["controller_trial"]["upset_tick"], 12880)
        self.assertEqual(meta["retry"]["checks"], [3, 0])
        self.assertEqual(meta["burst"]["burst"]["t"], 203593)
        self.assertEqual(len({row["stimulus_sha256"] for row in meta.values()}), 9)

    def test_forward_gates_and_decoder(self):
        r = self.runs["carry"]
        self.assertEqual(r["residual"], 0)
        f = r["flyby"]
        self.assertEqual(f["residents"], [[201399, 9, 17, 1, 7]])
        self.assertEqual(f["hops"][:2], [[201392, 0, 8, 9, 2, 7], [201392, 1, 16, 17, 0, 7]])
        self.assertEqual(f["apertures"][0]["wait"], 136)
        self.assertEqual(self.runs["retry"]["flyby"]["apertures"][0]["wait"], 680)
        self.assertEqual(len(self.runs["reuse"]["flyby"]["apertures"]), 2)
        for r in self.runs.values():
            f = r["flyby"]
            self.assertEqual(f["descriptors"]["rows"], r["terminal"])
            self.assertEqual(len(f["gates"]["links"]), 16*len(f["apertures"]))
            self.assertEqual(len(f["hops"]), 42*len(f["apertures"]))
        # Same protected program, identical background noise plus the RX pair.
        base = self.runs["pass"]
        self.assertEqual(base["flyby"]["residents"], [])
        self.assertEqual(len(self.runs["carry"]["physical"]), base["faults"] + 2)

    def test_changed_hop_and_commit_rejected(self):
        from copy import deepcopy
        r = self.runs["carry"]
        for field, column, message in (("hops", 3, "bank transfer"), ("residents", 4, "resident")):
            f = deepcopy(r["flyby"])
            f[field][0][column] -= 1
            with self.assertRaisesRegex(ValueError, message):
                validate(dict(r, flyby=f))

    def test_resident_sign_bound_to_l1_trace(self):
        from copy import deepcopy
        r = self.runs["carry"]
        f = deepcopy(r["flyby"])
        f["residents"][0][-1] += 1
        with self.assertRaisesRegex(ValueError, "decoder exit"):
            validate(dict(r, flyby=f))
        wrong = [row for row in r["physical"] if row[0] != r["directed"][1][0]]
        with self.assertRaisesRegex(ValueError, "directed W5 reset"):
            validate(dict(r, physical=wrong, faults=len(wrong)))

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
