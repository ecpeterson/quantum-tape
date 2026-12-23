"""Publication gallery contracts. Run with Python site packages disabled."""
from pathlib import Path
import unittest

from php.release import describe
from php.walk_lake_gallery import compile_examples, gallery, programs, public_examples
from php.walk_lake_program import pack_sequence, unpack_sequence
from php.walk_lake_flyby_view import validate


class GalleryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = gallery()
        cls.runs = {r["id"]: r for r in cls.data["runs"]}

    def test_public_programs(self):
        expected = public_examples()
        self.assertEqual(len(expected), 8)
        self.assertEqual(len(self.runs), 13)
        self.assertEqual({r["example"] for r in self.runs.values()}, set(expected))
        for run in self.runs.values():
            wire = bytes.fromhex(run["binary"])
            self.assertEqual(wire, expected[run["example"]])
            if "pipeline" in run:
                self.assertEqual(wire[:2], bytes((0xB8 if run["id"] == "tht" else 0xBF, 0xF5)))
                self.assertEqual(run["rtl"]["snapshots"], run["pipeline"]["snapshots"])
                self.assertEqual(run["gateBus"]["format"], "flyby")
                self.assertLess(run["pipeline"]["max_row_gap"], 100)
            else:
                self.assertEqual(wire, pack_sequence(i.to_bytes() for i in unpack_sequence(wire)))
                self.assertEqual(run["rtl"]["spatial"]["stall_clocks"], 0)
            self.assertEqual(run["kind"], "processor")
            self.assertTrue(run["station"]["inputs"])
            self.assertEqual(run["flyby"]["lengths"], [8, 8, 9, 9])
            self.assertEqual(run["rtl"]["pins"]["checked_hits"], run["hits"])
            self.assertEqual(run["terminal"] % 112, 0)
            if run["example"].startswith("direct-"):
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

    def test_take_supply_matches_archived_packet(self):
        from php.walk_lake_auto_view import restore_take_supply

        for name in ("dirRetry", "auto01", "reuse"):
            take, = [q for q in self.runs[name]["requests"] if q["kind"] == "TakeT"]
            self.assertEqual(take["args"]["supply"], "distilled")
        for name in ("dirRetry", "cult"):
            request = self.runs[name]["requests"][0]
            wrong = "cultivated" if name == "dirRetry" else "distilled"
            forged = dict(request, args=dict(request["args"], supply=wrong))
            with self.assertRaisesRegex(ValueError, "TakeT arguments"):
                restore_take_supply({"requests": [forged]})

    def test_cultivation_and_feedback(self):
        self.assertEqual(self.data["runs"][0]["id"], "carry")
        a, b = self.runs["cult"], self.runs["cultRetry"]
        self.assertEqual(a["binary"], b["binary"])
        self.assertEqual(a["binary"], compile_examples()["direct-cultivated"].hex())
        for r, checks, wait, basis in ((a, [0], 968, 0), (b, [1, 0], 840, 1)):
            self.assertEqual(r["timing"], "fast")
            self.assertEqual(r["checks"], checks)
            self.assertEqual(r["terminal"], 9184)
            self.assertEqual(r["requests"][0]["args"]["supply"], "cultivated")
            port, = r["flyby"]["apertures"]
            self.assertEqual((port["birth"], port["wait"], port["join"]),
                             (128 * len(checks), wait, 2080))
            tail = r["decisions"][len(checks):]
            self.assertEqual([d["kind"] for d in tail], ["TAKE", "MR", "BASIS", "PARITY", "WHEN"])
            _, _, choose, measure, action = tail
            self.assertEqual(choose["value"], basis)
            self.assertEqual(measure["samples"], [8808, 8808 + 16 * basis])
            self.assertEqual(action["before"], measure["after"])
            self.assertEqual(action["value"], measure["after"] >> action["source"] & 1)

    def test_station_handoff_binds_pins_and_decoder(self):
        r, other = self.runs["cult"], self.runs["cultRetry"]
        station = dict(r["station"], inputs=dict(r["station"]["inputs"],
                       events=other["station"]["inputs"]["events"]))
        with self.assertRaisesRegex(ValueError, "F0 contraction"):
            validate(dict(r, station=station))
        with self.assertRaisesRegex(ValueError, "decoder input"):
            validate(dict(r, chunks=other["chunks"]))

    def test_release_metadata(self):
        meta = {key: describe(r) for key, r in self.runs.items()}
        self.assertEqual(meta["tht"]["receiver"], "D4")
        self.assertEqual(meta["train"]["data_phase"], 5)
        self.assertEqual(meta["tht"]["cultivation"]["attempts"][1]["request"], 5)
        self.assertEqual(meta["dirRaw"]["gate_solver"], "weighted")
        self.assertEqual(meta["dirRaw"]["replay_solver"], "weighted")
        self.assertEqual(meta["dirRetry"]["seed_strikes"], [0])
        self.assertEqual(meta["busy"]["stress"]["seed"], 3)
        self.assertEqual(meta["busy"]["residual"], 144)
        self.assertEqual(meta["retry"]["controller_trial"]["upset_tick"], 12880)
        self.assertEqual(meta["retry"]["checks"], [3, 0])
        self.assertEqual(meta["burst"]["burst"]["t"], 203593)
        self.assertEqual(len({row["stimulus_sha256"] for row in meta.values()}), 13)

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
