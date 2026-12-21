"""Compare the 9-clock subset circuit with independent exhaustive enumeration."""

import itertools
import random
import shutil
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

RTL = Path(__file__).resolve().parents[1] / "rtl" / "walk_six.sv"
EDGES = list(itertools.combinations(range(6), 2))
EMPTY = (7,) * 6


def _all_pairings(remaining=tuple(range(6))):
    if not remaining:
        yield EMPTY
        return
    i, *rest = remaining
    yield from _all_pairings(rest)
    for j in rest:
        for tail in _all_pairings([k for k in rest if k != j]):
            result = list(tail)
            result[i], result[j] = j, i
            yield tuple(result)


PAIRINGS = list(_all_pairings())


def _solve(gains, ports, initial):
    # Enumerate all 76 possibilities rather than recursively evaluating
    # subset optima. The tie key is the DFS order of Net::six: free vertex
    # before any edge, then ascending port at the current BFS vertex.
    def rank(mates):
        edges = [(a, b) for a, b in enumerate(mates) if a < b < 6]
        if any(not gains[e] for e in edges):
            return (-1,)
        return (
            sum(gains[e] for e in edges),
            mates == initial,
            tuple(-1 - ports[i, j] if i < j < 6 else 0 for i, j in enumerate(mates)),
        )

    return max(PAIRINGS, key=rank)


def _pack(values, width):
    return sum(v << (i * width) for i, v in enumerate(values))


def _vectors():
    rand = random.Random(8399901)
    # Both a strict optimum replacing an empty incumbent and a valid
    # incumbent with many equal alternatives, including 12-bit extremes.
    for pairing in PAIRINGS:
        yield {e: 4095 * (pairing[e[0]] == e[1]) for e in EDGES}, dict.fromkeys(EDGES, 0), EMPTY
        if 7 not in pairing:
            yield dict.fromkeys(EDGES, 4095), {e: e[1] for e in EDGES}, pairing
    for i in range(3000):
        size = rand.randrange(3, 7)
        mode = i % 4
        gains, ports = {}, {}
        for a in range(5):
            order = rand.sample(range(8), 5 - a)
            for b in range(a + 1, 6):
                ports[a, b] = order[b - a - 1]
                gains[a, b] = (
                    rand.randint(1, (1, 3, 4095, 4095)[mode])
                    if b < size and (mode == 2 or rand.random() < 0.65)
                    else 0
                )
        initial = list(EMPTY)
        for a, b in enumerate(rand.choice(PAIRINGS)):
            if a < b < 6 and gains[a, b]:
                initial[a], initial[b] = b, a
        yield gains, ports, tuple(initial)


BENCH = r"""
module bench;
    logic clk = 0, rst = 1, start = 0;
    logic [179:0] gains;
    logic [44:0] ports;
    logic [17:0] initial_mates, expected;
    wire [17:0] mates;
    wire busy, done;
    walk_six dut(.*);
    task tick;
        begin #1; clk=1; #1; clk=0; #1; end
    endtask
    integer f, n, i;
    initial begin
        tick();
        rst=0;
        start=1;
        tick();
        if (busy!==1 || done!==0) $fatal(1,"failed start");
        start=0;
        tick();
        rst=1;
        tick();
        if (busy!==0 || done!==0) $fatal(1,"failed reset");
        rst=0;
        f=$fopen("vectors.txt","r");
        n=0;
        while ($fscanf(f,"%h %h %h %h",gains,ports,initial_mates,expected)==4) begin
            start=1;
            tick();
            // No input is guaranteed outside the launch edge.
            start=0;
            gains='x;
            ports='x;
            initial_mates='x;
            for(i=0; i<9; i=i+1) begin
                if(busy!==1 || done!==0) $fatal(1,"timing case %0d offset %0d",n,i);
                tick();
            end
            if (busy!==0 || done!==1 || mates!==expected)
                $fatal(1,"case %0d: got %h, expected %h",n,mates,expected);
            n=n+1;
        end
        repeat (10) begin
            tick();
            if (busy!==0 || done!==0 || mates!==expected) $fatal(1,"result hold");
        end
        $display("passed %0d",n);
        $finish;
    end
endmodule
"""


@unittest.skipUnless(shutil.which("iverilog") and shutil.which("vvp"), "requires Icarus")
class SixTests(unittest.TestCase):
    def test_exhaustive_optimum_and_dfs_ties(self):
        self.assertEqual(len(set(PAIRINGS)), 76)
        with TemporaryDirectory() as directory:
            path = Path(directory)
            with (path / "vectors.txt").open("w") as f:
                for count, (gains, ports, initial) in enumerate(_vectors(), 1):
                    expected = _solve(gains, ports, initial)
                    print(
                        f"{_pack((gains[e] for e in EDGES), 12):x}",
                        f"{_pack((ports[e] for e in EDGES), 3):x}",
                        f"{_pack(initial, 3):x}",
                        f"{_pack(expected, 3):x}",
                        file=f,
                    )
            (path / "bench.sv").write_text(BENCH)
            subprocess.run(
                ["iverilog", "-g2012", "-s", "bench", "-o", "sim", str(RTL), "bench.sv"],
                check=True,
                cwd=path,
                timeout=60,
            )
            run = subprocess.run(
                ["vvp", "sim"], cwd=path, capture_output=True, text=True, timeout=60
            )
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            self.assertIn(f"passed {count}", run.stdout)
