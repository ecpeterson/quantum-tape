"""Check every alignment wire, including sites the meter never reads."""
from pathlib import Path
from random import Random
from shutil import which
import subprocess
from tempfile import TemporaryDirectory
import unittest


RTL = Path(__file__).resolve().parents[1] / "rtl/walk_report_ring.sv"
WIDTH, HEIGHT = 56, 32
SITES = WIDTH * HEIGHT


def _vectors():
    # Across these bit planes each input wire has a unique signature at
    # every step. Invert odd rows so even two rows with equal shifts differ.
    for plane in range(SITES.bit_length()):
        word = sum(((i >> plane) & 1) << i for i in range(SITES))
        for step in range(112):
            yield step, 0, word ^ ((1 << SITES) - 1 if step % 2 else 0)
    rng = Random(81475)
    for step in range(112):
        for park in (0, 1):
            yield step, park, rng.getrandbits(SITES)


def _expected(step, park, word):
    # Read each 56-bit strip at its shifted origin, wrapping within that strip.
    shift = 0 if park else step // 2
    mask = (1 << WIDTH) - 1
    result = 0
    for offset in range(0, SITES, WIDTH):
        strip = word >> offset & mask
        result |= (((strip << WIDTH) | strip) >> shift & mask) << offset
    return result


BENCH = r"""
module bench;
    logic clk=0, rst=1, ce=0, park;
    logic [7:0] step;
    logic [1791:0] bits, expected;
    wire [1791:0] aligned;
    walk_report_ring dut(.*);

    task automatic tick;
        #1 clk=1; #1 clk=0;
    endtask

    integer i, f;
    initial begin
        tick();
        rst=0;
        // Interrupt an in-flight row, then leave the input idle before
        // a fresh comparison. No output is required during this interval.
        ce=1; tick(); ce=0;
        step=111; park=0; bits='1;
        tick(); bits='x;
        repeat(6) tick();
        rst=1; tick(); rst=0;
        repeat(20) tick();
        ce=1; tick();

        f=$fopen("vectors.txt", "r");
        for(i=0; i<`SAMPLES; i=i+1) begin
            ce=0;
            if($fscanf(f,"%d %d %h %h",step,park,bits,expected)!=4)
                $fatal(1,"missing vector %0d",i);
            tick();
            bits='x;  // Only the first fast edge has valid lab data.
            repeat(14) tick();
            ce=1; #1;
            if(aligned!==expected)
                $fatal(1,"row %0d step %0d park %b mismatch %h",i,step,park,aligned^expected);
            tick();
        end
        $display("verified %0d samples",i);
    end
endmodule
"""


@unittest.skipUnless(which("iverilog") and which("vvp"), "requires Icarus")
class ReportRingTests(unittest.TestCase):
    def test_full_alignment(self):
        rows = [f"{t} {park} {word:x} {_expected(t, park, word):x}"
                for t, park, word in _vectors()]
        with TemporaryDirectory() as tmp:
            Path(tmp, "bench.sv").write_text(BENCH)
            Path(tmp, "vectors.txt").write_text("\n".join(rows) + "\n")
            subprocess.run(["iverilog", "-g2012", "-s", "bench", "-o", "sim",
                            f"-DSAMPLES={len(rows)}", RTL, "bench.sv"],
                           cwd=tmp, check=True, timeout=30)
            result = subprocess.run(["vvp", "sim"], cwd=tmp, capture_output=True,
                                    text=True, timeout=90)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn(f"verified {len(rows)} samples", result.stdout)
