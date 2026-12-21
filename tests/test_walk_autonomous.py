"""Pressure and deadline tests with a deterministic decoder and tagged rows.

Keep the protected controller, link, decision tree, bridge and pin adapters
in the loop. The full graph tables and captured reports are unnecessary.
"""
from importlib.util import find_spec
from pathlib import Path
from shutil import which
import subprocess
from tempfile import TemporaryDirectory
import unittest


HAVE = (which("iverilog") and which("vvp")
        and all(find_spec(x) for x in ("numpy", "stim", "pymatching")))
if HAVE:
    from php.walk_autonomous_rtl import FIELDS, ROOT, SOURCES, TIMING, check_timing


STUBS = r"""
// Zero frame with a nonzero T sign, plus a CHECK failure on demand.
// Detector rows carry unique markers at both ends of the first 48 bits.
module walk_meter(
    input wire clk, rst, valid, input wire [5:0] code, input wire [7:0] step,
    input wire [1791:0] bits,
    output wire [575:0] detectors, output wire [15:0] count, output wire [13:0] packet
);
    logic [7:0] row;
    logic [5:0] op;
    always @(posedge clk) begin
        if (rst) begin row<=0; op<=0; end
        else if (valid) begin row<=step; op<=code; end
    end
    assign detectors = op==19 ? 0 : {528'b0,row,32'h8248602a,row};
    assign count = op==19 ? 0 : 288;
    assign packet = op==15 && $test$plusargs("reject") ? 1024 : 0;
endmodule

module walk_signed_decoder #(parameter integer SLOTS=8)(
    input wire clk, rst, start, input wire [5:0] op, input wire [7:0] row,
    input wire [415:0] frame, output wire ready, output logic done, failed,
    output wire [13:0] correction, output logic retire, early, output wire decision,
    output logic [13:0] partial
);
    integer i, left, clocks;
    logic [5:0] previous;
    wire marker = op!=63 && op!=19;
    assign ready = left==0;
    assign correction = partial;
    assign decision = early;
    initial if (!$value$plusargs("clocks=%d",clocks)) clocks=3;
    always @(posedge clk) begin
        if (rst) begin
            i<=0; left<=0; previous<=63; failed<=0; done<=0;
        end else begin
            done<=left==1;
            if (start) begin
                if (row!==i%112 || !ready || (marker && frame[47:0]!=={row,32'h8248602a,row})
                        || (!marker && frame!==0)) $fatal(1,"bad admission %0d",i);
                if ($test$plusargs("fail")) failed<=1;
                early<=op==22 && row==92;
                retire<=row==6 && i>=112;
                partial<=((row<=6 ? previous : op)==22) ? 1024 : 0;
                if (row==111) previous<=op;
                left<=op==63 && row==6 ? 1100 : clocks-1;
                i<=i+1;
            end else if (!ready) left<=left-1;
        end
    end
endmodule
"""


@unittest.skipUnless(HAVE, "requires Icarus and walking packages")
class AutonomousTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.folder = Path(temp.name)
        (cls.folder / "stubs.sv").write_text(STUBS)
        rtl = [ROOT / f"rtl/walk_{name}.sv" for name in SOURCES
               if name not in ("lake_cell", "chart", "chart_bank", "signed_decoder")]
        subprocess.run(["iverilog", "-g2012", "-DWALK_SITE", "-s", "bench", "-o", "sim",
                        "stubs.sv", *rtl, ROOT / "tests/walk_autonomous_tb.sv"],
                       cwd=cls.folder, check=True, timeout=30)

    def simulate(self, *args):
        return subprocess.run(["vvp", "sim", "+ratio=1", *args], cwd=self.folder,
                              input="0\n"*3927, capture_output=True, text=True, timeout=90)

    def check_job(self, *args):
        p = self.simulate(*args)
        self.assertEqual(p.returncode, 0, p.stdout[-500:] + p.stderr)
        rows, timing, reply = [], None, None
        for line in p.stdout.splitlines():
            cmd, *fields = line.split()
            self.assertNotIn(cmd, ("early", "decode"))
            if cmd == "result":
                rows.append(dict(zip(FIELDS, map(int, fields), strict=True)))
            if cmd == "timing":
                timing = dict(zip(TIMING, map(int, fields), strict=True))
            if cmd == "reply":
                reply = fields[0]
        self.assertEqual(len(rows), 3927)
        return reply, check_timing(rows, 1, 8, 4148, timing)

    def test_exact_early_deadline(self):
        # The last word arrives three fast edges before the next comparison.
        reply, timing = self.check_job("+clocks=3")
        self.assertEqual(reply, "1110")
        self.assertEqual(timing["extra_fast"], 0)
        self.assertEqual(timing["max_latency_fast"], 3)

    def test_backpressure(self):
        # Queue fills and wraps. The final zero row takes 1101 edges, so
        # the last commit also stalls with no further measurements arriving.
        reply, timing = self.check_job("+clocks=19", "+reject", "+stress", "+pins", "+blind")
        self.assertEqual(reply, "1000")
        self.assertEqual(timing["peak_fifo"], 8)
        self.assertGreater(timing["queue_wait_fast"], 0)
        self.assertEqual(timing["early_wait_fast"], 15*(9*19-3))
        self.assertEqual(timing["commit_wait_fast"], 8*19+1101-((49-6)*16-13))

    def test_decoder_failure(self):
        p = self.simulate("+fail")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("decoder failed row 0", p.stdout)
        self.assertNotIn("reply ", p.stdout)
