"""Replay circuit-noise vectors through both generic Yosys netlists.

    python -m php.walk_automaton_synth --export
    python -m tests.check_walk_automaton_mapped

The RTL regressions check internal state too. Here only the interfaces
survive optimization, so compare each handshake and every valid response.
Tie unused wires low for gate-level simulation.
"""
import argparse
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from php.walk_automaton_synth import ROOT, BUILD
from php.walk_inline import Wiring
from php.walk_ring import Ring
from .test_walk_automaton import _job, _stim_cases
from .test_walk_filter_rtl import _sample, _vectors, _reference


BENCH = r"""
module bench;
    localparam integer M = `WIDTH;
    localparam integer S = `SAMPLES;
    logic clk = 0, rst, valid, bypass, ready0, done0;
    logic [M-1:0] bits;
    logic [1:0] expected;
    wire ready, done, result, reject;
`ifdef COMBINED
    walk_filter dut (.*);
    wire check_signs = done;
`else
    assign ready = 1;
    wire check_signs = 1;
    walk_automaton_mapped dut (.events(bits), .sign(result), .*);
`endif
    logic [M+6:0] vectors [0:S-1];
    integer i;
    initial begin
        $readmemb("vectors.txt", vectors);
        for (i=0; i<S; i=i+1) begin
            {rst,valid,bypass,bits,ready0,done0,expected} = vectors[i];
            #1;
            if (!rst && ready !== ready0) $fatal(1, "ready at sample %0d", i);
            clk=1;
            #1;
            if (done !== done0) $fatal(1, "done at sample %0d", i);
            if (check_signs && {result,reject} !== expected)
                $fatal(1, "sample %0d got %b%b expected %b", i,result,reject,expected);
            clk=0;
        end
        $display("verified %0d samples", S);
        $finish;
    end
endmodule
"""


def check(d, width, rows, combined):
    source = ROOT/BUILD/(("filter" if combined else "auto") + str(d) + ".v")
    if not source.is_file():
        raise FileNotFoundError("first run python -m php.walk_automaton_synth --export")
    flags = ["-DCOMBINED"] if combined else []
    with TemporaryDirectory() as tmp:
        Path(tmp, "vectors.txt").write_text(("\n".join(rows)+"\n").replace("x", "0"))
        Path(tmp, "bench.sv").write_text(BENCH)
        subprocess.run(["iverilog", "-g2012", "-s", "bench", "-o", "sim", *flags,
                        f"-DWIDTH={width}", f"-DSAMPLES={len(rows)}", str(source),
                        "bench.sv"], cwd=tmp, check=True)
        result = subprocess.run(["vvp", "sim"], cwd=tmp, text=True, stdout=subprocess.PIPE)
        if result.returncode or f"verified {len(rows)} samples" not in result.stdout:
            raise AssertionError(result.stdout)
    return len(rows)


def replay(d, shots=8, seed=953, p=.01):
    w = Wiring(Ring(d), p=p)
    samples = _sample(w, shots, seed)
    m = max(map(len, w.records))
    combined = []
    for bypass in (0, 1):
        ref = _reference(w, samples, bypass)
        for line in _vectors(w, samples, bypass, ref, stalls=True):
            # Drop the internal event, residual and partial parity probes.
            combined.append(line[:m+4] + line[-5] + line[-2:])

    n = (2*d-1)*(d//2+1)
    detections = w.dec.noisy.compile_detector_sampler(seed=seed).sample(256)
    standalone = []
    for radius in (0, 4):
        cases = list(_stim_cases(w, detections, radius, shots))
        if len(cases) != shots:
            raise ValueError("too few nonempty automaton inputs")
        for slices in cases:
            for line in _job(d, w.ring.before, slices):
                # Standalone CA is always ready. Output order is sign,
                # reject, done, plus internal state in the RTL regression.
                standalone.append(line[:2] + "0" + line[2:n+2] + "1"
                                  + line[n+4] + line[n+2:n+4])
    return dict(d=d, p=p, seed=seed, shots_per_mode=shots,
                automaton_edges=check(d, n, standalone, False),
                combined_edges=check(d, m, combined, True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-d", "--distance", type=int, nargs="+", default=[3, 5, 7])
    args = parser.parse_args()
    print(json.dumps([replay(d) for d in args.distance], indent=2))
