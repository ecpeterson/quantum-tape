"""Tests with raw local IDs only. No simulator Tape or per-run geometry."""

from importlib.util import find_spec
from shutil import which
import unittest


@unittest.skipUnless(
    which("iverilog-vpi")
    and which("iverilog")
    and which("vvp")
    and find_spec("stim")
    and find_spec("numpy"),
    "Icarus VPI and walking dependencies",
)
class MachineTest(unittest.TestCase):
    def run_shot(self, meters, hits=(), limit=1, sim=None):
        from php.walk_address import compile_gate
        from php.walk_pair_grid import execute

        header = f"{compile_gate('CX', 0, 4).hex()} {limit} 1 {len(hits)}\n"
        text = header + "".join(f"{v:x}\n" for v in [*hits, *meters])
        return [
            line for line in execute(7, 56, 3, text, sim, machine=True) if line[:1] in "BJLCHIFXWD"
        ]

    def test_controller_selects_its_own_geometry(self):
        for j in (0, 1):
            lines = self.run_shot([1, 0] * 7 + [1, 0, j])
            codes = [int(s.split()[1]) for s in lines if s.startswith("I ")]
            self.assertEqual(codes[:8], [7, 14, 8, 14, 13, 14, 12, 14])
            self.assertEqual(codes[-5:], [9, 2, 7, 8, 5 + j])
            self.assertIn("F 000", lines)
            self.assertEqual(sum(line.startswith("L ") for line in lines), 37)
        lines = self.run_shot([0] * 15 + [4])
        self.assertIn("X 3920", lines)
        self.assertFalse(any(s.startswith("F ") for s in lines))
        self.assertEqual(sum(line.startswith("B ") for line in lines), 35)

    def test_retry_and_disallowed_future_input(self):
        lines = self.run_shot([0] * 15 + [4] + [0] * 17, limit=2)
        codes = [int(s.split()[1]) for s in lines if s.startswith("I ")]
        self.assertEqual(codes[68:70], [10, 2])
        self.assertEqual(codes[138:140], [9, 14])
        self.assertEqual(codes.count(2), 1)
        with self.assertRaisesRegex(ValueError, "machine error"):
            self.run_shot([0] * 17, [255 << 20 | 1])

    def test_wrap_and_time_truncation_and_raw_id_permutation(self):
        from php.walk_pair_grid import execute

        # Both sides of the INIT / NARROW cut, plus unsorted duplicate
        # reports from the other strip. INIT has 240 output ports.
        hits = [(2 << 20) + 1, 17, 27000 - 240 + 1, (1 << 20) + 113, 17]

        def decode(through, reports):
            stim = f"1 {through} 4 {len(reports)}\n0\n0\n0\n0\n" + "".join(
                f"{h:x}\n" for h in reports
            )
            return [s for s in execute(7, 56, 3, stim) if s.startswith("H ")]

        self.assertEqual(decode(0, hits), decode(65535, [hits[3]]))
        self.assertEqual(decode(65535, hits), decode(65535, [hits[3]]))
        self.assertEqual(decode(111, hits[1:]), decode(65535, [hits[3]]))
        self.assertEqual(len(decode(112, hits[1:])), 2)

    def test_new_suffix_cannot_change_early_taps(self):
        # FIX1 has more detectors than FIX0. Its last detector must stay
        # invisible until after S is installed.
        before = self.run_shot([0] * 16 + [1])
        after = self.run_shot([0] * 16 + [1], [(72 << 20) + 62331])

        def early(arr):
            return [
                s
                for s in arr
                if s.startswith(("J ", "C ")) or (s.startswith("B ") and "B 4144 " not in s)
            ]

        self.assertEqual(early(before), early(after))
        self.assertEqual(len([s for s in after if s.startswith("H ")]), 1)

    @unittest.skipUnless(which("verilator"), "second RTL simulator")
    def test_icarus_and_verilator_agree(self):
        # Known contested three-hit group in computer WAIT.
        hits = [(1 << 20) + i + 1 for i in (24977, 24980, 25216)]
        a = self.run_shot([0] * 17, hits, sim="iverilog")
        b = self.run_shot([0] * 17, hits, sim="verilator")
        self.assertEqual(a, b)
        self.assertIn("F 000", b)
