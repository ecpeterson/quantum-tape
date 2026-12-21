"""Exhaustive placement and full-state checks of the distance-seven chart."""
from importlib.util import find_spec
from pathlib import Path
from random import Random
from shutil import which
import subprocess
from tempfile import TemporaryDirectory
import unittest


HAS_WALK = all(find_spec(s) for s in ("numpy", "stim", "pymatching"))
if HAS_WALK:
    from php.walk_hierarchy import Hierarchy, levels
    from php.walk_hierarchy_factory import occupied
    from php.walk_signed_check import pack

RTL = Path(__file__).resolve().parents[1] / "rtl"


def vectors():
    """Advance independent contexts, comparing all 594 bits on every row."""
    rng = Random(18721)

    def step(ca, mask):
        t, before, cut = ca.t, pack(ca, ca.t), ca.cut
        incoming = {q: 1 for i, q in enumerate(ca.layout[0].sites) if mask >> i & 1}
        busy = ca.advance(incoming)
        after = pack(ca, t+1)
        assert bool(busy) == occupied(ca)
        flags = ((ca.cut ^ cut) << 2) | (bool(after) << 1) | busy
        return f"{t%80} {mask:x} {before:x} {after:x} {flags:x}\n"

    # An isolated central charge ascends twice then exits at the right.
    ca = Hierarchy(7)
    for t in range(80):
        yield step(ca, 1 << 12 if not t else 0)
        assert ca.reached == [1, int(t >= 12), int(t >= 36)]
        assert ca.cut == int(t >= 44)

    # Interleave sparse and dense histories to catch unintended retention.
    sparse, dense = Hierarchy(7), Hierarchy(7)
    dense.t = 37
    for t in range(240):
        yield step(sparse, 1 << rng.randrange(24) if t < 160 and rng.random() < 0.3 else 0)
        yield step(dense, rng.getrandbits(24) if t < 160 else 0)

    # The bank may load a merged chart at any phase, including just before
    # an expiry, promotion, parity collision, or simultaneous drift and wrap.
    for t in range(160):
        ca = Hierarchy(7)
        ca.t = t
        for k, level in enumerate(ca.layout):
            for q in level.sites:
                for field in ca.fields[k]:
                    if rng.getrandbits(1):
                        last = (level.timer or 1)-1
                        age = rng.choice([0, last, rng.randint(0, last)])
                        field[q] = {age: 1}
                if k and rng.getrandbits(1):
                    ca.inbox[k][q] = 1
                if level.timer:
                    for slot in ca.pipes[k]:
                        if rng.getrandbits(1):
                            slot[q] = 1
        yield step(ca, rng.getrandbits(24))


TB = r"""
module tb;
    reg clk=0, rst=1, start=0;
    reg [6:0] tick;
    reg [23:0] arrivals;
    reg [593:0] state_in, expected;
    reg [2:0] flags;
    wire [593:0] state_out;
    wire ready, done, delta, live, occupied;
    walk_chart dut(.*);
    integer fd, n=0;
    task cycle;
        begin #5 clk=1; #5 clk=0; end
    endtask
    initial begin
        fd=$fopen("vectors.txt","r");
        cycle;
        rst=0;
        #1;
        if ({ready,done,state_out} !== {2'b10,594'b0}) $fatal(1,"reset");
        while ($fscanf(fd, "%d %h %h %h %h", tick, arrivals, state_in, expected, flags)==5) begin
            start=1;
            cycle;
            if ({ready,done} !== 2'b00) $fatal(1,"admit");
            // The bank is free to drive a different word once admitted.
            start=0; tick=~tick; arrivals=~arrivals; state_in=~state_in;
            repeat (2) begin
                cycle;
                if ({ready,done} !== 2'b00) $fatal(1,"early done");
            end
            cycle;
            if ({ready,done} !== 2'b11) $fatal(1,"wrong latency");
            if (state_out !== expected || {delta,live,occupied} !== flags)
                $fatal(1,"vector %d diff=%h flags=%b expected=%b",
                       n,state_out ^ expected,{delta,live,occupied},flags);
            if (n%7==0) begin
                cycle;
                if ({ready,done} !== 2'b10 || state_out !== expected) $fatal(1,"idle");
            end
            n=n+1;
        end
        $display("passed %0d", n);
        $finish;
    end
endmodule
"""


@unittest.skipUnless(HAS_WALK and which("iverilog") and which("vvp"), "walk extras + iverilog")
class WalkChartTest(unittest.TestCase):
    def test_full_state(self):
        self.assertEqual(594, sum(level.bits * len(level.sites) for level in levels(7)))
        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            data = list(vectors())
            (path/"vectors.txt").write_text("".join(data))
            (path/"tb.sv").write_text(TB)
            subprocess.run(["iverilog", "-g2012", "-s", "tb", "-o", "sim",
                            RTL/"walk_lake_cell.sv", RTL/"walk_chart.sv", "tb.sv"],
                           check=True, cwd=tmp)
            run = subprocess.run(["vvp", "sim"], text=True, stdout=subprocess.PIPE, cwd=tmp)
            self.assertEqual(run.returncode, 0, run.stdout)
            self.assertIn(f"passed {len(data)}", run.stdout)
