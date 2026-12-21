"""Compare all registered decisions, including stalls, to the box decoder."""
from itertools import product
from pathlib import Path
from random import Random
from shutil import which
import subprocess
from tempfile import TemporaryDirectory
import unittest

from php.walk_box_decoder import winners


RTL = Path(__file__).resolve().parents[1] / "rtl/walk_box_arbiter.sv"
BENCH = """
module bench;
    localparam integer N=`N_CELLS, K=`N_BOXES;
    logic clk=0, rst, ce;
    logic [N-1:0] live;
    logic [K-1:0] feasible;
    wire [K-1:0] win;
    wire [N-1:0] erase;
    walk_box_arbiter #(.N(N), .K(K), .COV(`MASKS)) dut (.*);
    logic [N+K-1:0] expected;
    logic [2*(N+K)+1:0] vectors [0:`CYCLES-1];
    integer i;
    initial begin
        $readmemb("vectors.txt", vectors);
        for (i=0; i<`CYCLES; i=i+1) begin
            {rst,ce,live,feasible,expected}=vectors[i];
            #1 clk=1;
            #1;
            if ({win,erase} !== expected)
                $fatal(1,"edge %0d got %b expected %b",i,{win,erase},expected);
            clk=0;
        end
        $display("verified %0d edges",`CYCLES);
        $finish;
    end
endmodule
"""


def _vectors(n, masks, samples):
    k = len(masks)
    for rst, ce, live, feasible in samples:
        if rst:
            pipe = [0, 0, 0]
        elif ce:
            groups = {i: {c for c in range(n) if (mask & live) >> c & 1}
                      for i, mask in enumerate(masks) if feasible >> i & 1 and mask & live}
            decision = 0
            for i in winners(groups):
                decision |= (1 << (n+i)) | (masks[i] & live)
            pipe = [decision, *pipe[:2]]
        yield f"{rst}{ce}{live:0{n}b}{feasible:0{k}b}{pipe[-1]:0{n+k}b}"


@unittest.skipUnless(which("iverilog") and which("vvp"), "requires Icarus Verilog")
class BoxArbiterTests(unittest.TestCase):
    def check_stream(self, n, masks, samples):
        k = len(masks)
        coverage = sum(mask << (i*n) for i, mask in enumerate(masks))
        # Clear while stalled, then drain the final two in-flight jobs.
        samples = [(1, 0, 0, 0), *samples, (0, 1, 0, 0), (0, 1, 0, 0)]
        vectors = list(_vectors(n, masks, samples))
        with TemporaryDirectory() as tmp:
            Path(tmp, "bench.sv").write_text(BENCH)
            Path(tmp, "vectors.txt").write_text("\n".join(vectors)+"\n")
            subprocess.run(["iverilog", "-g2012", "-Wall", "-s", "bench", "-o", "sim",
                            f"-DN_CELLS={n}", f"-DN_BOXES={k}", f"-DCYCLES={len(vectors)}",
                            f"-DMASKS={n*k}'h{coverage:x}", RTL, "bench.sv"],
                           cwd=tmp, check=True, timeout=60)
            result = subprocess.run(["vvp", "sim"], cwd=tmp, text=True,
                                    capture_output=True, timeout=60)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn(f"verified {len(vectors)} edges", result.stdout)

    def test_exhaustive(self):
        # Incomparable overlaps, a superset, duplicate and disjoint cores,
        # and a proposal that is always empty even when feasible.
        for n, masks in [(1, [1]), (4, [3, 6, 8, 8, 7, 11, 4, 0])]:
            with self.subTest(n=n):
                samples = ((0, 1, live, feasible)
                           for live, feasible in product(range(1 << n), range(1 << len(masks))))
                self.check_stream(n, masks, samples)

    def test_stalls_and_reset(self):
        rng = Random(173)
        for n, k in [(5, 8), (16, 40), (27, 100)]:
            with self.subTest(n=n):
                masks = [rng.getrandbits(n) & rng.getrandbits(n) for _ in range(k)]
                # Tie across the full priority range. Freeze a nonzero
                # output, then discard all stages with ce still low.
                masks[0] = masks[-1] = 1
                samples = [(0, 1, 1, 1 << (k-1)), (0, 1, 1, (1 << k)-1),
                           (0, 1, 1, 1), (0, 0, 0, 0), (1, 0, 1, 1)]
                for _ in range(500):
                    feasible = rng.getrandbits(k) if rng.randrange(2) else 1 << rng.randrange(k)
                    samples.append((int(rng.randrange(35) == 0), int(rng.randrange(4) != 0),
                                    rng.getrandbits(n), feasible))
                self.check_stream(n, masks, samples)
