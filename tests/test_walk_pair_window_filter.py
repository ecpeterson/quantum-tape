"""Window retention, XOR parity and group ownership across sectors."""

from pathlib import Path
from shutil import which
import subprocess
from tempfile import TemporaryDirectory
import unittest


@unittest.skipUnless(which("iverilog") and which("vvp"), "requires Icarus")
class WindowFilterTests(unittest.TestCase):
    def test_overlapping_sweeps(self):
        root = Path(__file__).resolve().parents[1]
        with TemporaryDirectory() as folder:
            path = Path(folder) / "window_filter.vvp"
            subprocess.run(
                [
                    "iverilog",
                    "-g2012",
                    "-s",
                    "walk_pair_window_filter_tb",
                    "-o",
                    path,
                    root / "rtl/walk_pair_filter.sv",
                    root / "rtl/walk_pair_grid_filter.sv",
                    root / "rtl/walk_pair_window_filter.sv",
                    root / "tests/walk_pair_window_filter_tb.sv",
                ],
                check=True,
            )
            subprocess.run(["vvp", path], check=True)
