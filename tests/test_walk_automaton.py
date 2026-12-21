"""Clock-by-clock equivalence of the moving ZZ decoder and its RTL.

The comparisons include every defect and message age, including during
the timed and untimed parts of the upper level and after input stalls.
"""
from importlib.util import find_spec
from pathlib import Path
from random import Random
from shutil import which
import subprocess
from tempfile import TemporaryDirectory
import unittest

from php.walk_ca import SeamCA, Schedule

HAVE = find_spec("stim") and find_spec("pymatching")
if HAVE:
    from php.walk_inline import Stream, Wiring, local, pack
    from php.walk_ring import Ring

RTL = Path(__file__).resolve().parents[1] / "rtl" / "walk_automaton.sv"
IVERILOG = which("iverilog")
VVP = which("vvp")


def _bit(d, site):
    x, y = site
    if not (1 <= x < 2*d and 0 <= y <= d//2):
        raise ValueError("event outside the post-filter grid")
    return 1 << ((2*d-1)*y+x-1)


def _state(ca):
    """Pack a single reference shot, youngest plane at the low end."""
    n = (2*ca.d-1)*(ca.d//2+1)
    state = 0
    offset = 0
    for layer, timer in zip(ca.layers, ca.schedule.timers, strict=True):
        for field in layer:
            for site, ages in field.items():
                for age, bit in ages.items():
                    if bit != 1 or not 0 <= age < timer or len(ages) != 1:
                        raise ValueError("not a single-shot one-hot reference")
                    state |= _bit(ca.d, site) << (offset+n*age)
            offset += n*timer
    return (f"{ca.sign}{ca.reject}{int(ca.t == ca.before + ca.cuts[-1])}"
            f"{state:0{offset}b}")


def _job(d, before, slices):
    n = (2*d-1)*(d//2+1)
    ca = SeamCA(d, before)
    if len(slices) != before+ca.cuts[-1]:
        raise ValueError("expected all real and padding rounds")
    zero = "x"*n
    yield f"1x{zero}{_state(ca)}"
    for t, events in enumerate(slices):
        if t % 5 == 1:
            yield f"00{zero}{_state(ca)}"
        bits = sum(_bit(d, q) for q, bit in events.items() if bit)
        ca.push(events)
        yield f"01{bits:0{n}b}{_state(ca)}"
    # The final sign and full state must hold until synchronous reset.
    yield f"01{zero}{_state(ca)}"


BENCH = r"""
module bench;
    localparam integer D = `DISTANCE;
    localparam integer N = (2*D-1)*(D/2+1);
    localparam integer B = 3+24*N;
    localparam integer SAMPLES = `SAMPLES;
    logic clk = 0, rst, valid;
    logic [N-1:0] events;
    wire sign, reject, done;
    walk_automaton #(.D(D), .BEFORE(`BEFORE)) dut (.*);
    wire [B-1:0] observed = {sign, reject, done, dut.high, dut.low};
    reg [B-1:0] expected;
    reg [B+N+1:0] vectors [0:SAMPLES-1];
    integer i;
    initial begin
        $readmemb("vectors.txt", vectors);
        for (i=0; i<SAMPLES; i=i+1) begin
            {rst, valid, events, expected} = vectors[i];
            #1 clk = 1;
            #1;
            if (observed !== expected)
                $fatal(1, "cycle %0d t=%0d events=%h got=%h need=%h delta=%h",
                       i, dut.t, events, observed, expected, observed ^ expected);
            #1 clk = 0;
        end
        $display("verified %0d samples", SAMPLES);
        $finish;
    end
endmodule
"""


def _simulate(d, before, cases):
    vectors = [row for slices in cases for row in _job(d, before, slices)]
    with TemporaryDirectory() as tmp:
        Path(tmp, "vectors.txt").write_text("\n".join(vectors)+"\n")
        Path(tmp, "bench.sv").write_text(BENCH)
        for cmd in (
                [IVERILOG, "-g2012", "-Wall", "-s", "bench", "-o", "sim",
                 f"-DSAMPLES={len(vectors)}", f"-DDISTANCE={d}", f"-DBEFORE={before}",
                 str(RTL), "bench.sv"],
                [VVP, "sim"]):
            result = subprocess.run(cmd, cwd=tmp, capture_output=True, text=True, timeout=40)
            if result.returncode:
                raise AssertionError(result.stdout + result.stderr)
        if f"verified {len(vectors)} samples" not in result.stdout:
            raise AssertionError("incomplete simulation")
    return len(vectors)


def _stim_cases(w, samples, radius, limit):
    """Extract nontrivial residual streams from the same noisy prefix."""
    class Recorder(SeamCA):
        def push(self, events):
            log.append(events)
            super().push(events)

    log = []
    stream = Stream(w, radius=radius, schedule=Schedule())
    stream.ca = Recorder(w.ring.distance, w.ring.before)
    words = pack(samples)
    for cols in w.rounds:
        stream.push({v: words[v] for v in cols})
    corrected, flags = stream.finish()
    # Undo the lip gauge to verify the same monitor used for the benchmark.
    for v in w.selected:
        corrected ^= words[v]
    if (corrected, flags) != local(w, words, radius, Schedule()):
        raise ValueError("instrumentation changed the reference")
    count = 0
    for shot in range(len(samples)):
        slices = [{q: 1 for q, word in events.items() if word >> shot & 1} for events in log]
        if any(slices):
            yield slices
            count += 1
            if count == limit:
                break


@unittest.skipUnless(IVERILOG and VVP, "needs Icarus Verilog")
class AutomatonTests(unittest.TestCase):
    def test_dense_sparse_and_stalls(self):
        rng = Random(795)
        for d, before in ((3, 8), (5, 12), (7, 16), (5, 5)):
            with self.subTest(d=d, before=before):
                sites = [(x, y) for x in range(1, 2*d) for y in range(d//2+1)]
                cases = []
                for p in (0, 1, .01, .03, .05, .1, .25, .4, .6, .9):
                    cases.append([{q: 1 for q in sites if rng.random() < p}
                                  for _ in range(before+12)])
                for x in (1, d-1, d, d+1, 2*d-1):
                    cases.append([{(x, 0): 1} if t == before+3 else {}
                                  for t in range(before+12)])
                _simulate(d, before, cases)

    @unittest.skipUnless(HAVE, "needs optional walking packages")
    def test_moving_prefix_with_circuit_noise(self):
        for d in (3, 5, 7):
            with self.subTest(d=d):
                # Elevated error rate to stress the second stage. Require
                # records that actually reach the CA after the filter.
                w = Wiring(Ring(d), p=.006)
                samples = w.dec.noisy.compile_detector_sampler(seed=909).sample(256)
                cases = []
                for radius in (0, 4):
                    cases += list(_stim_cases(w, samples, radius, 6))
                self.assertEqual(len(cases), 12)
                _simulate(d, w.ring.before, cases)
