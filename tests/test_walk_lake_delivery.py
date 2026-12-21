"""Check the two-ring delivery measurements, retry and overload controls."""

import base64
import gzip
import json
import struct
import unittest
from collections import Counter
from pathlib import Path


def read(name):
    path = Path(__file__).resolve().parents[1] / "docs" / f"walk-lake-{name}.json"
    return json.loads(path.read_text())


class DeliveryTests(unittest.TestCase):
    def test_full_history_and_deadlines(self):
        reference = read("spatial")
        measured = read("protected")
        self.assertEqual(len(measured), 69)
        for before, after in zip(reference, measured, strict=True):
            with self.subTest(name=before["id"]):
                self.assertEqual(
                    after.pop("control"), {"isolated": 0, "lost": 0, "upset_tick": None}
                )
                pins = after.pop("pins")
                self.assertEqual(pins["checked_hits"], before["hits"])
                self.assertGreaterEqual(
                    pins["contraction_bits"] + pins["expansion_bits"], before["hits"]
                )
                self.assertEqual(after, before)

    def test_replay_inputs(self):
        inputs = read("inputs")
        self.assertEqual(set(inputs), {"retry", "pass", "busy", "burst"})
        records = {r["id"]: r for r in read("protected")}
        for name, data in inputs.items():
            row = records[name]
            self.assertEqual((data["ticks"], data["hits"]), (row["ticks"], row["hits"]))
            raw = gzip.decompress(base64.b64decode(data["events"]))
            counts = [0, 0]
            loads = Counter()
            last = (-1, -1)
            for t, pin in struct.iter_unpack("<IH", raw):
                self.assertGreater((t, pin), last)
                last = (t, pin)
                counts[pin // (28 * 64)] += 1
                loads[t] += 1
            self.assertLess(last[0], row["ticks"])
            self.assertEqual(counts, data["counts"])
            self.assertEqual(
                counts, [row["pins"]["contraction_bits"], row["pins"]["expansion_bits"]]
            )
            self.assertEqual(data["peak"], max(loads, key=loads.get))

    def test_armed_runs(self):
        records = {r["id"]: r for r in read("protected")}
        overload = next(
            r
            for r in read("buffer")
            if r["spatial"]["period"] == 20 and r["spatial"]["depth"] == 2
        )
        trials = read("upsets")
        self.assertEqual([r["id"] for r in trials], ["retry", "busy"])
        for trial in trials:
            clean = records[trial["id"]]
            if trial["id"] == "busy":
                clean["spatial"] = overload["spatial"]
            self.assertEqual(
                trial["control"], {"isolated": 2, "lost": 0, "upset_tick": 12880}
            )
            self.assertEqual({**trial, "control": clean["control"]}, clean)
