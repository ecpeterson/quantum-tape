"""Drive block 47 using local physical reports and a live walking decoder."""
from pathlib import Path
from shutil import which
import subprocess
from tempfile import TemporaryDirectory
import unittest

from tests.test_walk_lake_cultivation_live import HAVE, direct

if HAVE:
    from php.walk_lake_auto_t import branch_score
    from php.walk_lake_rtl import RTLRun, compile_rtl


@unittest.skipUnless(HAVE and which("iverilog") and which("vvp"), "walking dependencies and Icarus")
class StationProcessor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.exe = compile_rtl(build=folder.name, protected=True, flyby=True, cultivation=True)

    def run_job(self, *, limit=3, **kw):
        sim = RTLRun(executable=self.exe, protected=True, flyby=True, **kw)
        r = sim.execute_sequence(direct(limit=limit))
        self.assertEqual(sim.rtl["pins"]["checked_hits"], r["hits"])
        self.assertFalse(r["rejected"])
        return sim, r

    def test_checked_headers_and_placement(self):
        from tests.test_walk_lake_program_rtl import (
            IDLE, RESET, ROOT, checked, clifford, envelope, load,
        )

        # Both CRCs are good. Only the first slot can contain cultivation.
        rows, expected = [], []
        for first in (True, False):
            for header in range(0xe0, 0xf0):
                prefix = b"\xa0" if first else b"\xa1" + clifford(1)
                wire = envelope(prefix + checked(bytes([header])))
                rows += [RESET, *load(wire), IDLE]
                expected.append(header in (0xe0, 0xe1, 0xe2) or first and header in (0xe4, 0xe5, 0xe6))
        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            (path / "rows").write_text("\n".join(rows) + "\n")
            subprocess.run(["iverilog", "-g2012", "-s", "walk_lake_program_tb",
                            "-Pwalk_lake_program_tb.CULTIVATION=1", "-o", "parser",
                            ROOT / "rtl/walk_lake_program.sv", ROOT / "tests/walk_lake_program_tb.sv"],
                           cwd=path, check=True)
            log = subprocess.check_output(["vvp", "parser", "+INPUT=rows"], text=True, cwd=path)
        ready = [line.split()[1:3] for line in log.splitlines() if line.startswith("P ")]
        self.assertEqual(ready, [["1", "0"] if ok else ["0", "1"] for ok in expected])

    def test_data_abort_overrides_retry_and_success(self):
        # In the second lap the station would reject again at seed 1
        # or accept at seed 22. Neither reply may override the data abort.
        for seed in (1, 22):
            sim = RTLRun(executable=self.exe, protected=True, flyby=True, seed=seed, p=1e-3)
            r = sim.execute_sequence(direct())
            self.assertTrue(r["rejected"])
            self.assertFalse(r["released"] or r["exhausted"] or sim.ch.sources)
            self.assertEqual([a["accepted"] for a in r["attempts"]], [False])
            self.assertEqual(sim.ch.t, 256)
            self.assertEqual([i["block"] for i in sim.issues], [47, 47])

    def test_exhaustion(self):
        sim, r = self.run_job(limit=1, p=0, strike=True)
        self.assertTrue(r["exhausted"])
        self.assertFalse(r["released"] or sim.ch.sources or sim.ch.links)
        self.assertEqual(r["terminal_tick"], 128)

    def test_retry_through_held_meters_and_bad_controller(self):
        sim, r = self.run_job(p=2e-6, strike=True, delay_meters=True, upset=True)
        self.assertTrue(r["released"])
        self.assertEqual([a["accepted"] for a in r["attempts"]], [False, True])
        self.assertEqual(sim.rtl["control"]["isolated"], 2)
        self.assertEqual(sim.ch.sources[0]["t"], 256)
        self.assertEqual(r["terminal_tick"], 9184)
        self.assertLess(branch_score(sim, meter_bits=4)["max_entry_error"], 1e-12)

    def test_open_syndromes_and_raw_reports(self):
        sim, r = self.run_job(seed=1023, p=3e-5)
        self.assertTrue(r["released"])
        self.assertTrue(r["attempts"][0]["station_faults"])
        first = sim.ch.sources[0]
        self.assertEqual(len(set(first["raw_checks"]) ^ set(first["correct_checks"])), 4)
        self.assertEqual(r["residual"], 0)
        self.assertGreater(sim.rtl["snapshots"][1], 0)
        self.assertLess(branch_score(sim, meter_bits=4)["max_entry_error"], 1e-12)
