"""Exercise the voted physical Bell switch under stalls and storage upsets."""

import subprocess
import unittest
from pathlib import Path
from shutil import which
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(which("iverilog") and which("vvp"), "Icarus")
class TurnoutControlTests(unittest.TestCase):
    def test_physical_clock_and_interlocks(self):
        for nf in (8, 24):
            with self.subTest(nf=nf), TemporaryDirectory() as tmp:
                subprocess.run(
                    ["iverilog", "-g2012", "-s", "walk_lake_turnout_control_tb", "-o", "sim",
                     f"-Pwalk_lake_turnout_control_tb.NF={nf}",
                     ROOT / "rtl/walk_lake_control_vote.sv", ROOT / "rtl/walk_lake_turnout.sv",
                     ROOT / "tests/walk_lake_turnout_control_tb.sv"],
                    cwd=tmp, check=True,
                )
                output = subprocess.check_output(["vvp", "sim"], cwd=tmp, text=True)
                self.assertIn("PASS walking turnout control", output)
