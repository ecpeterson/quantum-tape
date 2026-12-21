"""Exercise pitch transfers, actual FIFO pressure and archived timing coverage."""

import base64
import gzip
import json
import struct
import subprocess
import unittest
from pathlib import Path
from shutil import which
from tempfile import TemporaryDirectory

from tests.test_walk_lake_system import HAVE

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs"


@unittest.skipUnless(which("iverilog") and which("vvp"), "requires Icarus")
class WalkingBanks(unittest.TestCase):
    def test_all_lanes_loaded(self):
        with TemporaryDirectory() as tmp:
            output = Path(tmp) / "loaded"
            subprocess.run(
                [
                    "iverilog",
                    "-g2012",
                    "-s",
                    "walk_lake_spatial_tb",
                    "-o",
                    output,
                    *sorted((ROOT / "rtl").glob("walk_lake*.sv")),
                    ROOT / "tests" / "walk_lake_spatial_tb.sv",
                ],
                check=True,
            )
            log = subprocess.check_output(["vvp", output], text=True)
            self.assertIn("peak 41, checked 560 moving banks", log)

    @unittest.skipUnless(HAVE, "requires walk extras")
    def test_full_fifo_during_live_crossings(self):
        from php.walk_lake_rtl import RTLRun, compile_rtl

        with TemporaryDirectory() as tmp:
            exe = compile_rtl(phase=1, spatial=True, build=tmp)

            def execute(period, exact=False):
                run = RTLRun(
                    executable=exe,
                    p=0,
                    phase=1,
                    spatial=True,
                    period=period,
                    exact=exact,
                )
                # An isolated charge on D0 reaches the receiver. D1 also
                # injects on both sides of a wrap, while the FIFO is full.
                run.ch.pending.add((run.ch.active["D0"], 0, 4, 1))
                for t in (15, 16, 17, 32, 33, 110, 111, 112, 113, 159, 161):
                    run.ch.add_idle_fault(t, "D1", (2, 6), "X")
                result = run.execute()
                self.assertTrue(result["rejected"])
                self.assertEqual(result["ticks"], 328)
                self.assertEqual(run.rtl["snapshots"], [60, 43, 108, 324])
                q = run.rtl["spatial"]
                self.assertEqual((q["hops"], q["live_hops"], q["wraps"]), (20, 10, 2))
                return run.rtl

            normal = execute(100)
            self.assertEqual(normal, execute(100, exact=True))
            timing = normal["spatial"]
            self.assertEqual((timing["peak_fill"], timing["stall_clocks"]), (0, 0))
            saturated = execute(2)["spatial"]
            self.assertEqual(saturated["peak_fill"], 2)
            self.assertEqual(saturated["stalled_rows"], 162)
            self.assertEqual(saturated["stall_clocks"], 2038)
            self.assertEqual(saturated["queued_rows"], 167)
            self.assertEqual(saturated["row_cycles"], timing["row_cycles"])


class TimingArchive(unittest.TestCase):
    def test_all_programs_and_recordings(self):
        shared, spatial = (
            {
                r["id"]: r
                for r in json.loads((DOC / f"walk-lake-{name}.json").read_text())
            }
            for name in ("rtl", "spatial")
        )
        self.assertEqual(set(shared), set(spatial))
        self.assertEqual(len(spatial), 69)
        for name, record in spatial.items():
            with self.subTest(name=name):
                for key, value in shared[name].items():
                    if key not in ("cycles", "peak_row_cycles"):
                        self.assertEqual(value, record[key], key)
                self.assertLessEqual(record["peak_row_cycles"], 41)
                q = record["spatial"]
                self.assertEqual((q["period"], q["depth"]), (100, 2))
                self.assertEqual(
                    q["stall_clocks"] + q["queue_clocks"] + q["peak_fill"], 0
                )
                self.assertGreater(min(q["boundary_slack"], q["meter_slack"]), 0)
                self.assertEqual(q["hops"], (record["ticks"] - 657) // 16)
                self.assertEqual(q["wraps"], q["hops"] // 7)
        trials = json.loads((DOC / "walk-lake-buffer.json").read_text())
        self.assertEqual(
            [(r["spatial"]["period"], r["spatial"]["depth"]) for r in trials],
            [(40, 2), (20, 2), (20, 8)],
        )
        for trial in trials:
            baseline = spatial["busy"]
            for key in baseline.keys() - {"spatial"}:
                self.assertEqual(trial[key], baseline[key], key)
            q = trial["spatial"]
            for key in ("row_cycles", "physical_row_cycles", "hops", "live_hops"):
                self.assertEqual(q[key], baseline["spatial"][key], key)
            if q["period"] == 20:
                self.assertEqual(q["peak_fill"], q["depth"])
                self.assertLess(q["boundary_slack"], 0)
                self.assertGreater(q["stall_clocks"], 0)
            else:
                self.assertEqual(q["stall_clocks"], 0)
        stations = json.loads((DOC / "walk-lake-stations.json").read_text())
        self.assertEqual(set(stations), {"pass", "retry", "busy", "burst"})
        for name, trace in stations.items():
            record = spatial[name]
            self.assertEqual(trace["summary"], record)
            data = gzip.decompress(base64.b64decode(trace["costs"]))
            self.assertEqual(len(data), record["ticks"] * 2)
            words = [v for (v,) in struct.iter_unpack("<H", data)]
            moving = [w >> 9 for w in words]
            self.assertEqual(
                max(w & 511 for w in words), shared[name]["peak_row_cycles"]
            )
            self.assertEqual(max(moving), record["peak_row_cycles"])
            self.assertEqual(moving.index(max(moving)), trace["peak"])
            self.assertEqual(
                sum(moving[:-657]), record["spatial"]["physical_row_cycles"]
            )
            self.assertEqual(sum(moving), record["spatial"]["row_cycles"])
