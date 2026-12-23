"""End-to-end instructions, herald timing and live buffer regressions."""
import unittest
from dataclasses import replace
from importlib.util import find_spec
from shutil import which
from unittest.mock import patch
from zlib import crc32

from php.walk_lake_program import (
    Measure, Readout, TakeT, When, compile_parity_t, pack_sequence, unpack_sequence,
)

HAVE = all(find_spec(m) for m in ("numpy", "stim", "pymatching"))
if HAVE:
    from php.walk_lake_cultivation_source import Source
    from php.walk_lake_flyby_gates import apertures
    from php.walk_lake_pipeline import (
        Pipeline, Schedule, benchmark, branch_error, cold_phase, unpack,
    )


@unittest.skipUnless(HAVE, "walking dependencies")
class PipelineTests(unittest.TestCase):
    def test_version_checks_and_request_bounds(self):
        plan = Schedule()
        program = benchmark()
        wire = plan.pack(program)
        self.assertEqual((len(wire), unpack(wire)), (31, (plan, program)))
        # A is the installed controller. It must not execute B or late
        # cultivation on the old schedule.
        with self.assertRaises(ValueError):
            pack_sequence(op.to_bytes() for op in program)
        with self.assertRaises(ValueError):
            unpack_sequence(wire)
        with self.assertRaises(ValueError):
            unpack(pack_sequence(op.to_bytes() for op in benchmark("single")))
        for ops in ([], (TakeT(),), compile_parity_t(raw=True), (When(0, "Z", 0),),
                    (Readout(), *program), benchmark("train") + (Readout(),)):
            with self.assertRaises(ValueError):
                plan.pack(ops)
        for index in range(len(wire)*8):
            bad = bytearray(wire)
            bad[index//8] ^= 1 << (index%8)
            sim = Pipeline()
            with self.assertRaises(ValueError):
                sim.execute(request=bytes(bad))
            self.assertFalse(sim.ch.t or sim.issues)
        for index, mask in ((1, 144), (1, 15), (3, 1), (0, 1)):
            bad = bytearray(wire[:-4])
            bad[index] ^= mask
            with self.assertRaises(ValueError):
                unpack(bytes(bad) + crc32(bad).to_bytes(4, "big"))

    def test_single_stages_and_phase_slack(self):
        self.assertEqual([cold_phase("D4", i) for i in (1, 2, 3)], [3, 4, 5])
        self.assertEqual([cold_phase("D5", i) for i in (1, 2, 3)], [2, 3, 4])
        for plan, ticks in (
            (Schedule(0, "D5", False), 9184),
            (Schedule(3, "D5", False), 8400),
            (Schedule(0, "D5"), 6832),
            (Schedule(3, "D5"), 6048),
            (Schedule(4, "D4", False), 6048),
            (Schedule(4), 3696),
            (Schedule(5), 3808),
        ):
            sim = Pipeline(seed=1, p=2e-6)
            r = sim.execute_sequence(plan.pack(benchmark("single")), strikes=(0,))
            self.assertEqual(r["terminal_tick"], ticks, plan)
            self.assertEqual([a["accepted"] for a in sim.attempts], [False, True])
            self.assertEqual(r["residual"], 0)
            self.assertLess(branch_error(sim, "single"), 1e-12)
        # A second independent strike misses the +4 window, while +5
        # still sees its first available W5/D4 encounter.
        original = Source.sample
        for phase, expected in ((4, 4816), (5, 3808)):
            sim = Pipeline(p=0)

            def two_strikes(src, p, **kwargs):
                return original(src, p, strike=len(sim.decisions) < 2)

            with patch.object(Source, "sample", two_strikes):
                r = sim.execute_sequence(Schedule(phase).pack(benchmark("single")))
            self.assertEqual([a["accepted"] for a in sim.attempts], [False, False, True])
            self.assertEqual(r["terminal_tick"], expected)
            self.assertLess(branch_error(sim, "single"), 1e-12)

    def test_tht_retry_during_clifford(self):
        s = Pipeline(p=3e-5, seed=1023)
        r = s.execute_sequence(Schedule().pack(benchmark()), strikes=(5,))
        self.assertTrue(r["released"])
        self.assertEqual((r["terminal_tick"], r["residual"]), (32592, 0))
        self.assertLess(branch_error(s, "tht"), 1e-12)
        self.assertEqual([a["request"] for a in s.attempts], [0, 5, 5])
        self.assertEqual([a["accepted"] for a in s.attempts], [True, False, True])
        launch, retry = s.attempts[1:]
        consumer = next(rec for rec in s.requests if rec["index"] == 5)
        self.assertTrue(consumer["prefetched"])
        self.assertEqual(s.requests[2]["checks"], [])
        self.assertEqual(consumer["checks"], [launch["syndrome"], 0])
        self.assertEqual(launch["start"], consumer["launch"])
        self.assertLess(retry["stop"], consumer["start"])
        self.assertEqual([q["join"] for q in apertures(s.record())], [1440, 30240])
        self.assertEqual([r["index"] for r in s.requests], [0, 3, 4, 5, 8])
        self.assertEqual([r["through"] for r in s.requests if "through" in r], [2, 7])
        self.assertEqual(s.ch.t, r["terminal_tick"] + 657)
        self.assertEqual(sum(d["kind"] == "H" for d in s.decisions), 1)
        for d in s.deliveries:
            self.assertEqual(d["first"] % 128, 0)
            self.assertEqual(d["completed"] % 128, 0)

    def test_throughput_and_single_slot_ownership(self):
        for early, ticks in ((False, 17696), (True, 14224)):
            sim = Pipeline(seed=1023, p=3e-5)
            r = sim.execute_sequence(Schedule(prefetch=early).pack(benchmark("train")), strikes=(4,))
            self.assertEqual(r["terminal_tick"], ticks)
            self.assertLess(branch_error(sim, "train"), 1e-12)
            self.assertEqual(len(apertures(sim.record())), 4)
            self.assertEqual(len(sim.attempts), 5)
            self.assertEqual([a["early"] for a in sim.deliveries], [False] + [early]*3)
            births = [life.birth for life in sim.ch.geo.life if life.slot == "F0"]
            self.assertEqual(births, [a["stop"] for a in sim.attempts if a["accepted"]])
            for d in sim.deliveries[1:]:
                self.assertEqual(d["blocked"] == 0, early)
                self.assertEqual(d["held"] > 0, early)
                for life in sim.ch.geo.life:
                    if life.slot[0] in "FW" and life.birth < d["first"]:
                        self.assertLessEqual(life.end + sim.ch.h, d["first"])

    def test_live_storage_and_hidden_failure(self):
        # A physical memory fault in an accepted F0 must produce a syndrome
        # before demand, and a silent logical error must survive into the score.
        for pauli in "XYZ":
            sim = Pipeline(p=0)
            sim.ch.add_idle_fault(3400, "F0", (2, 2), pauli)
            r = sim.execute_sequence(Schedule().pack(benchmark("pair")))
            d = r["deliveries"][1]
            self.assertLessEqual(d["completed"], 3400)
            self.assertLess(3400, d["demand"])
            self.assertEqual(r["faults"], 1)
            self.assertTrue(any(3400 <= t < d["demand"] for t, *_ in sim.ch.hits))
            self.assertLess(branch_error(sim, "pair"), 1e-12)
        original = Source.sample

        def hidden(src, *args, **kwargs):
            trial = original(src, *args, **kwargs)
            a, b = trial.amplitudes
            return replace(trial, amplitudes=(a, -b)) if sim.deliveries else trial

        sim = Pipeline(p=0)
        with patch.object(Source, "sample", hidden):
            r = sim.execute_sequence(Schedule().pack(benchmark("pair")))
        self.assertTrue(r["released"])
        self.assertGreater(branch_error(sim, "pair"), .2)

    def test_exhaustion_does_not_touch_next_scratch(self):
        sim = Pipeline(p=0)
        r = sim.execute_sequence(Schedule().pack(benchmark("pair", limit=1)), strikes=(4,))
        self.assertTrue(r["exhausted"])
        self.assertFalse(r["released"] or r["rejected"])
        self.assertEqual([r["status"] for r in sim.requests], ["done", "done", "exhausted"])
        self.assertEqual(len(sim.ch.sources), 1)
        self.assertEqual(len(apertures(sim.record())), 1)
        self.assertLess(sim.attempts[-1]["stop"], r["terminal_tick"])
        self.assertEqual(sim.deliveries[-1]["held"], 0)
        self.assertEqual(sim.requests[1]["active"], sim.ch.active)
        self.assertEqual(sim.requests[1]["mid"], sim.mid)
        self.assertLess(branch_error(sim, "single"), 1e-12)
        with self.assertRaisesRegex(ValueError, "one job"):
            sim.execute_sequence(Schedule().pack(benchmark("single")))

    def test_data_abort_suppresses_second_herald(self):
        for seed in (1, 22):
            sim = Pipeline(seed=seed, p=1e-3)
            r = sim.execute_sequence(Schedule().pack(benchmark("single")))
            self.assertTrue(r["rejected"])
            self.assertFalse(r["released"] or r["exhausted"] or sim.ch.sources)
            self.assertEqual([a["accepted"] for a in r["attempts"]], [False])
            self.assertEqual(sim.ch.t, 256)
            self.assertEqual([i["block"] for i in sim.issues], [47, 47])

    def test_no_fusion_across_a_guard_and_readout(self):
        t = benchmark("single")
        alternate = (Measure(0, dest=3), t[0], replace(t[1], when=3), *t[2:], Readout())
        sim = Pipeline(p=0, input_label=4)
        r = sim.execute_sequence(Schedule().pack(alternate))
        self.assertEqual(r["readout"]["value"], 4)
        self.assertFalse(any("through" in rec for rec in sim.requests))


@unittest.skipUnless(HAVE and which("iverilog") and which("vvp"), "station RTL")
class StationTests(unittest.TestCase):
    def test_rearm_without_reset(self):
        from php.walk_lake_cultivator_rtl import Cultivator

        ops = tuple(op for limit in (1, 3, 2, 1)
                    for op in benchmark("single", limit=limit))
        with Cultivator() as unit:
            sim = Pipeline(seed=1, p=0, station=unit)
            r = sim.execute_sequence(Schedule().pack(ops), strikes=(4, 8, 12))
        self.assertTrue(r["station_rtl"] and r["exhausted"])
        self.assertEqual([a["accepted"] for a in sim.attempts],
                         [True, False, True, False, True, False])
        self.assertEqual(len(sim.ch.sources), 3)
        self.assertEqual(len(apertures(sim.record())), 3)
        self.assertEqual(sim.deliveries[-1]["held"], 0)
