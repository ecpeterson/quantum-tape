"""Clock and state equivalence for the lab-frame two-tick filter."""

import subprocess
import unittest
from importlib.util import find_spec
from pathlib import Path
from random import Random
from shutil import which
from tempfile import TemporaryDirectory

HAVE = find_spec("numpy")
if HAVE:
    from php.walk_hierarchy import Filter, levels
    from php.walk_hierarchy_front import cycles, emit


def vectors(d):
    p, h = 2 * d + 2, (d + 1) // 2
    size = p * h
    sites = levels(d)[0].sites
    n = len(sites)
    rng = Random(d)
    ref = Filter(d, "walk", 1)

    def plane(t, bits):
        return sum(
            bit << (y * p + (2 * (d - x) + t) % p) for (x, y), bit in zip(sites, bits, strict=True)
        )

    def state(t, bits):
        return plane(t, bits[:n]) | (plane(t, bits[n:]) << size)

    for t in range(6 * p):
        prob = [0, 0.06, 0.16, 0.4, 0.85, 0][t // p]
        hits = [int(rng.random() < prob) for _ in sites]
        output, cut = ref.push(t, hits)
        promotions = plane(t, [output.get(q, 0) for q in sites])
        # Drive unused electrical inputs high as a check of the phase masks.
        raw = plane(t, hits) | (((1 << size) - 1) ^ plane(t, [1] * n))
        word = (raw << size) | promotions
        word = (word << 1) | cut
        word = (word << (2 * size)) | state(t + 1, ref.q)
        word = (word << (2 * size)) | state(t + 1, ref.rim)
        yield f"{word:x}\n"


def bench(d):
    n = (2 * d + 2) * ((d + 1) // 2)
    return f"""
module bench;
    localparam integer N={n}, C={cycles(d)}, NT={6 * (2 * d + 2)};
    reg clk=0, rst=1, start=0;
    reg [N-1:0] hits;
    wire [N-1:0] promotions;
    wire cut, busy, valid;
    reg [6*N:0] records[0:NT-1];
    reg [N-1:0] out;
    reg flip;
    reg [2*N-1:0] pending, marks;
    walk_hierarchy_front dut(.*);
    task tick;
        begin #1; clk=1; #1; clk=0; #1; end
    endtask
    integer t, i;
    initial begin
        $readmemh("records.hex",records);
        tick(); rst=0;
        for (t=0; t<NT; t=t+1) begin
            {{hits,out,flip,pending,marks}}=records[t];
            if (t%7==0) begin
                tick();
                if ({{busy,valid}}!==2'b00) $fatal(1,"idle");
            end
            start=1;
            for (i=0; i<C; i=i+1) begin
                tick(); start=0; hits='x;
                if (busy!==(i<C-1) || valid!==(i==C-1)) $fatal(1,"time %d %d",t,i);
            end
            if (promotions!==out || cut!==flip)
                $fatal(1,"t=%d outputs %h %b expected %h %b",t,promotions,cut,out,flip);
            if (dut.q[2*N-1:0]!==pending || dut.rim[2*N-1:0]!==marks)
                $fatal(1,"t=%d state %h %h expected %h %h",t,dut.q,dut.rim,pending,marks);
        end
    end
endmodule
"""


@unittest.skipUnless(HAVE and which("iverilog") and which("vvp"), "needs numpy and Icarus")
class FrontTest(unittest.TestCase):
    def test_filter_on_physical_ring(self):
        self.assertEqual(cycles(), 64)
        for d in (5, 9):
            with self.subTest(d=d), TemporaryDirectory() as tmp:
                Path(tmp, "records.hex").write_text("".join(vectors(d)))
                Path(tmp, "front.sv").write_text(emit(d))
                Path(tmp, "bench.sv").write_text(bench(d))
                subprocess.run(
                    ["iverilog", "-g2012", "-s", "bench", "-o", "sim", "front.sv", "bench.sv"],
                    check=True,
                    cwd=tmp,
                )
                subprocess.run(["vvp", "sim"], check=True, cwd=tmp)
