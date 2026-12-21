"""Check bounded-capacity behavior with a short independently compiled ROM."""

import unittest
from importlib.util import find_spec
from pathlib import Path
from shutil import which
from tempfile import TemporaryDirectory
from unittest.mock import patch

HAVE = find_spec("stim") and find_spec("pymatching")
if HAVE:
    from php import walk_reconsider_rtl as compiler
    from php import walk_reconsider_stress as stress


@unittest.skipUnless(
    HAVE and which("c++") and which("iverilog") and which("vvp"),
    "requires walk extras, C++ and Icarus",
)
class StressTests(unittest.TestCase):
    def test_short_program_and_overflow(self):
        # INIT -> CX0 -> XC1, with the first d measured rows of SWAP1.
        # A small ROM keeps this independent from any files in build/.
        program = next(stress._program())[:3]
        with (
            TemporaryDirectory() as tmp,
            patch.object(compiler, "_keys", return_value=program),
            patch.object(stress, "_keys", return_value=program),
            patch.object(stress, "_program", return_value=[program, program]),
        ):
            root = Path(tmp)
            compiler.lower(root, d=5)
            compiler.emit(root)
            result = stress.verify(root)
        self.assertEqual(result["joins"], 3)
        for label in ("sparse", "dense"):
            self.assertEqual(result[label]["rows"], 3 * 84 + 5)
            self.assertEqual(result[label]["rotations"], 3)
            self.assertEqual(result[label]["capacity_faults"], 0)
            self.assertEqual(result[label]["max_closure"], 64)
        self.assertGreater(result["dense"]["six_solver_calls"], 0)
        self.assertGreater(result["dense"]["native_port_truncations"], 0)
        self.assertGreater(result["dense"]["hits"], result["sparse"]["hits"])
        for label in ("overflow_roots", "overflow_neighborhood"):
            self.assertEqual(result[label]["capacity_faults"], 1)
            self.assertEqual(result[label]["max_closure"], 64)
