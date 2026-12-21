"""Drive physical check-center panels independently of the renderer and cosim."""

import subprocess
import unittest
from importlib.util import find_spec
from pathlib import Path
from random import Random
from shutil import which
from tempfile import TemporaryDirectory

RTL = Path(__file__).resolve().parents[1] / "rtl/walk_lake_pins.sv"
HAVE = all(find_spec(name) for name in ("stim", "numpy", "pymatching"))


def vectors(d):
    from php.walk_circuit import _position, checks
    from php.walk_lake_channel import site

    p = d + 1
    m = 28 * p**2
    rng = Random(127 + d)
    # Both horizontal wraps, the vertical handoff W5–D5 and independent
    # operations on the factory and computer in the same comparison.
    joints = (
        (6, 0, 0),
        (12, 19, 1),
        (15, 16, 0),
        (20, 14, 0),
        (22, 23, 0),
        (4, 11, 1),
        (17, 24, 1),
        (1, 2, 0),
    )
    prep = ((0, 0, 0), (27, 0, 1), (12, 0, 2), (16, 0, 3))
    read = ((0, 0, 1), (27, 0, 0), (12, 0, 0), (16, 0, 1))
    shapes = {
        (d, d): checks(d),
        (d, 2 * d + 1): checks(d, width=2 * d + 1),
        (2 * d + 1, d): checks(2 * d + 1, width=d),
    }

    def pin(origin, q, row):
        # Physical old and translated centers have the gait's parity.
        # The two planes share the panel's wiring in alternating gaits.
        x, y = origin(q)
        col, i = divmod(x // 2, p)
        dr, j = divmod(y // 2, p)
        return ((7 * (row + dr) + col) * p + i) * p + j

    def output(q, t):
        slot, s, u, v = q
        r, c = divmod(slot, 7)
        bank = 7 * r + (c + t // (2 * p)) % 7
        return 1 << (((2 * bank + s) * d + u - 1) * (p // 2) + v)

    t = 6 * (2 * p) - 2
    carry = 0

    def row(remaining, kind, ops, pattern="noise", walk=True):
        nonlocal t, carry
        word = sum(
            (a + (b << 5) + (s << 10)) << (12 * k) for k, (a, b, s) in enumerate(ops)
        )
        contacts = ops if walk and kind == 1 and remaining > 328 else ()
        targets = {a: basis for a, _, basis in ops} if walk else {}
        pairs = {a: (b, s) for a, b, s in contacts}
        peers = {b for _, b, _ in contacts}
        pins, expected, carry = 0, carry, 0
        pending = False
        for a in range(28):
            if a in peers:
                continue
            b, axis = pairs.get(a, (None, None))
            h = 2 * d + 1 if axis == 1 else d
            w = 2 * d + 1 if axis == 0 else d
            r, c = divmod(a, 7)
            old = _position(h, w, t, 14 * p, 2 * p * c)
            new = _position(h, w, t + 1, 14 * p, 2 * p * c)
            for xy in shapes[h, w]:
                q = site(d, a, b, xy[0] // 2, xy[1] // 2)
                i, s, u, _ = q
                seam = u == d
                if pattern == "noise":
                    f, g = rng.getrandbits(1), rng.getrandbits(1)
                elif pattern == "all":
                    f = g = True
                elif pattern == "silent":
                    continue
                else:
                    if not seam:
                        continue
                    near = xy[axis] == 2 * d
                    f = pattern in ("both", "near" if near else "far")
                    g = pattern in ("both_new", "near_new" if near else "far_new")
                if f:
                    pins |= 1 << pin(old, xy, r)
                    born = kind == 0 and remaining == 328 and targets.get(i) == 1 - s
                    if not born and not (seam and remaining == 656):
                        expected ^= output(q, t)
                if g:
                    pins |= 1 << (m + pin(new, xy, r))
                    if seam and remaining == 329:
                        continue
                    if kind == 2 and remaining == 329 and i in targets:
                        if s == targets[i]:
                            expected ^= output(q, t)
                    else:
                        carry ^= output(q, t + 1)
                        # Pending is conservative even when seam halves cancel.
                        pending = True
        data = (
            (int(walk), 1),
            (t, 32),
            (remaining, 10),
            (kind, 2),
            (len(ops), 4),
            (word, 96),
            (pins, 2 * m),
            (expected, 28 * d * p),
            (int(pending), 1),
        )
        packed = 0
        for value, width in data:
            assert 0 <= value < 1 << width
            packed = (packed << width) | value
        t += 1
        return packed

    # All sub-pitch phases and both sides of a bank wrap, two independent
    # halves at each seam, and cancellation within and across time slices.
    patterns = (
        "near",
        "near",
        "far",
        "both",
        "near_new",
        "far",
        "both_new",
        "silent",
        "far_new",
        "silent",
    )
    for k in range(2 * p + 6):
        yield row(656 - k, 1, joints, patterns[k] if k < len(patterns) else "noise")
    yield row(330, 1, joints)
    yield row(329, 1, joints, "near_new")
    yield row(328, 1, joints, "silent")
    yield row(327, 1, joints)
    yield row(326, 1, joints, "silent")
    yield row(328, 0, prep, "all")
    yield row(327, 0, prep)
    yield row(328, 0, prep, walk=False)
    yield row(330, 2, read)
    yield row(329, 2, read)
    yield row(328, 2, read, "silent")
    yield row(329, 2, read, walk=False)
    yield row(328, 2, read, "silent")
    # Retirement just as F0 crosses from physical panel 6 to 0. The
    # translated contribution must come back to 6, only for this read.
    t = 2 * (14 * p) - 2
    yield row(330, 2, read)
    yield row(329, 2, read)
    yield row(328, 2, read, "silent")


BENCH = """
module bench #(parameter integer D=7, ROWS=1, M=28*(D+1)*(D+1), K=28*D*(D+1));
    reg clk=0,rst=1,accept=0,walk;
    reg [31:0] now;
    reg [9:0] remaining;
    reg [1:0] kind;
    reg [3:0] count;
    reg [95:0] ops;
    reg [2*M-1:0] pins;
    wire [K-1:0] hits;
    wire pending;
    walk_lake_pins #(.D(D)) dut(.*);

    reg [K-1:0] expected;
    reg prior=0, next_pending;
    reg [1+32+10+2+4+96+2*M+K+1-1:0] vectors [0:ROWS-1];
    integer k,j;
    task pulse;
        begin #1 clk=1; #1 clk=0; #1; end
    endtask
    initial begin
        $readmemh("vectors", vectors);
        pulse();
        rst=0;
        for(k=0;k<ROWS;k=k+1) begin
            {walk,now,remaining,kind,count,ops,pins,expected,next_pending}=vectors[k];
            accept=0;
            pulse();
            if(pending!==prior) $fatal(1,"pending changed during stall, row %0d",k);
            accept=1;
            #1;
            if(hits!==expected) begin
                for(j=0;j<K;j=j+1) if(hits[j]!==expected[j])
                    $fatal(1,"row %0d t=%0d remaining=%0d bit %0d got %b expected %b",
                           k,now,remaining,j,hits[j],expected[j]);
            end
            pulse();
            if(pending!==next_pending) $fatal(1,"wrong pending, row %0d",k);
            prior=next_pending;
        end
        $display("checked %0d comparisons",ROWS);
    end
endmodule
"""


@unittest.skipUnless(
    HAVE and which("iverilog") and which("vvp"), "walk extras and Icarus"
)
class PhysicalPinTests(unittest.TestCase):
    def test_physical_centers(self):
        for d in (7, 9, 17):
            with self.subTest(d=d), TemporaryDirectory() as tmp:
                rows = list(vectors(d))
                Path(tmp, "vectors").write_text("".join(f"{word:x}\n" for word in rows))
                Path(tmp, "bench.sv").write_text(BENCH)
                subprocess.run(
                    [
                        "iverilog",
                        "-g2012",
                        "-Wall",
                        "-s",
                        "bench",
                        f"-Pbench.D={d}",
                        f"-Pbench.ROWS={len(rows)}",
                        "-o",
                        "sim",
                        RTL,
                        "bench.sv",
                    ],
                    cwd=tmp,
                    check=True,
                )
                run = subprocess.run(
                    ["vvp", "sim"],
                    check=False,
                    cwd=tmp,
                    text=True,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                )
                self.assertEqual(run.returncode, 0, run.stdout)
                self.assertIn(f"checked {len(rows)} comparisons", run.stdout)
