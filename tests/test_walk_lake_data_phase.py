"""Reset alignment of unequal, continuously walking factory and data strips."""

import unittest
from pathlib import Path
from shutil import which
from tempfile import TemporaryDirectory

from php.walk_lake_aperture import rendezvous
from php.walk_lake_flyby_gates import apertures, audit
from tests.test_walk_lake_cultivation_live import HAVE, direct


class ResetPhase(unittest.TestCase):
    def test_arrivals(self):
        for phase in range(9):
            for receiver in ("D5", "D4"):
                def arrival(t):
                    return rendezvous(t, 16, data_phase=phase, receiver=receiver)

                # Independently sweep every W5 arrival over the joint period.
                valid = [k*16 for k in range(2, 72, 8)
                         if (k + phase + int(receiver[1])) % 9 == 0]
                first, = valid
                self.assertEqual(arrival(0), first)
                self.assertEqual(arrival(first), first)
                self.assertEqual(arrival(first + 1), first + 1152)

    def test_invalid_reset(self):
        for value in (True, -1, 9, 1.5):
            with self.assertRaisesRegex(ValueError, "data_phase"):
                rendezvous(0, 16, data_phase=value)
        with self.assertRaisesRegex(ValueError, "receiver"):
            rendezvous(0, 16, receiver="V5")

    def test_retry_slack(self):
        for phase, expected in (
            (0, [2080, 2080, 2080]), (2, [1184, 2336, 2336]),
            (3, [1312, 1312, 2464]), (4, [1440, 1440, 1440]),
        ):
            self.assertEqual([rendezvous(128*n + 3*328, 16, data_phase=phase)
                              for n in (1, 2, 3)], expected)


@unittest.skipUnless(HAVE and which("iverilog") and which("vvp"), "walking tools")
class ProtectedPhase(unittest.TestCase):
    def test_direct_gate_grid(self):
        from php.walk_lake_flyby_gates import audit_schedule
        from php.walk_lake_pipeline import Pipeline, Schedule, benchmark

        sim = Pipeline(seed=1, p=2e-6)
        result = sim.execute_sequence(Schedule(data_phase=4).pack(benchmark("single")),
                                      strikes=(0,))
        self.assertTrue(result["released"])
        record = sim.record()
        self.assertEqual(record["receiver"], "D4")
        checked = audit_schedule(record)
        self.assertEqual(checked["rounds"], 3696)
        self.assertEqual((checked["joints"], checked["couplers"]), (1, 28))
        self.assertEqual(checked["appliances"], 16)
        with self.assertRaisesRegex(ValueError, "cross-module"):
            apertures(dict(record, receiver="D5"))
        with self.assertRaisesRegex(ValueError, "aperture"):
            apertures(dict(record, data_phase=3))

    def test_accepted_and_retried(self):
        from php.walk_lake_auto_t import branch_score
        from php.walk_lake_emission import verify
        from php.walk_lake_rtl import RTLRun, compile_rtl

        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            opts = dict(protected=True, flyby=True, data_phase=3)
            exe = compile_rtl(build=folder, **opts)
            records = []
            for job, seed, p, strikes in (("pass", 1023, 3e-5, ()), ("retry", 1, 2e-6, (0,))):
                log = folder / f"{job}.log"
                sim = RTLRun(executable=exe, seed=seed, p=p, gate_log=log, **opts)
                result = sim.execute_sequence(direct(), strikes=strikes)
                self.assertTrue(result["released"])
                self.assertEqual(result["terminal_tick"], 8400)
                self.assertEqual(result["residual"], 0)
                self.assertLess(branch_score(sim, meter_bits=4)["max_entry_error"], 1e-12)
                self.assertEqual(sim.rtl["pins"]["checked_hits"], result["hits"])
                self.assertEqual(sim.rtl["spatial"]["stall_clocks"], 0)
                record = dict(sim.record(), d=7, timers=sim.ch.cal.timers, terminal=8400,
                              id=job, physical=[])
                records.append(record)
                port, = apertures(record)
                self.assertEqual((port["join"], port["split"], port["guard"]), (1312, 1328, 1656))
                self.assertEqual(port["birth"], 128 if not strikes else 256)
                with self.assertRaisesRegex(ValueError, "aperture"):
                    apertures(dict(record, data_phase=0))
                desc = verify(log, record, 7, 8400, full=False)
                self.assertEqual(desc["rows"], 8400)
                self.assertEqual(desc.get("MY", 0), 16 if strikes else 0)
            # The retry exercises the stationary MY cut at lab x=72. Expand
            # every gate on all 16 reader rounds and every cross-ring CX.
            reader, = sim.ch.readers
            self.assertEqual((reader["t"] + (4 + 3)*16) % 144, 72)
            checked = audit(folder, records)
            self.assertEqual(checked["joints"], 2)
            self.assertEqual(checked["runs"]["retry"]["station"], 16)
            self.assertEqual(len(checked["runs"]["retry"]["links"]), 16)
