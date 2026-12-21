"""Each timed bit is decoded from its own three received samples."""
import subprocess
import tempfile
import unittest
from pathlib import Path
from shutil import which


@unittest.skipUnless(which("iverilog") and which("vvp"), "requires Icarus")
class SerialVoteTests(unittest.TestCase):
    def test_all_neighbors(self):
        dut = Path(__file__).resolve().parents[1] / "rtl/walk_serial_vote.sv"
        bench = """
        module bench;
            logic clk=0, rst=1, sample=0;
            wire decoded;
            walk_serial_vote rx(.*);
            integer bits, k, total;
            initial begin
                #1 clk=1; #1 clk=0; rst=0;
                for(bits=0;bits<64;bits=bits+1) begin
                    for(k=0;k<6;k=k+1) begin
                        sample=bits[k]; #1;
                        if(k%3==2) begin
                            total=bits[k]+bits[k-1]+bits[k-2];
                            if(decoded!==(total>=2)) $fatal(1,"bad vote");
                        end
                        clk=1; #1 clk=0;
                    end
                end
            end
        endmodule
        """
        with tempfile.TemporaryDirectory() as d:
            Path(d, "bench.sv").write_text(bench)
            subprocess.run(["iverilog", "-g2012", "-o", "sim", dut, "bench.sv"], cwd=d, check=True)
            subprocess.run(["vvp", "sim"], cwd=d, check=True)
