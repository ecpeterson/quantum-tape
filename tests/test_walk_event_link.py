"""Inspect the detector link at the receiver's sampling edges."""
from pathlib import Path
from shutil import which
import subprocess
from tempfile import TemporaryDirectory
import unittest


RTL = Path(__file__).resolve().parents[1] / "rtl/walk_event_link.sv"
BENCH = r"""
module bench;
    logic clk=0, rst=1, ce=0;
    logic [415:0] a, b, c;
    logic [2:0] flip_row=0;
    wire [31:0] word;
    wire mismatch;
    walk_event_link dut(.*);

    task automatic tick;
        #1 clk=1; #1 clk=0;
    endtask

    localparam CLEAN=0, SINGLE=1, ROTATE=2, DOUBLE=3;
    task automatic send(input logic [15:0] count, input integer lane,
                        input logic [415:0] upset, input integer mode);
        logic [415:0] frame, received;
        logic [31:0] damage;
        logic different;
        // The lanes publish their new rows *after* the comparison edge.
        ce=1; tick(); ce=0;
        for(integer k=0;k<13;k=k+1) frame[32*k+:32]=$urandom;
        frame[399:0]=frame[399:0] & ({400{1'b1}} >> (400-count));
        frame[415:400]=count;
        a=lane==0 ? frame^upset : frame;
        b=lane==1 ? frame^upset : frame;
        c=lane==2 ? frame^upset : frame;
        for(integer k=0;k<13;k=k+1) begin
            damage=upset[32*k+:32];
            case(mode)
                CLEAN:  begin flip_row=0; different=|damage; end
                SINGLE: begin flip_row=3'b001<<lane; different=|(~damage); end
                ROTATE: begin flip_row=3'b001<<((k+lane)%3); different=1; end
                DOUBLE: begin flip_row=~(3'b001<<lane); different=1; end
            endcase
            #1;  // Before the incoming word's rising edge.
            if(mismatch!==different)
                $fatal(1,"mismatch at word %0d lane %0d mode %0d damage %h",k,lane,mode,damage);
            received[32*k+:32]=word;
            tick();
        end
        // Corrupting two copies defeats majority on every bit.
        if(received!==(mode==DOUBLE ? ~frame : frame))
            $fatal(1,"bad bitmap or count %0d lane %0d mode %0d",count,lane,mode);
        // Padding may log raw disagreement. It must not contaminate
        // the next comparison's occupied words.
        flip_row=3'b001;
        repeat(2) tick();
    endtask

    initial begin
        tick(); rst=0;
        for(integer n=0;n<=400;n=n+1) send(n,0,'0,CLEAN);
        for(integer lane=0;lane<3;lane=lane+1) begin
            send(400,lane,'1,CLEAN);
            send(400,lane,'0,SINGLE);
            send(400,lane,'0,ROTATE);
            send(400,lane,'0,DOUBLE);
            // Inverting the same bad copy twice must clear disagreement.
            send(400,lane,'1,SINGLE);
            // One bad bit at each position, including all 16 count bits.
            // Only the word carrying the upset may assert mismatch.
            for(integer i=0;i<416;i=i+1) send(400,lane,416'd1<<i,CLEAN);
        end
        $display("PASS detector link");
    end
endmodule
"""


@unittest.skipUnless(which("iverilog") and which("vvp"), "requires Icarus")
class EventLinkTests(unittest.TestCase):
    def test_detector_frame_and_faults(self):
        with TemporaryDirectory() as tmp:
            Path(tmp, "bench.sv").write_text(BENCH)
            subprocess.run(["iverilog", "-g2012", "-s", "bench", "-o", "sim",
                            RTL, "bench.sv"], cwd=tmp, check=True, timeout=30)
            result = subprocess.run(["vvp", "sim"], cwd=tmp, capture_output=True,
                                    text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("PASS detector link", result.stdout)
