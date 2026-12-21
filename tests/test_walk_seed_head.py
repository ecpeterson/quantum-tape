"""Cycle tests of the T branch adapter and optional Yosys netlists.

    python -m tests.test_walk_seed_head -d 3 5 7
    python -m tests.test_walk_seed_head -d 3 5 7 --mapped

Each case runs one T lap and a full wait lap. The first detector slice,
the outgoing signs and the previous correction are deliberately separated
in time. The processor can only keep the adapter's slice-0 history to
recover the correct seam when the carry becomes available.
"""
import argparse
from importlib.util import find_spec
import json
from pathlib import Path
from random import Random
from shutil import which
import subprocess
from tempfile import TemporaryDirectory
import unittest

HAVE = find_spec('stim') and find_spec('pymatching')
if HAVE:
    import numpy as np
    from php.walk_bus import CODES
    from php.walk_ca import Schedule
    from php.walk_inline import local, pack
    from php.walk_meter_rtl import layout
    from php.walk_seed_ca import KEY, SeedWiring
    from php.walk_seed_head import emit
    from php.walk_syndrome import _plan


ROOT = Path(__file__).resolve().parents[1]
IVERILOG = which("iverilog")
VVP = which("vvp")
P, IDLE = .0001, .00001


BENCH = r"""
module bench;
    localparam integer K = `WIDTH, PORTS = `PORTS, CYCLES = `CYCLES;
    logic clk=0, rst;
    logic [5:0] active;
    logic [6:0] position;
    logic [K-1:0] detectors;
    logic [13:0] packet = `UNUSED;
    logic [PORTS-1:0] outgoing, carry;
    wire ready, correction, flagged;
    logic [2:0] expected;
    logic [6+7+K+2*PORTS+3-1:0] vectors [0:CYCLES-1];
    walk_seed_head dut (.*);
    integer i;
    initial begin
        $readmemb("vectors.txt",vectors);
        rst=1; #1 clk=1; #1 clk=0; #1 rst=0;
        for(i=0;i<CYCLES;i=i+1) begin
            {active,position,detectors,outgoing,carry,expected}=vectors[i];
            #1 clk=1;
            #1;
            if ({ready,correction,flagged}!==expected)
                $fatal(1,"cycle %0d position %0d ready/correction/flagged=%b%b%b expected %b",
                       i,position,ready,correction,flagged,expected);
            #1 clk=0;
        end
        $display("verified %0d clocks", CYCLES);
        $finish;
    end
endmodule
"""


def _vectors(d):
    w = SeedWiring(d, P, IDLE)
    plan = _plan(d, *KEY)
    width = 7*(2*d+2)
    launch = width//2-6
    done = launch+d+21
    k, ports = layout(d)[1], 6*(d*d-1)
    rng = Random(401)

    # Use the physical noisy T slab and extra dense detector patterns to
    # exercise nontrivial output decisions at these small sample counts.
    cases = w.full.compile_detector_sampler(seed=11).sample(8)
    rates = np.array([0, .001, .01, .02, .03, .05, .08, .1, .2, .4, .5, .9])
    stress = np.random.default_rng(80).random((len(rates), w.full.num_detectors))
    cases = np.concatenate([cases, stress < rates[:, None]])
    expected = pack(cases[:, w.full_index])
    signs, flags = local(w, expected, 4, Schedule())
    for q, ds in enumerate(cases):
        x = rng.getrandbits(w.nin)
        y = rng.getrandbits(w.nin)
        chunks = []
        j = 0
        for group in plan.rounds[:len(w.rounds)]:
            count = len(group.labels)
            sl = sum(int(ds[i]) << (i-j) for i in range(j, j+count))
            if not j:
                # Undo the join. Reconstruct it in the DUT from x and y.
                sl ^= x ^ y
            chunks.append(f'{sl:0{count}b}'.rjust(k, 'x'))
            j += count
        for t in range(2*width):
            active = CODES.index("T" if t < width else "WAIT+Y")
            detectors = chunks[t-1] if 0 < t <= len(chunks) else 'x'*k
            out = f'{x:0{w.nin}b}'.rjust(ports, 'x') if t == 1 else 'x'*ports
            carry = f'{y:0{w.nin}b}'.rjust(ports, 'x') if t == launch else 'x'*ports
            answer = '000' if t < done else f'1{signs>>q&1}{flags>>q&1}'
            yield f'{active:06b}{t%width:07b}{detectors}{out}{carry}{answer}'


def run(d, mapped=False):
    """Check every clock, including the valid output hold and the next clear."""
    source = ROOT/'build'/'walk-rtl'/f'seed{d}.v'
    if mapped and not source.is_file():
        raise FileNotFoundError(source)
    rows = list(_vectors(d))
    with TemporaryDirectory() as tmp:
        data = '\n'.join(rows)+'\n'
        if mapped:
            # LUT don't-care optimization need not preserve X semantics.
            data = data.replace("x", "0")
            sources = [str(source)]
        else:
            Path(tmp, 'head.sv').write_text(emit(d, P, IDLE))
            sources = [str(ROOT/'rtl'/'walk_automaton.sv'), "head.sv"]
        Path(tmp, 'vectors.txt').write_text(data)
        Path(tmp, 'bench.sv').write_text(BENCH)
        unused = "0" if mapped else "'x"
        for command in (
            [IVERILOG, "-g2012", "-s", "bench", "-o", "sim",
             f"-DWIDTH={layout(d)[1]}", f"-DPORTS={6*(d*d-1)}",
             f"-DCYCLES={len(rows)}", f"-DUNUSED={unused}", *sources, "bench.sv"],
            [VVP, "sim"],
        ):
            res = subprocess.run(command, cwd=tmp, capture_output=True, text=True, timeout=180)
            if res.returncode:
                raise AssertionError(res.stdout + res.stderr)
        if f"verified {len(rows)} clocks" not in res.stdout:
            raise AssertionError("incomplete adapter simulation")
    return dict(d=d, mapped=mapped, circuit_samples=8, stress_samples=12,
                ready_at=7*(d+1)-6+d+21, verified_clocks=len(rows))


@unittest.skipUnless(HAVE and IVERILOG and VVP, "needs walking packages and Icarus")
class SeedHeadTests(unittest.TestCase):
    def test_late_carry_and_hold(self):
        self.assertEqual(run(3)['verified_clocks'], 2240)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-d", "--distance", type=int, nargs="+",
                        choices=(3, 5, 7), default=[3, 5, 7])
    parser.add_argument("--mapped", action="store_true",
                        help="use build/walk-rtl/seed{d}.v instead of the RTL generator")
    args = parser.parse_args()
    for d in args.distance:
        print(json.dumps(run(d, args.mapped)), flush=True)
