"""Compare the Fine RTL with the live decoder on pairs of walking tiles."""

import subprocess
import unittest
from importlib.util import find_spec
from pathlib import Path
from random import Random
from shutil import which
from tempfile import TemporaryDirectory

RTL = Path(__file__).resolve().parents[1] / "rtl/walk_lake_fine.sv"
HAVE = all(find_spec(name) for name in ("stim", "numpy", "pymatching"))
if HAVE:
    from php.walk_lake_channel import LocalGeometry, wire
    from php.walk_lake_live import update_live
    from php.walk_lake_overlap import Stage
    from php.walk_lake_patient import Calendar
    from php.walk_lake_route import Contact, Life


def vector(stage, old, hits):
    """Sites are (lifetime, sector, u, v). The three RTL planes store age+1."""
    d, h = stage.geom.d, stage.h
    n = d * h

    def bit(q, planes=1, k=0):
        i, _, u, v = q
        return 1 << ((i * planes + k) * n + (u - 1) * h + v)

    def state(ages):
        return sum(
            bit(q, 3, k)
            for q, age in ages.items()
            for k in range(3)
            if (age + 1) >> k & 1
        )

    controls = (
        (0, 0) in stage.seams,
        (0, 0, 1) in stage.links,
        stage.wall((0, 0, 1, 0)) is not None,
        stage.wall((1, 0, 1, 0)) is not None,
    )
    fields = [{q: {age: 1} for q, age in old.items()}, {}, {}, {}]
    arrivals = dict.fromkeys(hits, 1)
    paid = 0

    def pay(mask, bits):
        nonlocal paid
        paid ^= mask * bits

    stage.clean(fields, arrivals, pay)
    radii = (min(5, (d - 1) // 2), 2, 1)
    out, up = update_live(stage, fields[0], arrivals, 7, radii, guard="isolated")
    ages = {q: next(iter(entries)) for q, entries in out[0].items()}
    return (
        *controls,
        state(old),
        sum(map(bit, hits)),
        state(ages),
        sum(map(bit, up)),
        int(bool(paid & wire(1, 0))),
    )


def vectors(d):
    h = (d + 1) // 2
    rng = Random(5230 + d)
    stop = Calendar.scaled(d).slot
    # Inspect sector 0. Axis 0 creates a longitudinal seam. Axis 1 instead
    # links the transverse edges for seven extra ticks beyond the split.
    for axis in (0, 1):
        for delay, reads in ((-1, 0), (0, 3), (1, 1), (1, 2), (1, 3), (6, 0), (7, 0)):
            geo = LocalGeometry(d)
            geo.contacts = [Contact(0, stop, 0, 1, axis)]
            for i in range(2):
                read = "X" if (reads >> i) & 1 else ""
                geo.life.append(Life(i, 0, end=stop + 1, read=read))
                geo.faces["end", i, 0] = 0
            stage = Stage(geo, stop + delay, 0, 7, 2)
            stage.ports = {}
            a, b = (0, 0, d - 1, h - 1), (1, 0, 1, h - 1)
            c, e = (0, 0, 1, h - 1), (1, 0, 1, 0)
            # Simultaneous arrival at an expiring site survives. At a
            # younger site it cancels. Temporal walls remove both first.
            yield vector(stage, {a: 6, b: 5, c: 5, e: 6}, {a, b, c, e})
            yield vector(stage, {a: 2, b: 3}, set())
            yield vector(stage, {c: 2, e: 3}, set())
            if axis == 0:
                lip = (0, 0, d, 0)
                yield vector(stage, {lip: 6}, set())
                yield vector(stage, {lip: 6}, {lip})
            else:
                # Distance five is visible transversely only at d >= 11.
                yield vector(stage, {(0, 0, 1, h - 3): 2, (1, 0, 1, 2): 2}, set())
                yield vector(stage, {(0, 0, 1, 0): 2, (0, 0, 6, 0): 2}, set())

            if delay == -1:
                # Three arrivals land at (1,1). The youngest must survive,
                # even when it was part of the first cancelling pair.
                q, left, right = (0, 0, 1, 1), (0, 0, 2, 0), (0, 0, 2, 2)
                yield vector(stage, {q: 4, left: 0, right: 3}, set())
                # The later site has two equally close destinations.
                p, r, s = (0, 0, 1, 0), (0, 0, 1, 2), (0, 0, 2, 1)
                yield vector(stage, {p: 2, r: 3, s: 4}, set())
                yield vector(stage, {left: 2, r: 3, s: 4}, set())
                # At age three the distance-two newborn veto is lifted.
                # The adjacent veto stays active even on the oldest charge.
                for age in (1, 2, 5):
                    pair = {p: age, (0, 0, 3, 0): age}
                    yield vector(stage, pair, {r})
                    yield vector(stage, pair, {q})
                yield vector(stage, {p: 2, (0, 0, 5, 0): 3}, set())

            sites = [
                (i, 0, u, v)
                for i in range(2)
                for u in range(1, d + int(i == 0 and axis == 0))
                for v in range(h)
            ]
            for _ in range(16):
                old = {q: rng.randrange(7) for q in rng.sample(sites, rng.randrange(9))}
                hits = set(rng.sample(sites, rng.randrange(5)))
                yield vector(stage, old, hits)


BENCH = """
module bench #(parameter integer D=7, K=D*(D+1));
    reg clk=0, rst=1, start=0, seam, link, block_a, block_b;
    reg [3*K-1:0] state_in, expected_state;
    reg [K-1:0] arrivals, expected_up;
    reg expected_high;
    wire done, high_a;
    wire [3*K-1:0] state_out;
    wire [K-1:0] promotions;
    walk_lake_fine #(.D(D)) dut(.*);
    integer f, cycles, row=0;
    task tick;
        begin #1; clk=1; #1; clk=0; end
    endtask
    initial begin
        tick();
        rst=0;
        f=$fopen("vectors", "r");
        while ($fscanf(f, "%h %h %h %h %h %h %h %h %h", seam, link, block_a, block_b,
               state_in, arrivals, expected_state, expected_up, expected_high) == 9) begin
            start=1;
            tick();
            start=0;
            cycles=0;
            while (!done && cycles<6*K*K) begin
                tick();
                cycles=cycles+1;
            end
            if (done!==1 || {state_out,promotions,high_a} !==
                             {expected_state,expected_up,expected_high})
                $fatal(1,"D=%0d row=%0d expected %h/%h/%b got %h/%h/%b done=%b", D, row,
                       expected_state,expected_up,expected_high,state_out,promotions,high_a,done);
            row=row+1;
        end
        $display("%0d",row);
    end
endmodule
"""


@unittest.skipUnless(
    HAVE and which("iverilog") and which("vvp"), "walk extras and Icarus"
)
class LakeFineTests(unittest.TestCase):
    def test_contacts_read_walls_and_motion(self):
        for d in (7, 9, 11):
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
                self.assertEqual(int(run.stdout), len(rows))
