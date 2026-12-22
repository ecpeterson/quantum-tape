"""All-level physical bank transfers at the Bell switches."""

import subprocess
import unittest
from pathlib import Path
from shutil import which
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(which("iverilog") and which("vvp"), "requires Icarus")
class TurnoutBankTests(unittest.TestCase):
    def test_state_and_queued_rows_through_both_switches(self):
        with TemporaryDirectory() as tmp:
            output = Path(tmp) / "switch"
            subprocess.run(
                [
                    "iverilog", "-g2012", "-DWALK_LAKE_TURNOUT",
                    "-s", "walk_lake_turnout_spatial_tb", "-o", output,
                    *[ROOT / "rtl" / f"walk_lake_{m}.sv"
                      for m in ("spatial", "lane", "fine_parallel", "upper")],
                    ROOT / "tests/walk_lake_turnout_spatial_tb.sv",
                ],
                check=True,
            )
            result = subprocess.run(["vvp", output], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("PASS 10 physical transfers", result.stdout)
