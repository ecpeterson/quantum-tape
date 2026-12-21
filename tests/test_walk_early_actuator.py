"""Exercise the real dock tree and site actuators without the meter or decoder."""
import subprocess
import unittest
from pathlib import Path
from shutil import which
from tempfile import TemporaryDirectory

RTL = Path(__file__).resolve().parents[1] / "rtl"

BENCH = r"""
// Route stimulus to the independent timing lanes. Keep the controller
// healthy and its reply high so any suppression comes from the actuator.
module walk_early_control(
    input wire din,
    input wire [506:0] bits,
    input wire [2:0] t_correction, t_correction_valid,
    output wire [2:0] source_j, dock_en,
    output wire [23:0] dock_step,
    output wire start_j, fault, dout
);
    assign start_j = din;
    assign source_j = t_correction;
    assign dock_en = t_correction_valid;
    assign dock_step = bits[23:0];
    assign fault = 0;
    assign dout = 1;
endmodule

module bench;
    logic clk=0, rst=0, ce=0, launch=0;
    logic [2:0] enabled=0, lanes=0;
    logic [23:0] phase=0;
    wire [97:0] tap_j, tap_valid, site_use, site_join;
    wire fault, dout;
    walk_early dut(
        .clk(clk), .rst(rst), .ce(ce), .din(launch), .bits({483'b0,phase}),
        .t_correction(lanes), .t_correction_valid(enabled),
        .correction(42'b0), .correction_valid(3'b0), .flip_lane(3'b0), .flip(98'b0),
        .tap_j(tap_j), .tap_valid(tap_valid), .site_use(site_use), .site_join(site_join),
        .fault(fault), .dout(dout)
    );

    task automatic tick(input bit compare);
        ce=compare;
        #1 clk=1; #1 clk=0; #1;
    endtask

    // From T+95 to the following +0, 17 comparisons at four fast ticks.
    task automatic prepare(input bit send, input bit decision);
        enabled=0;
        lanes={3{decision}};
        for (integer t=0;t<68;t=t+1) begin
            launch=send && t==0;
            tick(t%4==0);
            if (site_use!==0 || site_join!==0) $fatal(1,"unscheduled gate");
        end
        if (tap_valid!=={98{1'b1}} || tap_j!=={98{decision}})
            $fatal(1,"unexpected held decision");
    endtask

    logic [97:0] masks [0:7];
    task automatic window(input integer bad, input bit decision, input bit stale);
        for (integer r=0;r<=7;r=r+1) begin
            enabled=7;
            phase={3{r[7:0]}};
            if (bad>=0) begin
                // One lane alternates between missing and out of phase.
                // It also fails to report the step-7 retirement edge.
                enabled[bad]=r%2==1;
                phase[8*bad+:8]=(r+1)%7;
            end
            #1;
            if (bad<0) begin
                masks[r]=site_use;
                if ($countones(site_use)!=(r<7 ? 32 : 0)) $fatal(1,"bad baseline");
            end
            if (site_use!==masks[r]) $fatal(1,"bad timing vote lane %d row %d",bad,r);
            if (site_join!==((decision && !stale) ? masks[r] : 98'b0))
                $fatal(1,"wrong seam lane %d row %d stale %d",bad,r,stale);
            for (integer k=0;k<4;k=k+1) begin
                tick(k==0);
                if (fault!==stale || dout!==!stale)
                    $fatal(1,"bad reply lane %d row %d stale %d",bad,r,stale);
            end
        end
        enabled=0;
    endtask

    initial begin
        for (integer bad=-1;bad<3;bad=bad+1) begin
            rst=1; tick(0); rst=0;
            prepare(1,0); window(bad,0,0);
            prepare(1,1); window(bad,1,0);
            // All 98 old S decisions are still high and valid on the
            // tree. No launch occurred for this new dock window.
            prepare(0,1); window(bad,1,1);
            // An invalid job stays invalid even after another good launch.
            prepare(1,0);
            if (fault!==1 || dout!==0) $fatal(1,"lost sticky invalidation");
        end
        $display("PASS actuator expiry and timing votes");
        $finish;
    end
endmodule
"""


@unittest.skipUnless(which("iverilog") and which("vvp"), "requires Icarus")
class EarlyActuatorTests(unittest.TestCase):
    def test_expiry_and_timing_vote(self):
        with TemporaryDirectory() as folder:
            (Path(folder) / "bench.sv").write_text(BENCH)
            subprocess.run(
                ["iverilog", "-g2012", "-s", "bench", "-o", "bench.vvp",
                 RTL / "walk_early.sv", RTL / "walk_dock_tree.sv", "bench.sv"],
                cwd=folder, check=True, timeout=30,
            )
            result = subprocess.run(
                ["vvp", "bench.vvp"], cwd=folder, text=True,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=30,
            )
            self.assertEqual(result.returncode, 0, result.stdout)
            self.assertIn("PASS actuator expiry and timing votes", result.stdout)
