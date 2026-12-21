"""Exercise live resident controller upsets after a checked serial load."""

import subprocess
import unittest
from importlib.util import find_spec
from pathlib import Path
from shutil import which
from tempfile import TemporaryDirectory

from php.walk_lake_program import (
    Image,
    Measure,
    Readout,
    When,
    compile_h,
    pack_sequence,
)
from php.walk_pair_program import Program, fix, port, run, store

ROOT = Path(__file__).resolve().parents[1]
HAVE = all(find_spec(k) for k in ("stim", "numpy", "pymatching"))


@unittest.skipUnless(
    HAVE and which("iverilog") and which("vvp"), "requires walk extras and Icarus"
)
class ResidentControl(unittest.TestCase):
    def test_upsets_and_loss_of_quorum(self):
        from php.walk_lake_rom import write_rom

        # R2 is written in the first block, tested by the second and
        # reinitialized on retry. The first CHECK rejects. FIX negates ZZ.
        body = Program.compile(
            store(1, write=("r2", 1)),
            run(1, when="r2"),
            run(32),
            port(0, when="check_ok"),
            fix(when=True),
        )
        image = Image.bind(body, {1: ("SWAP", 2, 3)})
        wire = pack_sequence([image.to_bytes()])
        with TemporaryDirectory() as tmp:
            work = Path(tmp)
            write_rom(work / "walk_lake_layers.hex")
            (work / "job.bin").write_bytes(wire)
            adaptive = (
                Measure(3),
                Measure(4, "X", dest=1, when=0),
                When(2, "X", 0),
                Readout(),
            )
            (work / "adaptive.bin").write_bytes(
                pack_sequence(im.to_bytes() for im in adaptive)
            )
            (work / "measure.bin").write_bytes(
                pack_sequence([compile_h(4).to_bytes(), Readout(16).to_bytes()])
            )
            subprocess.run(
                [
                    "iverilog",
                    "-g2012",
                    "-DWALK_LAKE_PROTECTED",
                    "-DWALK_LAKE_SPATIAL",
                    "-DWALK_LAKE_PINS",
                    "-DWALK_LAKE_REPORTS",
                    "-s",
                    "walk_lake_protected_tb",
                    "-o",
                    "protected",
                    *sorted((ROOT / "rtl").glob("walk_lake*.sv")),
                    ROOT / "tests" / "walk_lake_protected_tb.sv",
                ],
                cwd=work,
                check=True,
            )
            test = subprocess.run(
                ["vvp", "protected"],
                cwd=work,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(test.returncode, 0, test.stdout + test.stderr)
            self.assertIn("resident control verified", test.stdout)
