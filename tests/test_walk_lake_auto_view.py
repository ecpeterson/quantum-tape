"""Read the five protected adaptive replays without rerunning Icarus or Stim."""

import base64
import gzip
import json
import struct
import unittest
from dataclasses import asdict

from php.walk_lake_auto_view import recordings
from php.walk_lake_program import unpack_sequence
from php.walk_lake_view import address
from tests.test_walk_lake_view import tick


def unpack(data):
    return gzip.decompress(base64.b64decode(data))


class AdaptiveReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runs = {r["id"]: r for r in recordings()}

    def test_packets_and_physical_schedule(self):
        self.assertEqual(
            set(self.runs), {"auto01", "auto10", "auto11", "auto00", "reuse"}
        )
        for r in self.runs.values():
            wire = bytes.fromhex(r["wire"])
            requests = r["requests"]
            offset, start = 1, 0
            for i, im in enumerate(unpack_sequence(wire)):
                req = requests[i]
                self.assertEqual(req["index"], i)
                self.assertEqual(req["offset"], offset)
                self.assertEqual(req["hex"], im.to_bytes().hex())
                self.assertEqual(req["listing"], list(im.listing()))
                self.assertEqual(req["args"], json.loads(json.dumps(asdict(im))))
                self.assertEqual(req["start"], start)
                self.assertEqual(r["steps"][req["step"]]["start"], start)
                offset += len(im.to_bytes())
                start = req["stop"]
            self.assertEqual(offset, len(wire) - 4)
            self.assertEqual(start, r["terminal"])
            tick_at, previous = 0, (0, 0)
            for s in r["steps"]:
                req = requests[s["request"]]
                self.assertEqual(tick_at, s["start"])
                self.assertLessEqual(req["start"], tick_at)
                self.assertLessEqual(s["stop"], req["stop"])
                self.assertEqual(previous, (s["known"], s["frame"]))
                for layer in s["layers"]:
                    self.assertEqual(layer["start"], tick_at)
                    self.assertLess(layer["start"], layer["stop"])
                    tick_at = layer["stop"]
                self.assertLessEqual(tick_at, s["stop"])
                tick_at = s["stop"]
                previous = s["outKnown"], s["outFrame"]
            self.assertEqual(tick_at, r["terminal"])
            self.assertEqual(r["stop"] + 1, r["ticks"])

    def test_committed_signs_and_control(self):
        for r in self.runs.values():
            requests, life = r["requests"], r["life"]
            mid = 0
            for d in r["decisions"]:
                req = requests[d["request"]]
                s = r["steps"][req["step"]]
                if d["kind"] == "TAKE":
                    self.assertEqual(len(d["latches"]), 3)
                    self.assertTrue(all(d["start"] < t < d["t"] for t in d["latches"]))
                    self.assertEqual(d["value"], d["raw"][1] + 2 * d["raw"][2])
                if d["kind"] not in ("MR", "WHEN"):
                    continue
                self.assertEqual(d["before"], mid)
                self.assertEqual(s["mid"], mid)
                self.assertEqual(d["t"], s["stop"])
                if d["kind"] == "MR":
                    self.assertEqual(s["block"], 44)
                    old, fresh = life[d["old"]], life[d["fresh"]]
                    self.assertEqual(old["slot"], fresh["slot"])
                    self.assertEqual(old["end"], d["read"] + 1)
                    self.assertLess(d["read"], d["latch"])
                    if d["basis"] == "X" and d["reset"] == "Z":
                        self.assertEqual(fresh["birth"], old["end"])
                        self.assertLess(fresh["birth"], d["latch"])
                    else:
                        self.assertLessEqual(d["latch"], fresh["birth"])
                    self.assertLess(fresh["birth"], d["t"])
                    self.assertEqual(d["basis"], old["read"])
                    toggle = 0 if d["when"] is None else mid >> d["when"] & 1
                    basis = (req["args"]["basis"] == "X") ^ toggle
                    self.assertEqual(s["route"] >> 3 & 1, basis)
                    self.assertEqual(d["basis"], "ZX"[basis])
                    k = d["wire"] + 5 * basis
                    self.assertEqual(d["known"], s["known"] >> k & 1)
                    self.assertEqual(d["frame"], s["frame"] >> k & 1)
                    self.assertEqual(d["packet"], s["packets"][1][1] >> 10)
                    self.assertEqual(
                        d["correction"], d["known"] ^ d["frame"] ^ d["packet"]
                    )
                    self.assertEqual(d["value"], d["raw"] ^ d["correction"])
                    mid = (mid & ~(1 << d["dest"])) | (d["value"] << d["dest"])
                else:
                    self.assertEqual(s["block"], 45)
                    self.assertEqual(s["start"], s["stop"])
                    self.assertEqual(s["route"] >> 4, d["value"])
                    self.assertEqual(d["value"], mid >> 1 & 1)
                    self.assertEqual(s["outKnown"] ^ s["known"], d["value"] << 7)
                self.assertEqual(d["after"], mid)
            self.assertEqual(mid, r["mid"])
            if r["id"] != "reuse":
                self.assertEqual(r["id"], f"auto{mid & 1}{mid >> 1 & 1}")
        self.assertEqual(self.runs["reuse"]["rtl"]["read_bits"], 5)

    def test_retry_helper_sign_reaches_memory(self):
        r = self.runs["auto01"]
        self.assertEqual(r["checks"], [3, 0])
        _, a, b = [d for d in r["decisions"] if d["kind"] == "MR"]
        q = address((337, 1, 1, 2))
        self.assertIn([0, 0, "in", -1, q, 0, ""], tick(r, 424154)[0])
        self.assertIn([0, 0, "up", q, q, 7, ""], tick(r, 424161)[0])
        self.assertIn([1, 0, "low", q, -1, 0, "Z·D4"], tick(r, 424162)[0])
        gate = next(s for s in r["steps"] if s["start"] <= 424162 < s["stop"])
        self.assertEqual(gate["right"], ["CX", 2, 3])
        self.assertEqual(gate["frame"] >> 9, 0)
        self.assertEqual(gate["packets"][1][1] >> 9, 1)
        self.assertEqual(gate["outFrame"] >> 9, 1)
        self.assertEqual((a["known"], a["frame"], a["value"]), (1, 0, 0))
        self.assertEqual(
            (b["basis"], b["known"], b["frame"], b["value"]), ("X", 0, 1, 1)
        )
        self.assertEqual(r["steps"][-1]["outKnown"], 1 << 7)

    def test_protected_stations_and_physical_pins(self):
        for r in self.runs.values():
            station = r["station"]
            costs = unpack(station["costs"])
            self.assertEqual(len(costs), r["ticks"] * 2)
            clocks = [v >> 9 for (v,) in struct.iter_unpack("<H", costs)]
            self.assertEqual(max(clocks), r["rtl"]["peak_row_cycles"])
            self.assertEqual(clocks.index(max(clocks)), station["peak"])
            self.assertEqual(sum(clocks), r["rtl"]["spatial"]["row_cycles"])
            pins = station["inputs"]
            events = list(struct.iter_unpack("<IH", unpack(pins["events"])))
            self.assertEqual(events, sorted(events))
            self.assertLess(events[-1][0], r["ticks"])
            width = 28 * (r["d"] + 1) ** 2
            counts = [0, 0]
            for _, pin in events:
                counts[pin // width] += 1
            self.assertEqual(counts, pins["counts"])
