"""End-to-end comparison of raw moving ZZ records with the hardware.

    python -m tests.test_walk_filter_rtl -d 3 5 7 --shots 8

DUT inputs are physical readouts only. Decoder results, detector bits and
the injected logical input are used exclusively by the testbench.
"""
import argparse
from importlib.util import find_spec
import json
from pathlib import Path
from shutil import which
import subprocess
from tempfile import TemporaryDirectory
import unittest

HAVE = find_spec("stim") and find_spec("pymatching")
if HAVE:
    import numpy as np
    import stim
    from php.walk_ca import Schedule
    from php.walk_circuit import logical_sites
    from php.walk_filter_rtl import emit
    from php.walk_inline import Meter, Stream, Wiring, local, pack
    from php.walk_ring import Ring

RTL = Path(__file__).resolve().parents[1] / "rtl" / "walk_automaton.sv"
IVERILOG = which("iverilog")
VVP = which("vvp")


def _sample(w, shots, seed):
    """Alternate unflipped and logically inverted left input states."""
    noisy = w.dec.noisy
    d = w.ring.distance
    qs = {tuple(q): i for i, q in noisy.get_final_qubit_coordinates().items()}
    first = next(i for i, op in enumerate(noisy) if op.name == "TICK")
    flip = stim.Circuit()
    flip.append("X", [qs[q] for q in logical_sites(d, "X")])
    inverted = noisy[:first] + flip + noisy[first:]
    samples = noisy.compile_sampler(seed=seed).sample(shots)
    samples[1::2] = inverted.compile_sampler(seed=seed+1).sample(shots//2)
    return samples


def _reference(w, samples, bypass):
    """Run the independent graph-search filter and capture the CA inputs."""
    class Recorder(Stream):
        def _filtered(self, v):
            self.passed[v] = super()._filtered(v)
            return self.passed[v]

    radius = 0 if bypass else 4
    meter = Meter(w)
    stream = meter.stream = Recorder(w, radius=radius, schedule=Schedule())
    stream.passed = {}
    words = pack(samples)
    for ms in w.records:
        meter.push([words[i] for i in ms])
    sign, reject = meter.finish()
    hits, obs = w.dec.circuit.compile_m2d_converter().convert(
        measurements=samples, separate_observables=True)
    corrections, flags = local(w, pack(hits), radius, Schedule())
    if (sign, reject) != (corrections ^ pack(obs)[0], flags):
        raise ValueError("independent detector conversion disagrees")
    return dict(sign=sign, reject=reject, flipped=stream.flips, passed=stream.passed,
                hits=pack(hits), raw=meter.raw)


def _vectors(w, samples, bypass, ref, stalls):
    d = w.ring.distance
    m = max(map(len, w.records))
    n = d*(d+1)
    pad = "x"*m

    def mask(field, t, shot):
        if not 0 <= t < len(w.rounds):
            return 0
        value = 0
        for v in w.rounds[t]:
            x, y, _ = w.loc[v]
            if ref[field][v] >> shot & 1:
                value |= 1 << ((y//2)*2*d+x-1)
        return value

    for shot, bits in enumerate(samples):
        expected = "".join(str(ref[k] >> shot & 1) for k in
                           ("raw", "flipped", "sign", "reject"))
        # Input rst, valid, bypass, physical readouts. Expected current
        # hits and delayed residual are checked immediately BEFORE the
        # edge. Scalar outputs are checked AFTER the last edge.
        def row(rst, valid, data, t, end=0):
            physical = t < len(w.records)
            h = mask("hits", t, shot)
            f = mask("passed", t-8, shot)
            return (f"{rst}{valid}{bypass}{data}{int(physical)}"
                    f"{h:0{n}b}{f:0{n}b}{end}{expected}")

        yield row(1, 0, pad, 0)
        total = w.ring.before+20
        for t in range(total):
            if t < len(w.records):
                if stalls and (t+shot) % 5 == 1:
                    yield row(0, 0, pad, t)
                values = "".join(str(int(bits[i])) for i in reversed(w.records[t]))
                yield row(0, 1, values.rjust(m, "x"), t)
            else:
                yield row(0, 0, pad, t, int(t+1 == total))
        yield row(0, 1, pad, total, 1)


BENCH = r"""
module bench;
    localparam integer N = `DETECTORS;
    localparam integer M = `READOUTS;
    localparam integer S = `SAMPLES;
    logic clk = 0, rst, valid, bypass, ready0, done0;
    logic [M-1:0] bits;
    logic [N-1:0] hit0, forwarded0;
    logic [3:0] expected;
    wire ready, done, result, reject;
    walk_filter dut (.*);
    logic [8+M+2*N:0] vectors [0:S-1];
    integer i;
    initial begin
        $readmemb("vectors.txt", vectors);
        for (i=0; i<S; i=i+1) begin
            {rst,valid,bypass,bits,ready0,hit0,forwarded0,done0,expected}=vectors[i];
            #1;
            if (!rst && ready !== ready0) $fatal(1,"ready at sample %0d",i);
            if (!rst && dut.advance) begin
                if (dut.hit !== hit0)
                    $fatal(1,"hits at sample %0d, got %h expected %h",i,dut.hit,hit0);
                if (dut.forwarded !== forwarded0)
                    $fatal(1,"residue at sample %0d, got %h expected %h",i,dut.forwarded,forwarded0);
            end
            clk=1;
            #1;
            if (done !== done0) $fatal(1,"done at sample %0d",i);
            if (done) begin
                if ({dut.raw,result,reject} !== {expected[3],expected[1:0]})
                    $fatal(1,"bad raw, result, reject at sample %0d got %b%b%b expected %b%b",
                           i,dut.raw,result,reject,expected[3],expected[1:0]);
                if (!bypass && dut.correction !== expected[2])
                    $fatal(1,"filter parity at sample %0d",i);
            end
            clk=0;
        end
        $display("verified %0d samples",S);
        $finish;
    end
endmodule
"""


def run(d=3, *, shots=8, p=.01, seed=953, hold=None, bypass=True, stalls=True):
    """Check actual noisy physical measurements in both modes."""
    w = Wiring(Ring(d), hold=hold, p=p)
    samples = _sample(w, shots, seed)
    vectors = []
    result = dict(d=d, hold=w.hold, p=p, shots=shots, seed=seed,
                  clocks=w.ring.before+20, readout_width=max(map(len, w.records)))
    for skip in range(1+int(bypass)):
        ref = _reference(w, samples, skip)
        vectors.extend(_vectors(w, samples, skip, ref, stalls))
        truth = sum((i % 2) << i for i in range(shots))
        result['bypass' if skip else 'filtered'] = dict(
            wrong=((truth ^ ref["sign"]) & ~ref["reject"]).bit_count(),
            flagged=ref["reject"].bit_count(),
            events=sum(ref["hits"][v].bit_count() for v in w.loc),
            forwarded=sum(word.bit_count() for word in ref["passed"].values()))
    with TemporaryDirectory() as tmp:
        Path(tmp, "vectors.txt").write_text("\n".join(vectors)+"\n")
        Path(tmp, "bench.sv").write_text(BENCH)
        Path(tmp, "filter.sv").write_text(emit(w))
        for cmd in (
                [IVERILOG, "-g2012", "-Wall", "-s", "bench", "-o", "sim",
                 f"-DSAMPLES={len(vectors)}", f"-DDETECTORS={d*(d+1)}",
                 f"-DREADOUTS={result['readout_width']}", str(RTL), "filter.sv", "bench.sv"],
                [VVP, "sim"]):
            proc = subprocess.run(cmd, cwd=tmp, capture_output=True, text=True, timeout=180)
            if proc.returncode:
                raise AssertionError(proc.stdout + proc.stderr)
        if f"verified {len(vectors)} samples" not in proc.stdout:
            raise AssertionError("incomplete simulation")
    result['verified_edges'] = len(vectors)
    return result


@unittest.skipUnless(HAVE and IVERILOG and VVP, "requires walking packages and Icarus")
class FilterTests(unittest.TestCase):
    def test_raw_records(self):
        for d in (3, 5):
            stats = run(d, shots=5)
            self.assertGreater(stats['filtered']['events'], stats['filtered']['forwarded'])
            self.assertGreater(stats['filtered']['forwarded'], 0)
            self.assertEqual(stats['bypass']['forwarded'], stats['filtered']['events'])

    def test_clean_sign(self):
        stats = run(3, shots=2, p=0)
        for key in ('filtered', 'bypass'):
            self.assertEqual(stats[key], dict(events=0, forwarded=0, wrong=0, flagged=0))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('-d', '--distance', type=int, nargs='+', default=[3, 5])
    parser.add_argument('--shots', type=int, default=8)
    parser.add_argument('--seed', type=int, default=953)
    parser.add_argument('--p', type=float, default=.01)
    parser.add_argument('--hold', type=int)
    args = parser.parse_args()
    for d in args.distance:
        print(json.dumps(run(d, shots=args.shots, seed=args.seed, p=args.p, hold=args.hold)),
              flush=True)
