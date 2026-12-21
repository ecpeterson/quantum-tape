"""The immutable geometry image and Icarus's flat memory transport."""

from importlib.util import find_spec
from pathlib import Path
from shutil import which
import subprocess
from tempfile import TemporaryDirectory
import unittest

WALK = find_spec("stim") and find_spec("numpy")
SIM = which("iverilog-vpi") and which("iverilog") and which("vvp")


@unittest.skipUnless(WALK, "requires walking circuit dependencies")
class ImageTests(unittest.TestCase):
    @staticmethod
    def fixture():
        from php.walk_pair_parts import Part
        from php.walk_stream_channels import Book
        from php.walk_stream_check import Edge

        return Part(
            "fixture",
            4,
            [(0, 1, 0), (1, 3, 2), (1, 3, 2), (3, 3, 2), (4, 1, 1)],
            ((3, 1),),
            ((2, 2),),
            [Edge((0, 1), 31), Edge((1,), 555), Edge((0, 1), 6)],
            Book(5, [((1,), 12), ((0, 1), 0), ((0, 1, 2, 4), 2), ((0, 1), 3)]),
        )

    def test_full_page_order_and_missing_times(self):
        from php.walk_pair_grid_image import compile_image

        p = self.fixture()
        with TemporaryDirectory() as tmp:
            dest = Path(tmp) / "geometry"
            compile_image(dest, [p])
            rom = dest.read_bytes()

        def word(i):
            return int.from_bytes(rom[16 * i : 16 * (i + 1)], "little")

        self.assertEqual(word(0), 0)
        base = word(1) & 0xFFFFFFFF
        self.assertEqual(word(1), base | 5 << 32 | 4 << 52 | 1 << 68 | 1 << 84 | 2 << 100)
        self.assertEqual([word(i) for i in range(2, 8)], [1, 2, 4, 4, 5, 6])
        self.assertEqual(word(base), 1 << 16 | 3 << 36 | 1 << 46)
        self.assertEqual(word(base + 12), 4 | 1 << 16 | 1 << 26 | 2 << 36 | 2 << 46)
        self.assertEqual(word(base + 3), word(base + 6))

        def page(i, lane):
            addr = word(base + 3 * i + 1) >> (lane * 32) & 0xFFFFFFFF
            length = word(base + 3 * i + 2) >> (lane * 16) & 65535
            return [word(addr + j) for j in range(length)]

        pair = 1 | 2 << 20 | 1 << 94
        four = 1 | 2 << 20 | 3 << 40 | 5 << 60 | 2 << 80 | 4 << 94
        self.assertEqual(page(1, 0), [pair, pair | 3 << 80, 2 | 12 << 80 | 1 << 94])
        self.assertEqual(page(4, 0), [four])
        self.assertEqual(page(0, 1), [pair, pair | 3 << 80, four])
        self.assertEqual(page(1, 1), page(1, 0) + [four])
        self.assertEqual(page(2, 2), [1, 2, 3, 5])
        self.assertEqual(page(3, 2), [4])
        self.assertEqual(page(1, 3), [1 | 31 << 20, 555 << 20, 1 | 6 << 20])

    @unittest.skipUnless(SIM, "requires Icarus and iverilog-vpi")
    def test_io_preserves_bit_order_and_detects_overflow(self):
        from php.walk_pair_grid_image import plugin

        vpi = plugin()
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            rom = root / "image"
            rom.write_bytes(bytes(range(32)))
            src = root / "read.sv"
            src.write_text(
                """module read_rom;
                   reg [31:0] address;
                   wire [127:0] q = $grid_read(address);
                   initial begin
                     address = 1; #1; $display("%h", q);
                     address = 0; #1; $display("%h", q);
                     if ($test$plusargs("bad")) begin address=2; #1; end
                     $finish(0);
                   end
                   endmodule
                """
            )
            exe = root / "read.vvp"
            subprocess.run(
                ["iverilog", "-g2012", "-L", vpi.parent, "-m", vpi.stem, "-o", exe, src],
                check=True,
            )
            cmd = ["vvp", exe, f"+GRID_ROM={rom}"]
            out = subprocess.run(cmd, check=True, capture_output=True, text=True)
            self.assertEqual(
                out.stdout.splitlines()[:2],
                [bytes(range(16, 32))[::-1].hex(), bytes(range(16))[::-1].hex()],
            )
            bad = subprocess.run(cmd + ["+bad"], capture_output=True, text=True)
            self.assertNotEqual(bad.returncode, 0)
            self.assertIn("outside the image", bad.stdout)
