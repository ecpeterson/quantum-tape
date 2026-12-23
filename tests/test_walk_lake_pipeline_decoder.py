"""Physical D4 seam, independently clocked F0 and scratch lifetime transfer."""

import subprocess
import unittest
from pathlib import Path
from shutil import which
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(which("iverilog") and which("vvp"), "requires Icarus")
class PipelineDecoderTests(unittest.TestCase):
    def test_d4_pins_and_renewal(self):
        with TemporaryDirectory() as tmp:
            output = Path(tmp) / "decoder"
            top = "walk_lake_pipeline_decoder_tb"
            rtl = ROOT / "rtl"
            subprocess.run(
                [
                    "iverilog", "-g2012", "-I", rtl, "-DWALK_LAKE_FLYBY",
                    "-DWALK_LAKE_PIPELINE", "-s", top, "-o", output,
                    *sorted(rtl.glob("walk_lake*.sv")),
                    ROOT / "tests" / f"{top}.sv",
                ],
                check=True,
            )
            result = subprocess.run(["vvp", output], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("PASS D4 seam, delayed split, renewal and F0", result.stdout)
