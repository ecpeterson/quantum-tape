"""Differential checks of one complete, timed Lake receiver plane."""

import itertools
import subprocess
import unittest
from importlib.util import find_spec
from pathlib import Path
from random import Random
from shutil import which
from tempfile import TemporaryDirectory
from types import SimpleNamespace

RTL = Path(__file__).resolve().parents[1] / "rtl"
HAVE = all(find_spec(x) for x in ("stim", "numpy", "pymatching"))


def vectors(d, timer):
    from php.walk_lake_overlap import Stage
    from php.walk_lake_route import Contact, Life, update

    rng = Random(4105 + timer)
    sites = list(itertools.product(range(2), [0], range(1, d + 1), range((d + 1) // 2)))
    n = len(sites)

    def pack(fields):
        return sum(
            (next(iter(field[q])) + 1) << (32 * i + 8 * k)
            for i, q in enumerate(sites)
            for k, field in enumerate(fields)
            if q in field
        )

    def bitmap(hits):
        return sum(hits.get(q, 0) << i for i, q in enumerate(sites))

    for contact, drift, block_a, block_b in itertools.product(
        ("none", "seam", "link"), range(2), range(2), range(2)
    ):
        seam, link = contact == "seam", contact == "link"
        # Sector zero. Give each spatial lip an independent parity bit.
        geom = SimpleNamespace(
            d=d,
            contacts=[] if contact == "none" else [Contact(0, 1, 0, 1, int(link))],
            life=[
                Life(0, 1, prep="X" if block_a else ""),
                Life(1, 0, end=0, read="X" if block_b else ""),
            ],
            faces={("birth", 0, 0): 0, ("end", 1, 0): 0},
            lip=lambda i, s, side, t: 1 << (2 * i + (side > 0)),
        )
        plane = Stage(geom, 0, 0, timer, 2)
        controls = drift << 4 | seam << 3 | link << 2 | block_a << 1 | block_b
        for density in (0, 0.02, 0.2, 0.5, 0.9, 1):
            # Include even the two reserved u=d columns to test closure,
            # simultaneous arrivals and a three-way drift collision.
            fields = [
                {
                    q: {rng.choice((0, timer - 1, timer - 2, rng.randrange(timer))): 1}
                    for q in sites
                    if rng.random() < density
                }
                for _ in range(4)
            ]
            arrivals = {q: 1 for q in sites if rng.random() < density / 2}
            inputs = (controls << (33 * n)) | (pack(fields) << n) | bitmap(arrivals)
            lips = 0

            def pay(mask, bits):
                nonlocal lips
                if bits:
                    lips ^= mask

            plane.clean(fields, arrivals, pay)
            if drift:
                fields = plane.drift(fields, pay)
            fields, up = update(plane, fields, arrivals, timer, False)
            for _ in range(2):
                fields, _ = update(
                    plane, fields, {}, timer, True, retain_departures=True
                )
            outputs = (pack(fields) << (n + 4)) | (bitmap(up) << 4) | lips
            yield f"{(inputs << (33 * n + 4)) | outputs:x}\n"


@unittest.skipUnless(
    HAVE and which("iverilog") and which("vvp"), "walk deps and Icarus"
)
class UpperTest(unittest.TestCase):
    def test_complete_plane(self):
        for d, timer in ((7, 12), (7, 36), (7, 108), (9, 2)):
            with self.subTest(d=d, timer=timer), TemporaryDirectory() as tmp:
                data = list(vectors(d, timer))
                Path(tmp, "data.hex").write_text("".join(data))
                Path(tmp, "bench.sv").write_text(
                    f"""
module bench;
    localparam D={d}, T={timer}, M=D*(D+1), W=32*M, COUNT={len(data)};
    reg [2*(W+M)+9-1:0] vectors[0:COUNT-1];
    reg clk=0, start, drift, seam, link, block_a, block_b;
    reg [W-1:0] state_in;
    reg [M-1:0] arrivals;
    wire done;
    wire [W-1:0] state_out;
    wire [M-1:0] promotions;
    wire [3:0] lips;
    reg [W+M+4-1:0] expected;
    walk_lake_upper #(.D(D), .T(T)) dut(.*);
    always #1 clk = ~clk;
    integer i;
    initial begin
        $readmemh("data.hex", vectors);
        for (i=0; i<COUNT; i=i+1) begin
            {{drift,seam,link,block_a,block_b,state_in,arrivals,expected}} = vectors[i];
            start = 1;
            @(negedge clk);
            if (done !== 0) $fatal(1,"early done on start");
            start = 0;
            {{drift,seam,link,block_a,block_b,state_in,arrivals}} = 'x;
            repeat (2) begin
                @(negedge clk);
                if (done !== 0) $fatal(1,"early done");
            end
            @(negedge clk);
            if (done !== 1 || {{state_out,promotions,lips}} !== expected)
                $fatal(1,"vector %0d expected %h got %h",i,expected,{{state_out,promotions,lips}});
        end
        @(negedge clk);
        if (done !== 0) $fatal(1,"done should pulse");
        $finish;
    end
endmodule
"""
                )
                subprocess.run(
                    [
                        "iverilog",
                        "-g2012",
                        "-s",
                        "bench",
                        "-o",
                        "bench",
                        RTL / "walk_lake_upper.sv",
                        "bench.sv",
                    ],
                    cwd=tmp,
                    check=True,
                )
                subprocess.run(["vvp", "bench"], cwd=tmp, check=True)
