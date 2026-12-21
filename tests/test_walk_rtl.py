"""Cycle-accurate Icarus regression of the walking factory's master.

The decoder is a test double. Its two internal wires are unknown (X)
except on the exact edges where their respective results must be used.
"""
from importlib.util import find_spec
from pathlib import Path
from shutil import which
import subprocess
from tempfile import TemporaryDirectory
import unittest

if find_spec("stim"):
    from php.walk_bus import CODES
    from php.walk_lap import name
    from php.walk_program import ISA, PAIRS, SLOTS, pin_samples, pin_words, sequence

RTL = Path(__file__).resolve().parents[1] / "rtl" / "walk_factory.sv"
IVERILOG = which("iverilog")
VVP = which("vvp")


def _job(d, slack, pin, branches, accept, *, poison=False):
    """Reference trace in order rst din need_s accept | dispatch code txv tx done error."""
    width = SLOTS * (2*d+2)
    samples = pin_samples(pin, slack, width)
    specs = list(sequence(pin, slack))
    decision = {}
    issue = {}
    for lap, req in enumerate(specs):
        t = lap*width + width//2 - 6
        op = req.name
        if op == "FIX":
            decision[t] = f"{branches & 1}x"
            op = "S" if branches & 1 else "DUMP"
            branches >>= 1
        if op == "EXIT":
            decision[t] = f"x{int(accept)}"
            op = "ACCEPT" if accept else "REJECT"
        issue[t] = CODES.index(name(op, req.source, req.wait_for))
    yield "1xxx" + "0"*11
    end = (len(specs)+1)*width
    code, bits = 0, ""
    for t in range(end+width+1):
        din = samples.get(t, 'x' if poison else 0)
        if t in issue:
            code = issue[t]
            bits = f"{code:06b}"
        yield (f"0{din}" + decision.get(t, "xx")
               + f"{int(t in issue)}{code:06b}{int(bool(bits))}{bits[:1] or '0'}{int(t>=end)}0")
        bits = bits[1:]


def _bad_job(d, repeated):
    """A malformed serial start must stop before sending the illegal word."""
    width = SLOTS * (2*d+2)
    stop = int(repeated)*width + width//2 - 6
    yield "1xxx" + "0"*11
    for t in range(stop+width+1):
        # Send either two INIT words or WAIT as the very first command.
        bit = int(repeated and 1 <= t % width <= 3)
        send = t - (width//2 - 6)
        code = 14 if repeated and send >= 0 else 0
        valid = int(repeated and 0 <= send < 6)
        tx = (code >> (5-send)) & 1 if valid else 0
        yield f"0{bit}xx{int(valid and send == 0)}{code:06b}{valid}{tx}0{int(t>=stop)}"


BENCH = r"""
module bench;
    localparam integer N = `SAMPLES;
    logic clk = 0, rst, din, need_s, accept;
    wire dispatch, bus_valid, bus_bit, done, protocol_error;
    wire [5:0] code;
    wire [10:0] observed = {dispatch, code, bus_valid, bus_bit, done, protocol_error};
    reg [14:0] vectors [0:N-1];
    integer i;
    walk_factory #(.D(`DISTANCE), .SLACK(`SLACK_LAPS)) dut (.*);
    initial begin
        $readmemb("vectors.txt", vectors);
        for (i=0; i<N; i=i+1) begin
            {rst, din, need_s, accept} = vectors[i][14:11];
            #1 clk = 1;
            #1;
            if (observed !== vectors[i][10:0])
                $fatal(1, "sample %0d, got %b expected %b", i, observed, vectors[i][10:0]);
            #1 clk = 0;
        end
        $display("verified %0d samples", N);
        $finish;
    end
endmodule
"""


@unittest.skipUnless(IVERILOG and VVP and find_spec("stim"), "needs Icarus and walk packages")
class WalkRTLTests(unittest.TestCase):
    def simulate(self, d, slack, jobs):
        vectors = [row for job in jobs for row in job]
        with TemporaryDirectory() as tmp:
            Path(tmp, "vectors.txt").write_text("\n".join(vectors)+"\n")
            Path(tmp, "bench.sv").write_text(BENCH)
            for command in (
                [IVERILOG, "-g2012", "-s", "bench", "-o", "sim",
                 f"-DSAMPLES={len(vectors)}", f"-DDISTANCE={d}", f"-DSLACK_LAPS={slack}",
                 str(RTL), "bench.sv"],
                [VVP, "sim"],
            ):
                p = subprocess.run(command, cwd=tmp, capture_output=True, text=True, timeout=30)
                self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            self.assertIn(f"verified {len(vectors)} samples", p.stdout)

    def test_autonomous_and_serial(self):
        for d, slack in ((3, 1), (5, 0), (7, 3)):
            with self.subTest(d=d, slack=slack):
                self.simulate(d, slack, [
                    _job(d, slack, pin_words(), 0x5555, True),
                    _job(d, slack, pin_words(), 0x0000, False, poison=True),
                    _job(d, slack, pin_words(), 0x7fff, True),
                    _job(d, slack, pin_words(False), 0x36ca, False, poison=True),
                ])

    def test_serial_all_opcodes_and_interlocks(self):
        ops = ("INIT", *PAIRS, "T", "T", "WAIT", "CHECK")
        bits = "0" + "".join(f"{ISA.index(op):04b}" for op in ops)
        self.simulate(3, 2, [
            _job(3, 2, bits, 2, True, poison=True),
            _bad_job(3, repeated=True),
            _bad_job(3, repeated=False),
        ])
