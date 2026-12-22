"""Serial CX through controller, independent strip arrival and site-level issue."""

import unittest
from importlib.util import find_spec
from pathlib import Path
from shutil import which
from tempfile import TemporaryDirectory

from php.walk_lake_program import Clifford, pack_sequence
from php.walk_lake_strip_grid import verify
from php.walk_lake_strips import Strips

HAVE = all(find_spec(m) for m in ("numpy", "stim", "pymatching"))


@unittest.skipUnless(
    HAVE and which("iverilog") and which("vvp"), "walking dependencies and Icarus"
)
class StripIntegration(unittest.TestCase):
    def test_adjacent_cx_full_bus(self):
        from php.walk_lake_rtl import RTLRun, compile_rtl

        strips = Strips()
        request = pack_sequence([Clifford((("CX", 3, 4),)).to_bytes()])
        with TemporaryDirectory() as tmp:
            exe = compile_rtl(protected=True, build=tmp, gates=True, strips=strips)
            path = Path(tmp) / "cx.log"
            sim = RTLRun(
                p=2e-6, seed=29, executable=exe, protected=True,
                strips=strips, gate_log=path,
            )
            result = sim.execute_sequence(request)
            self.assertTrue(result["released"])
            self.assertEqual(result["residual"], 0)
            run = sim.record()
            stats = verify(path, run, full=True)

        self.assertEqual((stats["joins"], stats["xx"]), (3, 2))
        self.assertEqual(stats["descriptors"], sim.ch.terminal_tick)
        words = 6 * sum(strips.lengths) * 2 * (sim.d + 1) ** 2
        self.assertEqual(stats["words"], words * sim.ch.terminal_tick)
        self.assertEqual(len(run["strips"]["arrivals"]), 2)
        for start, end, steps in run["strips"]["arrivals"]:
            self.assertEqual(end - start, max(strips.lengths) * (2 * sim.d + 2))
            # D arrives first and keeps extracting while V finishes moving.
            self.assertLess(steps[2], steps[3])
