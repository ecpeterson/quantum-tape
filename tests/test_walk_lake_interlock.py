"""Falsify early sampling and feedback through the loss-of-quorum interlock."""

import subprocess
import unittest
from importlib.util import find_spec
from pathlib import Path
from shutil import which
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
HAVE = all(find_spec(k) for k in ("numpy", "stim", "pymatching"))


def simulate(path, top, *flags):
    subprocess.run(
        [
            "iverilog",
            "-g2012",
            *flags,
            "-s", top,
            "-o", "sim.vvp",
            *sorted((ROOT / "rtl").glob("walk_lake*.sv")),
            ROOT / "tests" / f"{top}.sv",
        ],
        cwd=path,
        check=True,
    )
    return subprocess.check_output(
        ["vvp", "-N", "sim.vvp"], cwd=path, text=True, timeout=90
    )


@unittest.skipUnless(which("iverilog") and which("vvp"), "Icarus")
class InterlockTests(unittest.TestCase):
    def test_raw_on_acquisition_only(self):
        with TemporaryDirectory() as tmp:
            self.assertIn(
                "PASS acquisition", simulate(tmp, "walk_lake_samples_tb")
            )

    @unittest.skipUnless(HAVE, "walking dependencies")
    def test_loss_of_quorum(self):
        from php.walk_lake_rom import write_rom
        from php.walk_lake_station_gates import write_rom as station

        with TemporaryDirectory() as tmp:
            write_rom(Path(tmp) / "walk_lake_layers.hex")
            station(Path(tmp) / "walk_lake_station.hex", 7)
            for full in (False, True):
                with self.subTest(full=full):
                    result = simulate(
                        tmp,
                        "walk_lake_interlock_tb",
                        "-DWALK_LAKE_PROTECTED",
                        "-DWALK_LAKE_PINS",
                        "-DWALK_LAKE_SPATIAL",
                        *([] if full else ["-DWALK_LAKE_DESCRIPTOR_ONLY"]),
                    )
                    self.assertIn("PASS immediate and sticky interlock", result)
