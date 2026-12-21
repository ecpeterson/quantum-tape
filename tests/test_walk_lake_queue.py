"""Independent timing checks for the shared Lake decoder service replay."""

import json
import unittest
from random import Random

from php.walk_lake_queue import DEPTHS, PERIOD, SAVED, Queue, replay, summarize


class QueueTests(unittest.TestCase):
    def test_elided_rows_arrive_individually_while_backlogged(self):
        first = ["row 0 18 1 350"]
        short = replay("run", first + ["row 1 368 6 1"], 378)
        full = replay(
            "run", first + [f"row {i} {367 + i} 1 1" for i in range(1, 7)], 378
        )
        self.assertEqual(short, full)
        self.assertEqual(short.rows, 7)
        self.assertEqual(short.fixed.waited_clocks, 250 + 151 + 52)
        self.assertEqual(short.fixed.peak_depth, 3)
        self.assertEqual(
            [q.blocked_clocks for q in short.fifo.values()], [250, 150, 50, 0, 0]
        )
        self.assertAlmostEqual(
            summarize([short])["fifo"]["1"]["throughput_loss"], 150 / 850
        )

    def test_control_edges_use_measured_offsets_and_finish_by_next_arrival(self):
        trial = replay(
            "edge",
            [
                "layer 0 17",
                "open 0 18",
                "row 0 19 1 96",
                "close 1 116",
                "fold 1 118",
                "meter 1 119",
                "layer 1 120",
                "open 1 121",
                "row 1 123 4 1",
                "fold 5 128",
            ],
            131,
        )
        self.assertEqual(trial.startup, 19)
        self.assertEqual(trial.drain, 4)
        self.assertEqual(trial.gaps, {8: 1, 0: 3})
        self.assertEqual(trial.slack["fold"], [0, 97])
        self.assertEqual(trial.slack["meter"], [-1])
        self.assertEqual(trial.fixed.waited_clocks, 4)
        self.assertEqual(trial.fifo[0].blocked_clocks, 4)
        self.assertEqual(trial.fifo[1].blocked_clocks, 0)
        self.assertEqual(trial.slack["open"], [-3])
        self.assertEqual(trial.slack["interval"], [-4])
        self.assertEqual(trial.gated[1].blocked_clocks, 4)
        self.assertEqual(trial.gated[1].waited_clocks, 0)

    def test_streaming_queue_matches_full_start_history(self):
        rng = Random(254)
        rows = []
        for _ in range(300):
            service = rng.choice([1, 20, 100, 140, 300])
            gap = rng.choice([0, 0, 0, 8])
            rows.append((service, gap, rng.choice([0, gap])))
        for d in (*DEPTHS, None):
            with self.subTest(waiting_slots=d):
                q = Queue(d)
                starts = []
                due = end = waits = stalls = depth = 0
                for i, (service, gap, barrier) in enumerate(rows):
                    # If i-d is still waiting when i arrives, admission
                    # must wait until i-d starts. Ties free a slot.
                    start = max(due, end + gap)
                    admit = max(due, end + barrier if barrier else 0)
                    if d == 0:
                        admit = start
                    elif d and i >= d:
                        admit = max(admit, starts[i - d])
                    starts.append(start)
                    waits += start - admit
                    stalls += admit - due
                    depth = max(depth, sum(s > admit for s in starts))
                    end = start + service
                    due = admit + PERIOD
                    q.offer(i, 1, service, gap, barrier)
                    self.assertEqual(q.ready, end)
                    self.assertEqual(q.peak_depth, depth)
                    self.assertEqual(q.waited_clocks, waits)
                    self.assertEqual(q.blocked_clocks, stalls)

    def test_malformed_trace(self):
        for bad in ["row 1 0 1 1", "row 0 0 5 2", "row 0 0 0 1", "row 0 30 1 9"]:
            with self.assertRaises(ValueError):
                replay("invalid", [bad], 35)

    def test_saved_trace_accounts_for_every_clock(self):
        data = json.loads(SAVED.read_text())
        saved = json.loads(SAVED.with_name("walk-lake-rtl.json").read_text())
        summary = data["summary"]
        self.assertEqual(len(data["cases"]), 69)
        for case, ref in zip(data["cases"], saved, strict=True):
            self.assertEqual(case["id"], ref["id"])
            self.assertEqual(case["rows"], ref["ticks"])
            self.assertEqual(case["peak_service"], ref["peak_row_cycles"])
            self.assertEqual(
                case["startup_clocks"]
                + case["service_clocks"]
                + case["between_clocks"]
                + case["drain_clocks"],
                ref["cycles"],
            )
        self.assertEqual(sum(data["service_histogram"].values()), summary["rows"])
        self.assertEqual(sum(data["between_histogram"].values()), summary["rows"] - 69)
        self.assertEqual(summary["fixed"]["peak_waiting_rows"], 33)
        self.assertEqual(summary["fixed"]["edges"]["meter"]["missed"], 0)
        self.assertEqual(
            summary["fixed"]["missed_edges"][-1],
            {"id": "busy", "tick": 201240, "event": "interval", "late": 691},
        )
        self.assertEqual(summary["fifo"]["0"]["clocks"], 30058)
        self.assertEqual(summary["with_barriers"]["unlimited"]["clocks"], 691)
