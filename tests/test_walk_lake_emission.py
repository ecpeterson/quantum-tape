"""Pin-level device, physical launch stream and replay integrity."""

import base64
import gzip
import json
import subprocess
import unittest
from importlib.util import find_spec
from pathlib import Path
from shutil import which
from tempfile import TemporaryDirectory

from php.walk_lake_parity_view import direct_recordings
from php.walk_lake_view import ROOT

HAVE = all(find_spec(k) for k in ("numpy", "stim", "pymatching"))


class RecordedBus(unittest.TestCase):
    def test_gate_bus(self):
        import sys
        from array import array

        reports = json.loads((ROOT / "docs/walk-lake-gates.json").read_text())
        for run in direct_recordings():
            data = reports[run["id"]]
            self.assertEqual(data["report"]["wire"], run["wire"])
            stats = data["checked"]
            self.assertEqual(stats["rows"], run["terminal"])
            self.assertEqual(stats["words"], 6 * 3584 * run["terminal"])
            self.assertEqual(stats["joins"], len(run["contacts"]))
            self.assertEqual(stats["MY"], 16)
            self.assertEqual(stats["T"], 8 if run["raw"] else 240)

            def unpack(k, data=data):
                return gzip.decompress(base64.b64decode(data[k]))

            def indices(k):
                a = array("H")
                a.frombytes(unpack(k))
                if sys.byteorder != "little":
                    a.byteswap()
                return a

            rows = indices("rows")
            ix = indices("index")
            panels = unpack("panels")
            self.assertEqual(len(rows), run["terminal"])
            self.assertEqual(max(rows) + 1, data["distinct"])
            self.assertEqual(len(ix), 28 * 6 * data["distinct"])
            self.assertEqual(len(panels), 128 * (max(ix) + 1))
            self.assertLessEqual(max(panels), 23)

            def gates(t, k, rows=rows, ix=ix, panels=panels):
                start = (rows[t] * 6 + k) * 28
                return b"".join(
                    panels[i * 128 : i * 128 + 128] for i in ix[start : start + 28]
                )

            e = run["readers"][0]["t"]
            # Match the gait parity two ticks later. Two Z resets add 2d² on top of regular extraction at birth.
            self.assertEqual(gates(e + 16, 0).count(2) - gates(e + 18, 0).count(2), 98)
            for t in (e - 1, e, e + 1, e + 15, e + 16):
                for k in range(6):
                    g = gates(t, k)
                    self.assertEqual(
                        sum(g.count(i) for i in range(6, 10)),
                        sum(g.count(i) for i in range(10, 14)),
                    )


@unittest.skipUnless(
    HAVE and which("iverilog") and which("vvp"), "walking dependencies and Icarus"
)
class IntegratedDevice(unittest.TestCase):
    def test_held_plan_and_queued_terminal(self):
        from php.walk_lake_rom import write_rom
        from php.walk_lake_station_gates import write_rom as station

        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            write_rom(path / "walk_lake_layers.hex")
            station(path / "walk_lake_station.hex", 7)
            for fast in [True, False]:
                opts = ["-DWALK_LAKE_DESCRIPTOR_ONLY"] if fast else []
                subprocess.run(
                    [
                        "iverilog",
                        "-g2012",
                        "-DWALK_LAKE_PROTECTED",
                        "-DWALK_LAKE_PINS",
                        "-DWALK_LAKE_SPATIAL",
                        *opts,
                        "-s",
                        "walk_lake_device_tb",
                        "-o",
                        "device.vvp",
                        *sorted((ROOT / "rtl").glob("walk_lake*.sv")),
                        ROOT / "tests" / "walk_lake_device_tb.sv",
                    ],
                    cwd=path,
                    check=True,
                )
                output = subprocess.check_output(
                    ["vvp", "device.vvp"], cwd=path, text=True, timeout=90
                )
                if fast:
                    self.assertIn("PASS 0 672 0", output)
                    self.assertIn("PASS 1 672 64", output)
                else:
                    self.assertIn("PLAN PASS", output)
