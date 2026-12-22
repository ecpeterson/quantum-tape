"""Check the installed layer ROM against the fixed physical bridges."""

import subprocess
import unittest
from collections import Counter
from functools import cache
from importlib.util import find_spec
from itertools import product, zip_longest
from pathlib import Path
from shutil import which
from tempfile import TemporaryDirectory

from php.walk_lake_strips import Motion, Strips

RTL = Path(__file__).resolve().parents[1] / "rtl"
HAVE = all(find_spec(name) for name in ("numpy", "stim", "pymatching"))
LAYOUTS = (
    (7, (8, 7, 9, 10)),
    (7, (7, 7, 7, 7)),
    (7, (8, 13, 9, 10)),   # W6-W0 stays contiguous even on the longest ring
    (9, (11, 7, 13, 8)),  # non-power-of-two pitch, middle strip the longest
)
SLOTS = tuple(f"{r}{j}" for r in "FWDV" for j in range(7))


@cache
def groups():
    """A superset of actual programs, including every PORT × linear route.

    Combine like kinds at the same index. The conditional read/reset
    fusions only change tails without any further contact in that lane.
    """
    from php.walk_lake_rom import DATA, FACTORY, _rows

    def joins(row):
        if (row >> 3) & 3 != 1:
            return ()
        return tuple((row >> (5 + 12 * k)) & 4095 for k in range(row & 7))

    rom = {name: [joins(r) for r in _rows(name)] for name in FACTORY + DATA}
    result = {}
    for factory, data in product(FACTORY, DATA):
        for a, b in zip_longest(rom[factory], rom[data], fillvalue=()):
            if not (a or b):
                continue
            codes = a + b
            ops = tuple(
                ("join", "ZX"[op >> 10], SLOTS[op & 31], SLOTS[(op >> 5) & 31])
                for op in codes
            )
            result[ops] = sum(op << (12 * j) for j, op in enumerate(codes))
    return result


# H4 is a standalone operation. It cannot run under the PORT factory
# instruction, since both would claim D5 at the same instant.
COLLISION = (
    ("join", "Z", "W6", "W0"),
    ("join", "X", "W5", "D5"),
    ("join", "Z", "D4", "D5"),
)


class StripPlacementTests(unittest.TestCase):
    def test_geometry_and_counter_bounds(self):
        for lengths in ((6, 7, 9, 10), (8, 6, 9, 10), (8, 7, 9), (8, 7, 9.0, 10)):
            with self.subTest(lengths=lengths), self.assertRaises(ValueError):
                Strips(lengths)
        self.assertEqual(Motion(Strips((63, 7, 9, 10)), 7).reserve, 1008)
        with self.assertRaises(ValueError):
            Motion(Strips((64, 7, 9, 10)), 7)

    def test_rejects_aliases_extra_panels_and_skipped_reservations(self):
        layout = Strips()
        for a, b, basis in (
            ("F6", "F0", "Z"), ("F6", "F7", "Z"), ("F00", "F1", "Z"),
            ("D01", "V0", "X"), ("D3", "V4", "X"), ("D3", "D4", "X"),
            ("F0", "V1", "Z"),
        ):
            with self.subTest(a=a, b=b), self.assertRaises(ValueError):
                layout.targets([("join", basis, a, b)])
        with self.assertRaises(ValueError):
            layout.targets([("join", "X", "F1", "W1"), ("join", "X", "F4", "W4")])
        with self.assertRaises(ValueError):
            Strips((8, 13, 9, 10)).targets([("join", "Z", "W0", "W1")])
        m = Motion(layout, 7)
        pair = [("join", "X", "W5", "D5")]
        with self.assertRaises(ValueError):
            m.enter(pair)
        # W5 and D5 already occupy bank 5, but the controller still owes
        # a complete reservation once alignment has been requested.
        plan = m.plan(pair)
        n, mask = next(plan)
        with self.assertRaises(ValueError):
            m.enter(pair)
        m.advance(m.t, n, mask)
        for n, mask in plan:
            m.advance(m.t, n, mask)
        with self.assertRaises(ValueError):
            m.enter([("join", "X", "F1", "W1")])

    @unittest.skipUnless(HAVE, "walking dependencies")
    def test_every_simultaneous_group(self):
        for d, lengths in LAYOUTS:
            layout = Strips(lengths)
            self.assertIn(COLLISION, groups())
            with self.assertRaises(ValueError):
                layout.targets(COLLISION)
            seen, used = Counter(), set()
            for ops in groups():
                if ops == COLLISION:
                    continue
                targets = layout.targets(ops)
                seen[sum(op[1] == "X" for op in ops)] += 1
                for _, basis, a, b in ops:
                    r, j = divmod(SLOTS.index(a), 7)
                    s, k = divmod(SLOTS.index(b), 7)
                    if r == 1 and j == 0:
                        j = 7
                    if s == 1 and k == 0:
                        k = 7
                    if basis == "Z":
                        self.assertEqual((s, k % lengths[s]), (r, (j + 1) % lengths[r]))
                    else:
                        x, y = (targets[r] + j) % lengths[r], (targets[s] + k) % lengths[s]
                        self.assertEqual(s, r + 1)
                        self.assertEqual(x, y)
                        used.add((r, x))
            self.assertEqual(seen, {0: 40, 1: 52, 2: 32, 3: 1})
            self.assertEqual(used, {(0, 1), (1, 5), (1, 3), (2, 0), (2, 1), (2, 2)})


