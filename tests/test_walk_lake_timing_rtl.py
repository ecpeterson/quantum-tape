"""Check measurements, transfer signs and timing all the way to retirement."""

import unittest
from pathlib import Path
from shutil import which
from tempfile import TemporaryDirectory

from tests.test_walk_lake_device_replay import HAVE, run_device, stimulus

if HAVE:
    from php.walk_lake_emission import verify
    from php.walk_lake_flyby_gates import apertures
    from php.walk_lake_gallery import compile_examples
    from php.walk_lake_rect import _plan
    from php.walk_lake_rtl import RTLRun, compile_rtl


class TwoResets:
    """Inject only on the single pitch at the actual (retimed) rendezvous."""

    def batch(self, t, n, shape, **opts):
        if opts["join"] and n == 16:
            for k in (0, 7):
                plan = _plan(7, shape, k % 2, None, None, k == 0, False)
                yield t + k, plan.fault((0, "RX", ((4, 14),)), "Z")


@unittest.skipUnless(HAVE and which("iverilog") and which("vvp"), "walking tools")
class TimingRTL(unittest.TestCase):
    def check(self, label, actual, expected):
        self.assertEqual(actual, expected, label)

    def test_reader_station_and_held_plan(self):
        for timing, rounds in (("fast", 4032), ("short", 3696)):
            with self.subTest(timing=timing), TemporaryDirectory() as tmp:
                path = Path(tmp)
                sim, pins, result = stimulus(path, 29, flyby=(8, 9), timing=timing)
                self.assertEqual(result["terminal_tick"], rounds)
                run_device(path, True, flyby=True, timing=timing)
                audit = verify(path / "plans.txt", sim.record(), 7, rounds, full=False)
                self.assertEqual((audit["rows"], audit["T"], audit["MY"]), (rounds, 8, 16))
                with (path / "comparisons.txt").open() as stream:
                    self.assertEqual(pins.verify(self, stream)["checked_hits"], result["hits"])
                self.assertEqual((path / "results.txt").read_text().splitlines()[-1],
                                 f"release 2 {result['mid']} {sim.data[1] ^ sim.known_frame}")

    def test_retimed_handoff(self):
        for timing, start, stop in (("fast", 140320, 183792), ("short", 135712, 174720)):
            with self.subTest(timing=timing), TemporaryDirectory() as tmp:
                log = Path(tmp) / "plans.txt"
                # Omitting the schedule must select fast for both ROM and decoder.
                options = {} if timing == "fast" else {"timing": timing}
                exe = compile_rtl(build=tmp, flyby=True, protected=True, **options)
                sim = RTLRun(executable=exe, flyby=True, protected=True, seed=4, p=0,
                             gate_log=log, **options)
                self.assertEqual(sim.timing, timing)
                sim.ch.sampler = TwoResets()
                result = sim.execute_sequence(compile_examples()["handoff"])
                self.assertTrue(result["released"])
                self.assertEqual((result["faults"], result["residual"]), (2, 0))
                self.assertEqual(sim.ch.terminal_tick, stop)
                self.assertEqual(sim.rtl["spatial"]["stall_clocks"], 0)
                record = dict(sim.record(), d=7, timers=sim.ch.cal.timers, terminal=stop)
                port, = apertures(record)
                self.assertEqual((port["join"], port["split"], port["guard"]),
                                 (start, start + 16, start + 344))
                audit = verify(log, record, 7, stop, full=False)
                self.assertEqual((audit["rows"], audit["joins"]), (stop, 207))
