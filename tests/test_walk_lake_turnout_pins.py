"""Check every decoder column through the two independent Bell exits."""

import subprocess
import unittest
from pathlib import Path
from random import Random
from shutil import which
from tempfile import TemporaryDirectory

RTL = Path(__file__).resolve().parents[1] / "rtl/walk_lake_turnout_pins.sv"


def vectors(d, nf, nd, split):
    """Choose physical center coordinates by absolute time and logical slot.

    Drive even the unused panels and vacancies with random bits. Holding
    a stale short-loop sample or leaking a vacant main column then has a
    visible consequence on either half of the bus.
    """
    rng = Random(42 + split)
    p = d + 1
    pitch = 2 * p
    m, v = (2 * nf + 2 + 2 * nd) * p * p, 28 * p * p
    starts = [split + (-j * pitch - split) % (n * pitch)
              for j, n in ((nf - 2, nf), (5, nd))]
    birth = split - 2 * pitch
    first = birth - pitch
    last = max(starts) + 2 * pitch
    bases = [0, nf, 2 * nf + 2, 2 * nf + 2 + nd]

    def expected(data, t, half=0):
        packed = 0
        for row, length in enumerate((nf, nf, nd, nd)):
            side = row // 2
            for slot in range(7):
                logical = length + slot - 7 if row == 1 and slot >= 5 else slot
                for x in range(p):
                    # At a switched cut each local check center is either
                    # behind the exit (loop) or beyond it (long lane).
                    u = 2 * x + t + half
                    if row in (1, 2) and slot == 5 and birth <= t and u < starts[side] + pitch:
                        col = (2 * nf + side) * p + u // 2 % p
                    else:
                        col = bases[row] * p + (logical * p + u // 2) % (length * p)
                    virtual = row * 7 * p + (slot * p + u // 2) % (7 * p)
                    packed |= (data >> (col * p) & ((1 << p) - 1)) << (virtual * p)
        return packed

    # One report lags both exits. The next one returns on its first
    # eligible edge. Other reports straddle ordinary pitch boundaries.
    cut = None
    for t in range(first, last):
        bank, phase = divmod(t % (7 * pitch), pitch)
        position = (t % (nf * pitch)) | ((t % (nd * pitch)) << 16)
        on_loop = sum(int(birth <= t < a + pitch) << i for i, a in enumerate(starts))
        exiting = sum(int(a <= t < a + pitch) << i for i, a in enumerate(starts))
        old = rng.getrandbits(m)
        new = rng.getrandbits(m)
        # The cut at birth is the first input on the loops. The preceding
        # expansion still belongs to the old, long-lane geometry.
        incoming = expected(old, t)
        outgoing = expected(new, t, 1)
        delivery = min(starts) + pitch // 2
        response = max(starts) + pitch + 1
        ready = t in (birth - 2, birth - 1, birth, split - 2, split, delivery, response, response + 1)
        valid = t in (birth, split, response, response + 1)
        if ready and cut is None:
            cut = t
        late = rng.getrandbits(m)
        face = expected(late, cut) if valid else 0
        if valid:
            cut = None
        word = 0
        for value, width in (
            (ready, 1), (valid, 1), (position, 32), (on_loop, 2), (exiting, 2),
            (bank, 3), (phase, (pitch - 1).bit_length()), (old | new << m, 2 * m),
            (late, m), (incoming | outgoing << v, 2 * v), (face, v),
        ):
            word = (word << width) | value
        yield word


BENCH = """
module bench #(parameter integer D=7,NF=8,ND=9,ROWS=1);
    localparam integer B=(D+1)*(D+1), V=28*B, M=(2*NF+2+2*ND)*B, G=$clog2(2*D+2);
    reg clk=0,rst=1,source_ready,source_valid;
    reg [31:0] position;
    reg [1:0] on_loop,exiting;
    reg [2:0] bank;
    reg [G-1:0] phase;
    reg [2*M-1:0] physical;
    reg [M-1:0] late;
    wire [2*V-1:0] mapped;
    wire [V-1:0] face;
    reg [2*V-1:0] expected;
    reg [V-1:0] expected_face;
    reg [2+32+4+3+G+3*M+3*V-1:0] vectors [0:ROWS-1];
    integer k;
    walk_lake_turnout_pins #(.D(D),.NF(NF),.ND(ND)) dut(.*);
    initial begin
        $readmemh("vectors", vectors);
        #1 clk=1; #1 clk=0; rst=0;
        for(k=0;k<ROWS;k=k+1) begin
            {source_ready,source_valid,position,on_loop,exiting,bank,phase,
             physical,late,expected,expected_face}=vectors[k];
            #1;
            if(mapped[0+:V]!==expected[0+:V]) $fatal(1,"bad contraction at %0d",k);
            if(mapped[V+:V]!==expected[V+:V]) $fatal(1,"bad expansion at %0d",k);
            if(face!==expected_face) $fatal(1,"bad delayed face at %0d",k);
            clk=1; #1 clk=0;
        end
    end
endmodule
"""


@unittest.skipUnless(which("iverilog") and which("vvp"), "Icarus")
class TurnoutPinTests(unittest.TestCase):
    def test_both_orders_and_simultaneous_exit(self):
        for d, nf, nd, split in (
            (3, 7, 7, 112),       # simultaneous
            (7, 8, 9, 200912),    # D5 first, continuous pass
            (7, 8, 9, 160),       # W5 first at the split
            (9, 11, 8, 744),      # non-power-of-two pitch
        ):
            with self.subTest(d=d, nf=nf, nd=nd, split=split), TemporaryDirectory() as tmp:
                words = list(vectors(d, nf, nd, split))
                Path(tmp, "vectors").write_text("".join(f"{w:x}\n" for w in words))
                Path(tmp, "bench.sv").write_text(BENCH)
                params = dict(D=d, NF=nf, ND=nd, ROWS=len(words))
                subprocess.run(
                    ["iverilog", "-g2012", "-s", "bench", "-o", "sim",
                     *(f"-Pbench.{k}={v}" for k, v in params.items()), RTL, "bench.sv"],
                    cwd=tmp, check=True,
                )
                subprocess.run(["vvp", "sim"], cwd=tmp, check=True)
