"""Directed tests for final packet and early selector deadlines."""
from pathlib import Path
from shutil import which
from subprocess import run
from tempfile import TemporaryDirectory
import unittest


RTL = Path(__file__).resolve().parents[1]/"rtl/walk_stream_receiver.sv"
BENCH = """
module bench;
    logic clk=0, rst=1, ce=0, commit=0, overflow=0, pending=0;
    logic [5:0] active=63, retired=63;
    logic [7:0] step=0;
    logic [2:0] releases=0;
    logic [35:0] times=0;
    logic [125:0] delta=0;
    wire [41:0] correction;
    wire [2:0] correction_valid,t_correction,t_correction_valid;
    wire fault;
    walk_stream_receiver dut(.*);

    task automatic tick;
        #1 clk=1;
        #1 clk=0;
        #1;
    endtask
    function automatic [41:0] slot(input integer lap,input [13:0] word);
        slot=0;
        slot[(lap%3)*14+:14]=word;
    endfunction
    function automatic is_t(input integer lap);
        is_t=lap>=2 && lap<=30 && lap%2==0;
    endfunction

    // Leave one level exactly one epoch behind. Hold ce low even
    // though step already marks a consuming comparison.
    task automatic wait_for_level(input integer cut,input integer level);
        ce=0; releases=7; delta=0;
        times[11:0]=cut;
        times[23:12]=cut;
        times[35:24]=cut/2;
        times[12*level+:12]=times[12*level+:12]-1;
        tick();
        if (fault || (commit ? correction_valid : t_correction_valid)!==0)
            $fatal(1,"premature decision cut %d level %d",cut,level);
        // This release will arrive on the consuming edge. Poison one
        // unasserted input to detect accidental XOR from inactive levels.
        ce=1;
        releases=1<<level;
        times[12*level+:12]=times[12*level+:12]+1;
        delta[42*((level+1)%3)+:42]='1;
    endtask

    task automatic expect_fault;
        #1;
        if ({fault,correction_valid,t_correction_valid}!==7'b1000000)
            $fatal(1,"missing immediate fault");
        tick();
        overflow=0; pending=0; commit=0; ce=0;
        releases=7; times='1; delta=0;
        tick();
        if ({fault,correction_valid,t_correction_valid}!==7'b1000000)
            $fatal(1,"fault did not stick");
        rst=1; tick();
        if (fault!==0) $fatal(1,"reset failed");
        $display("verified fault");
        $finish;
    endtask

    integer mode,lap,s,level,packets=0,selectors=0;
    logic [13:0] want;
    initial begin
        if (!$value$plusargs("mode=%d",mode)) $fatal(1,"missing mode");
        tick();
        rst=0;
        if (mode==3 || mode==4) begin
            overflow=mode==3;
            pending=mode==4;
            expect_fault();
        end
        // One idle traversal, 35 active laps and the seven PARK rows.
        // Every lane is reused repeatedly, including selector flips
        // in both directions and simultaneous old/new packet deltas.
        for (lap=-1;lap<=35;lap=lap+1) begin
            retired=active;
            for (s=0;s<112;s=s+1) begin
                step=s;
                active=lap<0 ? 63 : lap==35 ? (s<7 ? 23 : 63) :
                       lap==0 ? 14 : lap==34 ? 18 : is_t(lap) ? 22 : 25;
                ce=1; commit=lap>0 && s==49;
                releases=0; times='x; delta='x;
                if (lap>=0 && lap<35 && s==0) begin
                    ce=0; releases=7;
                    times[11:0]=112*lap;
                    times[23:12]=112*lap;
                    times[35:24]=56*lap;
                    delta[41:0]=slot(lap,lap+1);
                    delta[83:42]=slot(lap,14'h100);
                    delta[125:84]=slot(lap,is_t(lap) && !lap[1] ? 14'h400 : 0);
                    tick();
                    ce=1; releases=0; delta='x;
                end
                if (commit) begin
                    level=lap%3;
                    wait_for_level(lap==35 ? 3926 : 112*lap+8,level);
                    delta[42*level+:42]=slot(lap-1,14'h2000) |
                                        (lap<35 ? slot(lap,14'h80) : 0);
                    if (mode==1 && lap==2) begin releases=0; expect_fault(); end
                    want=14'h2100 | lap;
                    if (lap>1) want=want | 14'h80;
                    if (is_t(lap-1) && ((lap-1)&2)) want=want | 14'h400;
                    #1;
                    if (correction_valid!==7 || correction!=={3{want}})
                        $fatal(1,"packet %0d expected %h got %h",lap-1,want,correction);
                    packets=packets+1;
                end
                if (is_t(lap) && s==93) begin
                    level=lap%3;
                    wait_for_level(112*lap+18,level);
                    delta[42*level+:42]=slot(lap,14'h400);
                    if (mode==2) begin releases=0; expect_fault(); end
                    #1;
                    if (t_correction_valid!==7 || t_correction!=={3{lap[1]}})
                        $fatal(1,"selector %d",lap);
                    selectors=selectors+1;
                end
                tick();
                if (fault!==0) $fatal(1,"unexpected fault at %d %d",lap,s);
            end
        end
        if (packets!=35 || selectors!=15) $fatal(1,"missed decision");
        $display("verified deadlines");
        $finish;
    end
endmodule
"""


@unittest.skipUnless(which("iverilog") and which("vvp"), "requires Icarus")
class StreamReceiverTests(unittest.TestCase):
    def test_deadlines(self):
        with TemporaryDirectory() as tmp:
            Path(tmp,"bench.sv").write_text(BENCH)
            run(["iverilog","-g2012","-Wall","-s","bench","-o","sim",RTL,"bench.sv"],
                cwd=tmp,check=True)
            cases = ("on_time","late_packet","late_selector","overflow","pending")
            for mode,name in enumerate(cases):
                with self.subTest(case=name):
                    result = run(["vvp","sim",f"+mode={mode}"],cwd=tmp,text=True,
                                 capture_output=True,timeout=15)
                    self.assertEqual(result.returncode,0,result.stdout + result.stderr)
                    self.assertIn("verified fault" if mode else "verified deadlines",result.stdout)
