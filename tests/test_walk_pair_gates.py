"""Compare every issued gate, layer boundary and readout ordinal with Stim."""

from importlib.util import find_spec
from pathlib import Path
from shutil import which
import subprocess
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(
    find_spec("stim") and find_spec("numpy") and which("iverilog") and which("vvp"),
    "walking circuit dependencies and Icarus Verilog",
)
class GateTests(unittest.TestCase):
    def test_transfer_guard(self):
        from php.walk_pair_gates import _handoff

        # The compiler checks both paths even when only one was sampled.
        occupied = {
            "PORT": (set(), {1}, [{1}]),
            "WAIT": (set(), {2}, [{2}]),
            "CX": (set(), {2}, [{2}]),
            "FIX0": ({1, 2}, set(), []),
            "FIX1": ({1, 2}, set(), []),
        }
        _handoff(occupied)
        occupied["WAIT"][2][0].add(1)
        with self.assertRaisesRegex(ValueError, "cross-ring collision"):
            _handoff(occupied)
        occupied["WAIT"][2][0].remove(1)
        occupied["FIX0"][0].remove(1)
        with self.assertRaisesRegex(ValueError, "unmatched dock"):
            _handoff(occupied)

    def test_physical_stream(self):
        from php.walk_pair_cover import NAMES
        from php.walk_pair_gates import OPS, SEED, _ticks, write
        from php.walk_pair_parities import _source

        with TemporaryDirectory() as directory:
            folder = Path(directory)
            stats = write(folder)
            self.assertLess(stats["programs"], len(stats["rounds"]) // 2)
            pointers = (folder / "gate_round.hex").read_text().split()
            self.assertEqual(pointers[1280:1392], pointers[1536:1648])  # FIX0 / FIX1
            exe = folder / "gates.vvp"
            subprocess.run(
                [
                    "iverilog", "-g2012", "-s", "walk_pair_gates_tb", "-o", exe,
                    ROOT / "rtl/walk_pair_gates.sv", ROOT / "tests/walk_pair_gates_tb.sv",
                ],
                check=True,
            )
            subprocess.run(["vvp", exe, f"+MICRO={folder}"], check=True)
            with (folder / "accepted.hex").open() as stream:
                for code, name in enumerate(NAMES, 1):
                    circuit = _source(code)[1].without_noise()
                    mpp = circuit[0].num_measurements if circuit[0].name == "MPP" else 0
                    absolute = 0
                    for tick, groups in enumerate(_ticks(name, circuit)):
                        dt, layer = divmod(tick, 6)
                        if not layer:
                            row = 0 if dt else mpp
                        if name == "T+Y" and not tick:
                            self.assertEqual(groups[-1], ("RT", ((SEED,),)))
                        for j, (op, sites) in enumerate(groups):
                            for k in range(0, max(1, len(sites)), 8):
                                bundle = sites[k:k + 8]
                                end = j == len(groups) - 1 and k + 8 >= len(sites)
                                count = len(bundle) if op in ("M", "MX") else 0
                                expected = (
                                    absolute << 247 | row << 237 | layer << 234
                                    | len(bundle) << 230 | count << 226
                                    | end << 225 | (end and layer == 5) << 224
                                )
                                for lane, pair in enumerate(bundle):
                                    value = OPS.index(op) << 24 | pair[0] << 12
                                    if len(pair) == 2:
                                        value |= pair[1]
                                    expected |= value << (28 * lane)
                                self.assertEqual(
                                    int(next(stream), 16), expected, (name, dt, layer, op, k)
                                )
                                row += count
                                absolute += count
                    self.assertEqual(
                        absolute,
                        sum(op.num_measurements for op in circuit if op.name in ("M", "MX")),
                    )
                self.assertIsNone(next(stream, None))
