"""Queued comparisons on the four unequal forward bands at a Bell handoff."""

import subprocess
import unittest
from pathlib import Path
from shutil import which
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(which("iverilog") and which("vvp"), "requires Icarus")
class FlybyBankTests(unittest.TestCase):
    def test_forward_banks(self):
        for distance in (7, 9):
            with self.subTest(d=distance), TemporaryDirectory() as tmp:
                output = Path(tmp) / "forward"
                top = "walk_lake_flyby_spatial_tb"
                subprocess.run(
                    [
                        "iverilog", "-g2012", "-DWALK_LAKE_FLYBY", "-s", top,
                        f"-P{top}.D={distance}", "-o", output,
                        *[ROOT / "rtl" / f"walk_lake_{m}.sv"
                          for m in ("spatial", "lane", "fine_parallel", "upper")],
                        ROOT / "tests" / f"{top}.sv",
                    ],
                    check=True,
                )
                result = subprocess.run(["vvp", output], capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn(f"PASS moving pair distance {distance}", result.stdout)
