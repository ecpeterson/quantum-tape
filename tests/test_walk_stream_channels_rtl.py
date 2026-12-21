"""Synchronous channel ROM timing, with and without tail trimming."""
from pathlib import Path
from shutil import which
from subprocess import run
from tempfile import TemporaryDirectory
import unittest

RTL = Path(__file__).resolve().parents[1]/"rtl"

BENCH = """
module bench;
    localparam FAN=`F, TRIM=`CUT, N=FAN+1, ID=4, K=8, W=8, T=4;
    localparam SHIFT=$clog2(FAN);
    logic clk=0, rst=1, in_valid=0, in_end=0, in_last=0;
    logic [ID-1:0] in_id;
    wire [5:0] in_x=0, in_y=0;
    wire in_ready, out_valid, out_end, out_last;
    wire out_ready=1;
    wire [ID-1:0] out_id;
    wire [5:0] out_x, out_y;
    wire rom_en, commit, overflow;
    wire [ID+SHIFT-1:0] rom_addr;
    logic [W+ID+K:0] rom_data;
    wire [T-1:0] commit_time;
    wire [W-1:0] delta;
    wire [N-1:0] selected, occupied;
    wire [N*K-1:0] win_keys;
    walk_stream_channels #(.N(N),.ID(ID),.K(K),.W(W),.T(T),.FAN(FAN),
            .DEG(2),.SPAN(1),.TRIM(TRIM)) dut(.*);

    // Page i contains exactly i present entries. Each is a singleton
    // with a different key. Only the final entry wins and pays bit i-1.
    wire [ID-1:0] page=rom_addr>>SHIFT;
    wire [ID-1:0] idx=rom_addr&((1<<SHIFT)-1);
    wire [K-1:0] rank_key=16*page+FAN-idx-1;
    wire [W-1:0] cost=idx+1==page ? 1<<idx : 0;
    integer anchor=0, pos=0, commits=0, forwarded=0, cycles=0;
    always #1 clk=~clk;
    always @(posedge clk) begin
        cycles=cycles+1;
        if (cycles>200 || overflow) $fatal(1,"failed to drain");
        if (rom_en) begin
            if (page!==anchor || idx!==pos) $fatal(1,"wrong request %d %d",page,idx);
            rom_data<={idx<page,rank_key,page,cost};
            pos=pos+1;
            if (pos==FAN || (TRIM && pos==anchor+2)) begin
                anchor=anchor+1;
                pos=0;
            end
        end else begin
            if ((anchor!=0 || pos!=0) && anchor<N) $fatal(1,"gap in scan");
            rom_data<='x;
        end
        if (commit) begin
            commits=commits+1;
            if (anchor!=N || commit_time!==0 || delta!==((1<<FAN)-1) ||
                selected!==(1<<N)-2) $fatal(1,"bad winners");
            for (integer i=1; i<N; i=i+1)
                if (win_keys[i*K+:K]!==16*i+FAN-i) $fatal(1,"wrong key %d",i);
        end
        if (out_valid) begin
            if (!out_end) begin
                if (out_id!==0) $fatal(1,"wrong survivor");
                forwarded=forwarded+1;
            end else begin
                if (!out_last || commits!=1 || forwarded!=1) $fatal(1,"bad boundary");
                $display("passed");
                $finish;
            end
        end
    end
    initial begin
        repeat(2) @(negedge clk);
        rst=0;
        in_valid=1;
        for (integer hit=0; hit<N; hit=hit+1) begin
            if (!in_ready) $fatal(1,"unexpected input stall");
            in_id=hit;
            @(negedge clk);
        end
        in_end=1;
        in_last=1;
        @(negedge clk);
        in_valid=0;
    end
endmodule
"""


@unittest.skipUnless(which("iverilog") and which("vvp"), "requires Icarus")
class ChannelRTLTests(unittest.TestCase):
    def test_dense_pages(self):
        for fan in (1,5,8):
            for trim in (0,1):
                with self.subTest(fan=fan,trim=trim), TemporaryDirectory() as tmp:
                    Path(tmp,"bench.sv").write_text(BENCH)
                    run(["iverilog","-g2012","-s","bench","-o","sim",
                         f"-DF={fan}",f"-DCUT={trim}",RTL/"walk_stream_priority.sv",
                         RTL/"walk_stream_channels.sv","bench.sv"],cwd=tmp,check=True)
                    result = run(["vvp","sim"],cwd=tmp,text=True,capture_output=True,timeout=10)
                    self.assertEqual(result.returncode,0,result.stdout+result.stderr)
                    self.assertIn("passed",result.stdout)