def vectors(d, lengths):
    """Run every group back-to-back, preserving actual accumulated travel."""
    motion = Motion(Strips(lengths), d)
    pitch = 2 * (d + 1)

    def vector(t, walk, delta, layer=0):
        pos = sum(
            (motion.position(t, r) % (length * pitch)) << (16 * r)
            for r, length in enumerate(lengths)
        )
        return (layer << 76) | (delta << 68) | (walk << 64) | pos

    def span(n, walk):
        start = t = motion.t
        motion.advance(t, n, walk)
        while t < start + n:
            # Include individual acquisition edges and the largest legal
            # compressed width. A stop cannot be skipped by either path.
            step = min(start + n - t, 1 if t == start else pitch)
            yield vector(t, walk, step)
            t += step

    for ops, word in groups().items():
        if ops == COLLISION:
            continue
        payload = (len(ops) << 96) | word
        if any(op[1] == "X" for op in ops):
            yield vector(motion.t, 15, 0, (3 << 100) | payload)
            for n, mask in motion.plan(ops):
                yield from span(n, mask)
        mask = motion.enter(ops)
        yield vector(motion.t, mask, 0, (5 << 100) | payload)
        yield from span(328, mask)
        yield from span(328, 15)


BENCH = """
module bench #(parameter integer D=7,NF=8,NW=7,ND=9,NV=10,ROWS=1);
    localparam integer G=$clog2(2*D+2);
    reg clk=0,rst=1;
    reg [102:0] layer=0;
    reg [7:0] n=0;
    reg [3:0] expected_walk;
    reg [63:0] expected_pos;
    reg [178:0] vectors [0:ROWS-1];
    wire [3:0] walk;
    wire [63:0] position;
    wire [G:0] limit;
    wire fault;
    integer k;
    walk_lake_strip_motion #(.D(D),.NF(NF),.NW(NW),.ND(ND),.NV(NV)) dut(
        .step(n!=0),.delta(n[G:0]),.excluded(3'b000),.layers({3{layer}}),.*
    );
    initial begin
        $readmemh("vectors", vectors);
        #1 clk=1; #1 clk=0; rst=0;
        for(k=0;k<ROWS;k=k+1) begin
            {layer,n,expected_walk,expected_pos}=vectors[k];
            #1;
            if(fault!==0 || position!==expected_pos || walk!==expected_walk || n>limit)
                $fatal(1,"bad motion at vector %0d",k);
            clk=1; #1 clk=0;
        end
        // An XX without prior alignment is illegal even if already in place.
        rst=1; #1 clk=1; #1 clk=0; rst=0;
        layer={3'b101,4'd1,84'd0,2'd1,5'd19,5'd12}; n=0;
        #1 clk=1; #1 clk=0;
        if(fault!==1) $fatal(1,"unreserved W5-D5 accepted");
    end
endmodule
"""


@unittest.skipUnless(HAVE and which("iverilog") and which("vvp"), "walking dependencies and Icarus")
class StripMotionTests(unittest.TestCase):
    def test_rom_motion(self):
        for d, lengths in LAYOUTS:
            with self.subTest(d=d, lengths=lengths), TemporaryDirectory() as tmp:
                words = list(vectors(d, lengths))
                Path(tmp, "vectors").write_text("".join(f"{w:x}\n" for w in words))
                Path(tmp, "bench.sv").write_text(BENCH)
                params = dict(zip(("NF", "NW", "ND", "NV"), lengths), D=d, ROWS=len(words))
                subprocess.run(
                    ["iverilog", "-g2012", "-s", "bench", "-o", "sim",
                     *(f"-Pbench.{k}={v}" for k, v in params.items()),
                     RTL / "walk_lake_control_vote.sv", RTL / "walk_lake_strip_motion.sv",
                     "bench.sv"],
                    cwd=tmp, check=True,
                )
                subprocess.run(["vvp", "sim"], cwd=tmp, check=True)
