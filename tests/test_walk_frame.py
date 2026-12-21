"""Cycle checks for walk_frame connected to the one-pin master.

    python -m tests.test_walk_frame build/factory/d*-*.json

The optional script mode recomputes every parity from the packed physical
measurements. Only DIN and the on-chip 14-bit parity word drive the RTL
besides clock and reset. Unsampled inputs are X.
"""
from importlib.util import find_spec
import json
from pathlib import Path
from random import Random
from shutil import which
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

if find_spec("stim"):
    from php.walk_bus import CODES, pack_signs, receive, verify_record
    from php.walk_factory import Controller
    from php.walk_lap import name
    from php.walk_program import ISA, PAIRS, SLOTS, pin_samples

RTL = Path(__file__).resolve().parents[1] / "rtl"
IVERILOG = which("iverilog")
VVP = which("vvp")


def _job(d, samples, words):
    """Build timed parity inputs and independently timed expected values."""
    width = SLOTS*(2*d+2)
    issued, commits = {}, {}
    for j, row in enumerate(words, 1):
        issued[(j-1)*width + width//2-6] = row["code"]
        x, z = row["frame"]
        checks = row["syndrome"]
        final = row["template"] in ("ACCEPT", "REJECT")
        state = (f"{x:05b}{z:05b}{row['branch'] or 0}{checks or 0:04b}"
                 f"{int(checks == 0)}{int(final)}")
        commits[(j+1)*width + width//2-7] = f"{row['packet']:014b}", state
    end = (len(issued)+1)*width
    answer = "1" + str(int(checks == 0)) + str(x) + str(z)
    yield "1" + "x"*15 + "0"*29
    code, tx, state = 0, "", "0"*17
    for t in range(end+2*width+5):
        if t in issued:
            code = issued[t]
            tx = f"{code:06b}"
        packet, state = commits.get(t, ("x"*14, state))
        result = answer[t-end-width] if end+width <= t < end+width+4 else "0"
        yield (f"0{samples.get(t, 'x')}{packet}{int(t in issued)}{code:06b}"
               f"{int(bool(tx))}{tx[:1] or '0'}{int(t >= end)}0{state}{result}")
        tx = tx[1:]


BENCH = r"""
module bench;
    localparam integer N = `SAMPLES;
    logic clk = 0, rst, din;
    logic [13:0] signs;
    wire need_s, accept, dispatch, bus_valid, bus_bit, done, protocol_error;
    wire [5:0] code;
    wire [4:0] frame_x, frame_z;
    wire [3:0] checks;
    wire frame_done, dout;
    wire [28:0] observed = {dispatch, code, bus_valid, bus_bit, done, protocol_error,
                            frame_x, frame_z, need_s, checks, accept, frame_done, dout};
    reg [44:0] vectors [0:N-1];
    integer i;
    walk_factory #(.D(`DISTANCE), .SLACK(1), .ROUTING(`ROUTING), .OVERLAP(`OVERLAP)) master (.*);
    walk_frame #(.D(`DISTANCE)) tracker (.*);
    initial begin
        $readmemb("vectors.txt", vectors);
        for (i=0; i<N; i=i+1) begin
            {rst, din, signs} = vectors[i][44:29];
            #1 clk = 1;
            #1;
            if (observed !== vectors[i][28:0])
                $fatal(1, "sample %0d, got %b expected %b", i, observed, vectors[i][28:0]);
            #1 clk = 0;
        end
        $display("verified %0d samples", N);
        $finish;
    end
endmodule
"""


def _simulate(d, vectors, *, macro=None, overlap=False):
    vectors = list(vectors)
    routing = {None: 0, "NARROW": 1, "ROUTE": 2}[macro]
    with TemporaryDirectory() as tmp:
        Path(tmp, "vectors.txt").write_text("\n".join(vectors)+"\n")
        Path(tmp, "bench.sv").write_text(BENCH)
        for command in (
            [IVERILOG, "-g2012", "-s", "bench", "-o", "sim",
             f"-DSAMPLES={len(vectors)}", f"-DDISTANCE={d}",
             f"-DROUTING={routing}", f"-DOVERLAP={int(overlap)}",
             str(RTL/"walk_factory.sv"), str(RTL/"walk_frame.sv"), "bench.sv"],
            [VVP, "sim"],
        ):
            p = subprocess.run(command, cwd=tmp, capture_output=True, text=True, timeout=30)
            if p.returncode:
                raise AssertionError(p.stdout + p.stderr)
        if f"verified {len(vectors)} samples" not in p.stdout:
            raise AssertionError("incomplete simulation")
    return len(vectors)


def verify(shot):
    """Run both RTL modules using only samples and packed records as data."""
    if shot["slack"] != 1:
        raise ValueError("this testbench uses one wait lap")
    samples = {int(t): b for t, b in shot["samples"].items()}
    d = shot["d"]
    return _simulate(d, _job(d, samples, verify_record(shot)),
                     macro=shot.get("macro"), overlap=shot.get("overlap", False))


def _synthetic(samples, width, rng, syndrome):
    """Exercise both injection decisions and force a chosen check result."""
    ctl = Controller()
    first = True
    for req in receive(samples, 1, width):
        op = ctl.choose(req.name)
        single = req.wait_for == "CHECK" or op in ("ACCEPT", "REJECT")
        signs = {f"{b}{i}": rng.randrange(2) for b in "xz" for i in range(1 if single else 5)}
        if op in PAIRS:
            signs.update({k: rng.randrange(2) for k in ("XA", "XB", "ZA", "ZB")})
        if req.source:
            signs["source"] = rng.randrange(2)
        if op in ("T", "S"):
            signs.update({k: rng.randrange(2) for k in ("a", "b", "x")})
        if op == "T":
            signs["a"] = (ctl.x >> 4) ^ int(first)
            first = False
        if op == "CHECK":
            for i in range(1, 5):
                raw = ((ctl.z >> i) ^ (syndrome >> (i-1))) & 1
                signs[f"readX{i}"] = raw ^ signs[f"z{i}"]
        ctl.latch(op, signs)
        template = name(op, req.source, req.wait_for)
        yield dict(template=template, code=CODES.index(template), packet=pack_signs(op, signs),
                   frame=[ctl.x, ctl.z], branch=ctl.need_s, syndrome=ctl.checks)


@unittest.skipUnless(IVERILOG and VVP and find_spec("stim"), "requires Icarus and Stim")
class WalkFrameTests(unittest.TestCase):
    def test_all_operations(self):
        # Exercise all serial opcodes, including pairs outside the resident loop.
        ops = ("INIT", *PAIRS, "T", "WAIT", "T", "CHECK")
        pin = "0" + "".join(f"{ISA.index(op):04b}" for op in ops)
        rng = Random(318)
        for d in (3, 5, 7):
            width = SLOTS*(2*d+2)
            for syndrome in (0, 11):
                samples = pin_samples(pin, 1, width)
                words = _synthetic(samples, width, rng, syndrome)
                _simulate(d, _job(d, samples, words))


if __name__ == "__main__":
    if len(sys.argv) == 1:
        unittest.main()
    for path in sys.argv[1:]:
        count = verify(json.loads(Path(path).read_text()))
        print(f"{path} verified {count} samples")
