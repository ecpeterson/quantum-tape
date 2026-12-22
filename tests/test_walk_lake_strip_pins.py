"""Independent physical and virtual parity wiring on unequal strips."""

import subprocess
import unittest
from importlib.util import find_spec
from pathlib import Path
from random import Random
from shutil import which
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from php.walk_lake_strips import Motion, Strips

RTL = Path(__file__).resolve().parents[1] / "rtl/walk_lake_strip_pins.sv"
HAVE = all(find_spec(name) for name in ("stim", "numpy", "pymatching"))


class PlacementTests(unittest.TestCase):
    @unittest.skipUnless(HAVE, "walking dependencies")
    def test_long_worker_keeps_w6_w0_contiguous(self):
        from php.walk_lake_pins import PinStream

        motion = Motion(Strips((8, 13, 9, 10)), 7)
        stream = PinStream(SimpleNamespace(motion=motion, cal=SimpleNamespace(d=7), pending=()))
        ops = [("join", "X", "F0", "W0")]
        for n, mask in motion.plan(ops):
            motion.advance(motion.t, n, mask)
        t = motion.t
        motion.advance(t, 328, motion.enter(ops))
        # F0's lower half and the far half of a W6-W0 rectangle both
        # refer to W0, at panel 1 after wrapping through panel 12.
        for half in (0, 1):
            expected = half * stream.width + 9 * 64 + 2 * 8 + 3
            for slot, x, y in (("W0", 2, 3), ("F0", 2, 11), ("W6", 10, 3)):
                self.assertEqual(stream.address(t, slot, half, x, y), expected)

    @unittest.skipUnless(HAVE, "walking dependencies")
    def test_south_half_of_a_parked_xx_and_moving_wrap(self):
        from php.walk_lake_pins import PinStream

        d, p = 7, 8
        motion = Motion(Strips(), d)
        stream = PinStream(SimpleNamespace(motion=motion, cal=SimpleNamespace(d=d), pending=()))
        self.assertEqual(stream.width, 34 * p * p)
        # F4-W4 arrive at bank 1, having walked five and four pitches.
        ops = [("join", "X", "F4", "W4")]
        for n, mask in motion.plan(ops):
            motion.advance(motion.t, n, mask)
        t = motion.t
        motion.advance(t, 328, motion.enter(ops))
        for half in (0, 1):
            pin = stream.address(t + 17, "F4", half, 2, p + 3)
            self.assertEqual(pin, half * stream.width + (9 * p + 2) * p + 3)
            self.assertEqual(pin, stream.address(t + 17, "W4", half, 2, 3))
        # V0 wraps at the end of its tenth physical panel.
        self.assertEqual(stream.address(t - 1, "V0", 0, 0, p - 1), stream.width - 1)
        self.assertEqual(stream.address(t - 1, "V0", 1, 0, 0), stream.width + 24 * p * p)
        # A stationary report is placed at its cut even after motion resumes.
        motion.advance(motion.t, 32, 15)
        stream.channel.geo = SimpleNamespace(life=[SimpleNamespace(slot="W4")])
        shot = dict(t=t, i=0, raw_checks=[(4, 6)], correct_checks=[])
        stream.capture(t, "W4", [(2, 3)], [])
        self.assertEqual(stream.detach_reader(shot), [1, (9 * p + 2) * p + 3])
        self.assertEqual(stream.take(), (0, []))


