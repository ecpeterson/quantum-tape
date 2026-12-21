"""Check trace alignment with synthetic service counts, including a late tail."""

import json
import unittest
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

from php.walk_reconsider_pressure import analyze
from php.walk_service_records import LAPS, packet


class ServiceRecordTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name)
        self.d = 3
        w = 14 * (self.d + 1)
        rng = Random(701)
        self.ticks = [rng.choice([1, 9, 11, 260, 377, 888]) for _ in range(w * LAPS + self.d)]
        self.ticks[-1] = 25777
        self.trace = [
            dict(
                lap=i + 1,
                template="WAIT" if i < LAPS - 1 else "ACCEPT",
                dispatch=i * w + w // 2 - 6,
                commit=(i + 2) * w + w // 2 - 7,
                events=2 * i,
                x=0,
                z=1,
            )
            for i in range(LAPS)
        ]
        self.summary = dict(
            seed=701, p=0.001, d=self.d, decoder="example", reply="1101", events=2 * LAPS
        )

    def read(self):
        for k, value in dict(trace=self.trace, results=self.summary, ticks=self.ticks).items():
            (self.path / (k + ".json")).write_text(json.dumps(value))
        return packet(self.path)

    def test_tail_and_alignment(self):
        data = self.read()
        self.assertEqual(data["ops"][-1], "PARK")
        self.assertEqual(data["hits"][-1], 2)
        self.assertEqual(data["metrics"]["direct_min"], 25777)
        self.trace[-1]["template"] = "REJECT"
        with self.assertRaisesRegex(ValueError, "EXIT"):
            self.read()
        self.summary["reply"] = "1001"
        with self.assertRaisesRegex(ValueError, "receiver"):
            self.read()
        self.summary["events"] -= 2
        self.assertEqual(self.read()["ops"][-1], "FLUSH")
        self.trace[1]["commit"] += 1
        with self.assertRaisesRegex(ValueError, "misaligned"):
            self.read()

    def test_clock_counts(self):
        self.summary["ticks_total"] = sum(self.ticks) + 1
        with self.assertRaisesRegex(ValueError, "ticks_total"):
            self.read()
        self.ticks.pop()
        with self.assertRaisesRegex(ValueError, "d-row tail"):
            self.read()

    def test_stage_counts_and_measured_holds(self):
        self.summary["measured"] = dict(budget=250, capacity=8, paused_edges=1, extra_rounds=2)
        (self.path / "holds.json").write_text("[[89,2]]")
        service = [[n, 1, n - 1, 0, 0, 0, 0] for n in self.ticks]
        (self.path / "service.json").write_text(json.dumps(service))
        rtl = self.read()["rtl"]
        self.assertEqual(rtl["pauses"], [(33, 2)])
        self.assertEqual(rtl["work"][0][-1], 1)
        service[0][2] += 2
        (self.path / "service.json").write_text(json.dumps(service))
        with self.assertRaisesRegex(ValueError, "stage counts"):
            self.read()
