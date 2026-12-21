"""Independent cycle-level and interval-bound checks for the row service model."""

import json
import unittest
from collections import deque
from random import Random

from php.walk_reconsider_pressure import analyze


def _clocked(ticks, d, laps, budget, capacity, hold):
    """Advance a queue by single fast clock edges. A zero hold disables pausing."""
    queue = deque()
    done = 0
    peak = 0
    waits = []
    misses = []
    width = 7 * (2 * d + 2)

    def run(clocks):
        nonlocal done
        for _ in range(clocks):
            if queue:
                queue[0] -= 1
                if queue[0] == 0:
                    queue.popleft()
                    done += 1

    for i in range((laps + 1) * width):
        lap, step = divmod(i, width)
        capture = lap > 0 and step == width // 2 - 8
        delay = 0
        while True:
            full = i < len(ticks) and capacity is not None and len(queue) > capacity
            late = capture and done < lap * width + d
            if hold and (full or late):
                run(hold)
                delay += hold
            else:
                if late:
                    misses.append(lap)
                break
        if delay:
            waits.append(delay)
        if i < len(ticks):
            queue.append(ticks[i])
        peak = max(peak, len(queue) - 1)
        run(budget)
    return waits, peak, misses


def _interval_limit(ticks, d, laps, capacity):
    """Exhaust every interval that must complete by a specified edge."""
    width = 7 * (2 * d + 2)
    constraints = [(j * width + d, j * width + width // 2 - 8) for j in range(1, laps + 1)]
    if capacity is not None:
        constraints.extend((i - capacity, i) for i in range(capacity + 1, len(ticks)))
    minimum = 0
    for stop, edge in constraints:
        work = 0
        for first in reversed(range(stop)):
            work += ticks[first]
            intervals = edge - first
            minimum = max(minimum, (work + intervals - 1) // intervals)
    return minimum


class PressureTests(unittest.TestCase):
    def test_tail_and_setup(self):
        # d=3, the last row arrives at index 58. Capture at 76 and commit
        # at 77. The decoder has exactly 18 periods to finish that row.
        ticks = [1] * 58 + [126]
        stats = analyze(ticks, 3, 1, [6, 7], [0])
        self.assertEqual(stats["setup_margin_rounds"], 18)
        self.assertEqual(stats["direct_min"], 126)
        self.assertEqual(stats["deadline_min"], 7)
        self.assertEqual(stats["waiting_at_deadline_min"], 0)
        slow, just = stats["runs"]
        self.assertEqual(just["minimum_packet_slack_ticks"], 0)
        self.assertEqual(just["late_packets"], 0)
        self.assertEqual(just["direct_extra_rounds"], 17)
        self.assertEqual(slow["minimum_packet_slack_ticks"], -18)
        self.assertEqual(slow["first_late_packet"], 1)
        for r in slow["elastic"]:
            self.assertEqual(r["extra_rounds"], 3)
            self.assertEqual(r["packet_pauses"], 1)
            self.assertEqual(r["extra_ticks"], 18)

    def test_slots_and_simultaneous_release(self):
        # The second and third arrivals must queue. The first three
        # services finish by tick 15, exactly when the fourth arrives.
        ticks = [13] + [1] * 58
        stats = analyze(ticks, 3, 1, [5], [0, 1, 2])
        (run,) = stats["runs"]
        self.assertEqual(run["peak_waiting"], 2)
        self.assertEqual(run["late_packets"], 0)
        self.assertEqual([r["extra_rounds"] for r in run["elastic"]], [2, 1, 0, 0])
        self.assertEqual([r["extra_ticks"] for r in run["elastic"]], [8, 3, 0, 0])
        self.assertEqual([r["min_budget"] for r in stats["thresholds"]], [13, 7, 5, 1])
        self.assertEqual(stats["thresholds"][1]["binding"]["kind"], "fifo")

    def test_tail_can_mask_sustained_overload(self):
        # The startup and drain allow this finite trace to fit a budget
        # below its mean. Indefinitely many such rows would accumulate.
        run = analyze([100] * 59, 3, 1)
        self.assertEqual(run["deadline_min"], 78)
        self.assertEqual(run["mean_ticks"], 100)
        self.assertEqual(run["thresholds"][-1]["binding"]["work_ticks"], 5900)
        self.assertEqual(json.loads(json.dumps(run)), run)

    def test_random_clock_and_interval_oracles(self):
        rng = Random(743896)
        for d in (3, 5, 7):
            laps = 3
            ticks = [rng.randrange(1, 25) for _ in range(14 * (d + 1) * laps + d)]
            result = analyze(ticks, d, laps, [3, 9, 12, 14, 24], [0, 1, 5, 29])
            for threshold in result["thresholds"]:
                q = threshold["capacity"]
                self.assertEqual(threshold["min_budget"], _interval_limit(ticks, d, laps, q))
                block = threshold["binding"]
                steps = block["available_periods"]
                work = sum(ticks[block["first_row"] : block["last_row"] + 1])
                self.assertEqual(work, block["work_ticks"])
                self.assertEqual((work + steps - 1) // steps, threshold["min_budget"])
            for run in result["runs"]:
                b = run["budget"]
                _, peak, misses = _clocked(ticks, d, laps, b, None, 0)
                self.assertEqual(peak, run["peak_waiting"])
                self.assertEqual(len(misses), run["late_packets"])
                self.assertEqual(misses[0] if misses else None, run["first_late_packet"])
                for row in run["elastic"]:
                    q = row["capacity"]
                    waits, queued, late = _clocked(ticks, d, laps, b, q, b)
                    self.assertFalse(late)
                    self.assertEqual(row["peak_waiting"], queued)
                    self.assertEqual(row["paused_edges"], len(waits))
                    self.assertEqual(row["extra_rounds"] * b, sum(waits))
                    self.assertEqual(row["peak_pause_rounds"] * b, max(waits, default=0))
                    delays, _, _ = _clocked(ticks, d, laps, b, q, 1)
                    self.assertEqual(row["extra_ticks"], sum(delays))

    def test_inputs(self):
        with self.assertRaises(ValueError):
            analyze([1] * 58, 3, 1)
        with self.assertRaises(ValueError):
            analyze([0] * 59, 3, 1)
        with self.assertRaises(ValueError):
            analyze([1] * 59, 3, 1, budgets=[0])
        with self.assertRaises(ValueError):
            analyze([1] * 59, 3, 1, capacities=[-1])
        self.assertEqual(analyze([1] * 59, 3, 1)["deadline_min"], 1)
