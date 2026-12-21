"""Each parallel Fine snapshot against the live stencil, including dense tiles."""

import subprocess
import unittest
from pathlib import Path
from random import Random
from shutil import which
from tempfile import TemporaryDirectory

from tests.test_walk_lake_fine_rtl import HAVE

if HAVE:
    from php.walk_lake_channel import LocalGeometry, wire
    from php.walk_lake_live import update_live
    from php.walk_lake_overlap import Stage
    from php.walk_lake_patient import Calendar
    from php.walk_lake_route import Contact, Life

RTL = Path(__file__).resolve().parents[1] / "rtl/walk_lake_fine_parallel.sv"


def vector(stage, old, hits):
    d, h = stage.geom.d, stage.h
    n = d * h

    def bit(q, planes=1, k=0):
        i, _, u, v = q
        return 1 << ((i * planes + k) * n + (u - 1) * h + v)

    def state(field):
        return sum(
            bit(q, 3, k)
            for q, ages in field.items()
            for k in range(3)
            if (next(iter(ages)) + 1) >> k & 1
        )

    fields = [{q: {age: 1} for q, age in old.items()}, {}, {}, {}]
    arrivals = dict.fromkeys(hits, 1)
    before = state(fields[0])
    paid = 0

    def pay(mask, bits):
        nonlocal paid
        paid ^= mask * bits

    steps = []

    class Trace:
        def edge(self, *args):
            pass

        def state(self, index, fields):
            steps.append(state(fields[0]))

    stage.clean(fields, arrivals, pay)
    young = {q for q, ages in fields[0].items() if 6 not in ages}
    bypass = not (young - arrivals.keys()) or len(young ^ arrivals.keys()) < 2
    radii = (min(5, (d - 1) // 2), 2, 1)
    _, up = update_live(
        stage, fields[0], arrivals, 7, radii, guard="isolated", trace=Trace()
    )
    return (
        (0, 0) in stage.seams,
        (0, 0, 1) in stage.links,
        stage.wall((0, 0, 1, 0)) is not None,
        stage.wall((1, 0, 1, 0)) is not None,
        before,
        sum(map(bit, hits)),
        sum(map(bit, up)),
        bool(paid & wire(1, 0)),
        bypass,
        *steps,
    )


def vectors(d):
    rng = Random(1579 + d)
    h = (d + 1) // 2
    stop = Calendar.scaled(d).slot
    for axis, delay, reads in (
        (0, -1, 0),  # seam
        (1, -1, 0),  # link
        (0, 0, 0),  # split, high lip closes
        (1, 1, 1),  # link with one read wall
        (1, 1, 2),
        (0, 1, 3),
    ):
        geom = LocalGeometry(d)
        geom.contacts = [Contact(0, stop, 0, 1, axis)]
        for i in range(2):
            read = "X" if (reads >> i) & 1 else ""
            geom.life.append(Life(i, 0, end=stop + 1, read=read))
            geom.faces["end", i, 0] = 0
        stage = Stage(geom, stop + delay, 0, 7, 2)
        stage.ports = {}
        sites = [
            (i, 0, u, v)
            for i in range(2)
            for u in range(1, d + int(i == 0 and axis == 0))
            for v in range(h)
        ]
        p, q, r = (0, 0, 1, 1), (0, 0, 2, 0), (0, 0, 2, 2)
        yield vector(stage, {}, set())
        yield vector(stage, {p: 3}, set())
        yield vector(stage, {p: 4, q: 0, r: 3}, set())  # odd collision
        yield vector(stage, {p: 5, q: 2, r: 3}, {(0, 0, 1, 0)})  # newborn veto
        yield vector(stage, {(0, 0, d - 1, 1): 3, (1, 0, 1, 0): 2}, set())
        yield vector(stage, {(0, 0, 3, h - 3): 2, (1, 0, 1, 2): 3}, set())
        # The fifth ring reaches the two transverse edges only.
        yield vector(stage, {(0, 0, 1, 0): 2, (0, 0, 6, 0): 3}, set())
        yield vector(stage, dict.fromkeys(sites, 5), set())
        yield vector(stage, dict.fromkeys(sites, 6), set(sites[::2]))
        for density in (0.04, 0.16, 0.45, 0.9):
            for _ in range(4):
                old = {q: rng.randrange(7) for q in sites if rng.random() < density}
                hits = {q for q in sites if rng.random() < density / 4}
                yield vector(stage, old, hits)


BENCH = """
module bench #(parameter integer D=7, K=D*(D+1), R=(D-1)/2 < 5 ? (D-1)/2 : 5);
    reg clk=0, rst=1, start=0, seam, link, block_a, block_b;
    reg [3*K-1:0] state_in, first, second, third;
    reg [K-1:0] arrivals, expected_up;
    reg expected_high, bypass;
    wire done, high_a;
    wire [1:0] snapshot;
    wire [3*K-1:0] state_out;
    wire [K-1:0] promotions;
    walk_lake_fine_parallel #(.D(D)) dut(.*);
    integer f, cycles, row=0, longest=0;
    task tick;
        begin #1; clk=1; #1; clk=0; end
    endtask
    initial begin
        tick();
        rst=0;
        f=$fopen("vectors", "r");
        while ($fscanf(f, "%h %h %h %h %h %h %h %h %h %h %h %h", seam, link,
               block_a, block_b, state_in, arrivals, expected_up, expected_high,
               bypass, first, second, third) == 12) begin
            for(cycles=1;cycles<=(bypass ? 1 : R+16);cycles=cycles+1) begin
                start=cycles==1;
                tick();
                state_in='x; arrivals='x;
                if(cycles>longest) longest=cycles;
                if(done!==(bypass || cycles==R+16) ||
                   snapshot!==(cycles==R+5 ? 1 : cycles==R+11 ? 2 : cycles==R+16 ? 3 : 0))
                    $fatal(1,"D=%0d row=%0d edge=%0d snapshot=%d done=%b",
                           D,row,cycles,snapshot,done);
                if({promotions,high_a}!=={expected_up,expected_high})
                    $fatal(1,"D=%0d row=%0d wrong promotions or high lip",D,row);
                if(((bypass || snapshot==1) && state_out!==first) ||
                   ((bypass || snapshot==2) && state_out!==second) ||
                   (done && state_out!==third))
                    $fatal(1,"D=%0d row=%0d edge=%0d got %h expected %h/%h/%h",
                           D,row,cycles,state_out,first,second,third);
            end
            start=0;
            tick();
            if({snapshot,done}!==0 || state_out!==third)
                $fatal(1,"D=%0d row=%0d invalid idle",D,row);
            row=row+1;
        end
        $display("%0d %0d",row,longest);
    end
endmodule
"""


@unittest.skipUnless(
    HAVE and which("iverilog") and which("vvp"), "walk extras and Icarus"
)
class ParallelFineTests(unittest.TestCase):
    def test_all_passes_and_dense_latency(self):
        for d in range(7, 18, 2):
            with self.subTest(d=d), TemporaryDirectory() as tmp:
                rows = list(vectors(d))
                Path(tmp, "vectors").write_text(
                    "".join(" ".join(f"{x:x}" for x in row) + "\n" for row in rows)
                )
                Path(tmp, "bench.sv").write_text(BENCH)
                subprocess.run(
                    [
                        "iverilog",
                        "-g2012",
                        "-Wall",
                        f"-Pbench.D={d}",
                        "-o",
                        "sim",
                        RTL,
                        "bench.sv",
                    ],
                    cwd=tmp,
                    check=True,
                )
                run = subprocess.run(
                    ["vvp", "sim"], cwd=tmp, text=True, capture_output=True, check=False
                )
                self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
                self.assertEqual(
                    tuple(map(int, run.stdout.split())),
                    (len(rows), 16 + min(5, d // 2)),
                )