def vectors(d, lengths):
    """Map every physical column separately, including noise beyond slot 6."""
    p = d + 1
    m, v = sum(lengths) * p * p, 28 * p * p
    rng = Random(17 + d)

    def expected(data, t, offsets):
        out, base = 0, 0
        for i, size in enumerate(lengths):
            for x in range(size * p):
                local = (x - offsets[i] // 2) % (size * p)
                first = p if i == 1 and size > 7 else 0
                if first <= local < first + 7 * p:
                    col = 7 * p * i + (local + t // 2) % (7 * p)
                    out |= ((data >> ((base + x) * p)) & ((1 << p) - 1)) << (col * p)
            base += size * p
        return out

    cut = None
    for t in range(2 * 7 * p + 17):
        # Last moving half-step wraps on both physical and virtual buses.
        walk = 15 if t == 14 * p - 1 else rng.randrange(16)
        offsets = [
            (2 * n * p - 1 if t == 14 * p - 1 else
             rng.randrange(n * p) * 2 + ((walk >> i) & t & 1))
            for i, n in enumerate(lengths)
        ]
        after = [x + (walk >> i & 1) for i, x in enumerate(offsets)]
        old = rng.getrandbits(m) if t % 4 != 0 else 0
        new = rng.getrandbits(m) if t % 3 != 0 else 0
        mapped = expected(old, t, offsets) | (expected(new, t + 1, after) << v)
        ready, valid = t % 20 in range(2, 9) or t % 20 == 10, t % 20 in (8, 10)
        late = rng.getrandbits(m)
        if ready and cut is None:
            cut = t, offsets
        face = expected(late, *cut) if valid else 0
        if valid:
            cut = None
        pos = sum(x << (16 * i) for i, x in enumerate(offsets))
        bank, phase = divmod(t % (14 * p), 2 * p)
        word = 0
        for value, width in (
            (ready, 1), (valid, 1), (pos, 64), (walk, 4), (bank, 3),
            (phase, (2 * p - 1).bit_length()), (old | (new << m), 2 * m),
            (late, m), (mapped, 2 * v), (face, v),
        ):
            word = (word << width) | value
        yield word


BENCH = """
module bench #(parameter integer D=7,NF=8,NW=7,ND=9,NV=10,ROWS=1);
    localparam integer B=(D+1)*(D+1), V=28*B, M=(NF+NW+ND+NV)*B, G=$clog2(2*D+2);
    reg clk=0,rst=1,source_ready,source_valid;
    reg [63:0] position;
    reg [3:0] walk;
    reg [2:0] bank;
    reg [G-1:0] phase;
    reg [2*M-1:0] physical;
    reg [M-1:0] late;
    wire [2*V-1:0] mapped;
    wire [V-1:0] face;
    reg [2*V-1:0] expected;
    reg [V-1:0] expected_face;
    reg [2+64+4+3+G+3*M+3*V-1:0] vectors [0:ROWS-1];
    integer k;
    walk_lake_strip_pins #(.D(D),.NF(NF),.NW(NW),.ND(ND),.NV(NV)) dut(.*);
    initial begin
        $readmemh("vectors", vectors);
        #1 clk=1; #1 clk=0; rst=0;
        for(k=0;k<ROWS;k=k+1) begin
            {source_ready,source_valid,position,walk,bank,phase,
             physical,late,expected,expected_face}=vectors[k];
            #1;
            if(mapped!==expected) $fatal(1,"bad half-row at %0d",k);
            if(face!==expected_face) $fatal(1,"bad stationary face at %0d",k);
            clk=1; #1 clk=0;
        end
    end
endmodule
"""


@unittest.skipUnless(which("iverilog") and which("vvp"), "Icarus")
class StripPinTests(unittest.TestCase):
    def test_rebase(self):
        for d, lengths in [
            (3, (7, 7, 7, 7)), (7, (8, 7, 9, 10)),
            (7, (8, 13, 9, 10)), (9, (11, 8, 7, 9)),
        ]:
            with self.subTest(d=d), TemporaryDirectory() as tmp:
                words = list(vectors(d, lengths))
                Path(tmp, "vectors").write_text("".join(f"{w:x}\n" for w in words))
                Path(tmp, "bench.sv").write_text(BENCH)
                params = dict(zip(("NF", "NW", "ND", "NV"), lengths), D=d, ROWS=len(words))
                subprocess.run(
                    ["iverilog", "-g2012", "-s", "bench", "-o", "sim",
                     *(f"-Pbench.{k}={v}" for k, v in params.items()), RTL, "bench.sv"],
                    cwd=tmp, check=True,
                )
                subprocess.run(["vvp", "sim"], cwd=tmp, check=True)
