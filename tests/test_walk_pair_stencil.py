"""Compare every d=7 decoder lookup to the independent full geometry image."""

from importlib.util import find_spec
from pathlib import Path
from shutil import which
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(
    find_spec("stim") and find_spec("numpy") and which("verilator"),
    "requires walking dependencies and Verilator",
)
class StencilTests(unittest.TestCase):
    def test_all_geometry_pages(self):
        from php.walk_pair_grid import compile_bench
        from php.walk_pair_grid_image import image, NAMES
        from php.walk_pair_micro import image as microcode

        binary = compile_bench(
            "verilator",
            7,
            "walk_pair_stencil_tb",
            [ROOT / "rtl/walk_pair_stencil.sv", ROOT / "tests/walk_pair_stencil_tb.sv"],
            [],
        )
        reference = image(7)
        result = subprocess.run(
            [*binary, f"+MICRO={microcode()}", f"+GRID_ROM={reference}"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stdout[-800:] + result.stderr[-500:])
        self.assertIn("Verified adaptive prefix and unavailable suffix", result.stdout)
        counts = next(line for line in result.stdout.splitlines() if line.startswith("Coverage "))
        rows, detectors, *pages = map(int, counts.split()[1:])
        # Each template has a header and a sentinel after its time ranges.
        # Each vertex has three directory words. Address zero is padding.
        self.assertEqual(len(pages), 4)
        words = 1 + 2 * len(NAMES) + rows + 3 * detectors + sum(pages)
        self.assertEqual(words * 16, reference.stat().st_size)


if __name__ == "__main__":
    unittest.main()
