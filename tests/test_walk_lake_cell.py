"""Check a compact Lake cell against a one-hot age-plane update."""

import subprocess
import unittest
from pathlib import Path
from random import Random
from shutil import which
from tempfile import TemporaryDirectory

CELL = Path(__file__).resolve().parents[1] / "rtl/walk_lake_cell.sv"


def reference(timer, fields, ordinary, fresh, from_east, from_north):
    # Work on sets of occupied age planes. Keep the lowest set bit on a tie.
    def first(bits):
        return bits & -bits

    top = 1 << (timer - 1)
    here, west, south, east, north = [
        [0 if not age else 1 << (age - 1) for age in cell] for cell in fields
    ]
    promote = bool(ordinary and timer > 1 and here[0] & top)
    x = west[1] | west[2]
    y = south[1] | south[3]
    left = down = False
    arriving = []
    if here[0] and not promote:
        if first(x | y) & x:
            left = True
        elif y:
            down = True
        else:
            arriving.append(here[0])
    if from_east:
        arriving.append(east[0])
    if from_north:
        arriving.append(north[0])

    def age(bits):
        return (bits << 1) & (2 * top - 1) if ordinary and timer > 1 else bits

    choices = [age(bits) for bits in arriving]
    if ordinary and fresh:
        choices.append(1)
    charge = min(choices) if len(choices) % 2 else 0
    result = [charge.bit_length()]
    protect = here[1] and (west[1] or south[1])
    for k, (u, v) in enumerate(((west, south), (west, north), (east, south)), 1):
        signals = charge
        if ordinary:
            signals |= age(here[0] | u[k] | v[k])
        if protect or u[k] or v[k]:
            signals |= age(here[k] if timer == 1 else here[k] & ~top)
        result.append(first(signals).bit_length())
    return result, promote, down, left


def vectors(timer, count):
    rng = Random(24680 + timer)
    width = timer.bit_length()

    def pack(cell):
        return sum(age << (i * width) for i, age in enumerate(cell))

    for i in range(count):
        # Bias toward absent, first and last to exercise expiry, ties, and
        # cases where the last timed message still has an erasure vote.
        def draw():
            return rng.choice((0, 0, 0, 1, timer, rng.randint(1, timer)))

        cells = [[draw() for _ in range(4)] for _ in range(5)]
        ordinary, fresh = bool(i & 1), bool(i & 2)

        def sending(near, bit):
            q = near[0]
            return bool(i & bit and q and not (timer > 1 and ordinary and q == timer))

        east, north = sending(cells[3], 4), sending(cells[4], 8)
        result, promote, down, left = reference(timer, cells, ordinary, fresh, east, north)
        word = 0
        for cell in cells + [result]:
            word = (word << (4 * width)) | pack(cell)
        for flag in (ordinary, fresh, east, north, promote, down, left):
            word = (word << 1) | flag
        yield f"{word:x}\n"


@unittest.skipUnless(which("iverilog") and which("vvp"), "requires Icarus Verilog")
class LakeCellTest(unittest.TestCase):
    def test_age_planes_and_routing(self):
        count = 2048
        for timer in (1, 2, 4, 8, 10, 16, 32, 64):
            with self.subTest(timer=timer), TemporaryDirectory() as tmp:
                Path(tmp, "data.hex").write_text("".join(vectors(timer, count)))
                Path(tmp, "bench.sv").write_text(
                    f"""
module bench;
    localparam integer T={timer}, B=4*$clog2(T+1), N={count};
    reg [6*B+7-1:0] data[0:N-1];
    reg [B-1:0] here, west, south, east, north, expected;
    reg ordinary, fresh, from_east, from_north;
    reg [2:0] flags;
    wire send_west, send_south, promote;
    wire [B-1:0] result;
    walk_lake_cell #(.T(T)) dut(.*);
    integer i;
    initial begin
        $readmemh("data.hex", data);
        for (i=0; i<N; i=i+1) begin
            {{here,west,south,east,north,expected,ordinary,fresh,from_east,from_north,flags}}=data[i];
            #1;
            if ({{result,promote,send_south,send_west}} !== {{expected,flags}})
                $fatal(1,"vector %0d, expected %h/%b, got %h/%b", i, expected, flags,
                       result, {{promote,send_south,send_west}});
        end
    end
endmodule
"""
                )
                subprocess.run(
                    ["iverilog", "-g2012", "-o", "bench", CELL, "bench.sv"], cwd=tmp, check=True
                )
                subprocess.run(["vvp", "bench"], cwd=tmp, check=True)
