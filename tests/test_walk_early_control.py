"""Fault containment and transfer timing for the resident 35-lap controller.

The synthetic meter emits a chosen parity on row 8 and fills the remaining
packet on row 111. The physical-meter replay separately exercises the full
detector and parity expressions against captured measurement records.
"""
from importlib.util import find_spec
from pathlib import Path
from random import Random
from shutil import which
import subprocess
import tempfile
import unittest


HAVE = (all(find_spec(pkg) for pkg in ("numpy", "stim", "pymatching"))
        and which("iverilog") and which("vvp"))
YOSYS = which("yosys") or which("yowasp-yosys")
if HAVE:
    from php.walk_blind import _signs
    from php.walk_bus import opcode
    from php.walk_factory import Controller
    from php.walk_program import early_y_program, split_action


RTL = Path(__file__).resolve().parents[1] / "rtl" / "walk_early_control.sv"


def _stimuli(accept):
    rng = Random(775)
    ctl = Controller()
    for lap in early_y_program():
        op = ctl.choose(lap.name)
        key = (op, lap.source, lap.wait_for)
        decoded = rng.getrandbits(10)
        if op == "T":
            decoded |= rng.getrandbits(1) << 10 | rng.getrandbits(1) << 13
        elif split_action(op)[0] == "S":
            decoded |= rng.getrandbits(1) << 10
        elif op == "CHECK":
            decoded |= ((ctl.z >> 1) ^ (decoded >> 6) ^ (0 if accept else 10)) << 10
        elif op in ("WAIT", "ACCEPT", "REJECT"):
            decoded &= 33
        ctl.latch(op, _signs(key, [(decoded >> i) & 1 for i in range(14)]))
        word = opcode("WAIT_OUT" if lap.wait_for else "T+Y" if lap.source else op)
        corr = rng.getrandbits(14)
        yield (word, decoded ^ corr, corr, ctl.x, ctl.z, ctl.need_s or 0, ctl.checks or 0)
    assert bool(ctl.checks) != accept


BENCH = r"""
module walk_meter (
    input wire clk, rst, valid,
    input wire [5:0] code, input wire [7:0] step, input wire [506:0] bits,
    output wire [575:0] detectors, output logic [13:0] packet, output wire [15:0] count
);
    assign count = 288;
    assign detectors = 0;
    always_ff @(posedge clk) begin
        if (rst) packet <= 0;
        else if (valid) packet <= (step == 0 ? 14'b0 : packet) ^ bits[13:0];
    end
endmodule

module bench;
    logic clk=0, rst, ce, din;
    logic [506:0] bits;
    logic [41:0] correction;
    logic [2:0] correction_valid, t_correction, t_correction_valid, flip_lane;
    wire [2:0] source_j, lane_fault, dock_en;
    wire [23:0] dock_step;
    wire start_j, disagree, commit, fault, done, frame_done, dout, dispatch;
    wire [5:0] code, active, measured, retired;
    wire valid, event_valid;
    wire [7:0] step, measured_step;
    wire [575:0] events;
    wire [15:0] event_count;
    wire [13:0] raw, signs;
    wire [4:0] frame_x, frame_z;
    wire [3:0] checks;
    wire need_s, accept;
    walk_early_control dut(.*);
    integer word [0:36], pkt [0:36], corr [0:36], x [0:36], z [0:36], need [0:36], chk [0:36];
    integer t, lap, r, i, mode, expected, commits, starts;
    logic strobe, latch, must_finish;
    logic [3:0] reply;
    task tick;
        begin #1; clk=1; #1; clk=0; end
    endtask
    initial begin
        word[0]=63; word[36]=63;
        for(i=1; i<=35; i=i+1) begin
            if ($fscanf(32'h80000000,"%d %d %d %d %d %d %d",
                    word[i],pkt[i],corr[i],x[i],z[i],need[i],chk[i])!=7) $fatal(1,"input");
        end
        // 0 clean, 1 corrected single-lane faults, 2 no early answer,
        // 3 late contradiction, 4 missing full packet, 5 no start.
        // 6..8 each clamp one entire state bank and its J output for
        // the full job. Other lanes must survive even on CHECK and EXIT.
        for(mode=0; mode<9; mode=mode+1) begin
            rst=1; ce=0; tick(); rst=0;
            must_finish=mode<=1 || mode>=6;
            case(mode)
                6: begin force dut.a='1; force dut.lanes[0].lane.j=1; end
                7: begin force dut.b='0; force dut.lanes[1].lane.j=0; end
                8: begin force dut.c='1; force dut.lanes[2].lane.j=1; end
            endcase
            commits=0; starts=0; reply=0;
            for(t=0; t<37*112+4; t=t+1) begin
                lap=t/112; r=t%112;
                ce=1; din=t==0 && mode!=5;
                bits=0; correction='x; correction_valid=0;
                t_correction='x; t_correction_valid=0; flip_lane=0;
                if(lap>=1 && lap<=35) begin
                    if(r==8) bits=pkt[lap] & 1024;
                    if(r==111) bits=pkt[lap] & ~1024;
                    if(word[lap]==22 && r==93) begin
                        t_correction={3{corr[lap][10]}};
                        t_correction_valid=7;
                        if(mode==1) t_correction[1]=~t_correction[1];
                        if(mode==2 && lap==3) t_correction_valid=0;
                    end
                    if(word[lap]==22 && r==94 && mode==1) flip_lane=1;
                end
                if(lap>=2 && lap<=36 && r==49) begin
                    correction={3{corr[lap-1][13:0]}};
                    correction_valid=7;
                    if(mode==1) correction[2*14+4]=~correction[2*14+4];
                    if(mode==3 && lap==4) correction=correction ^ {3{14'd1024}};
                    if(mode==4 && lap==4) correction_valid=0;
                end
                #1; strobe=start_j; latch=commit;
                if(must_finish) begin
                    if(strobe!==(active==22 && r==95)) $fatal(1,"wrong strobe %0d",t);
                    for(i=0;i<3;i=i+1) if(i!=mode-6) begin
                        if(dock_en[i]!==(active==16 || active==17 || active==29 || active==31))
                            $fatal(1,"dock enable %0d",t);
                        // A forced register retains its bad value through
                        // the next enabled write. Only that lane may lag.
                        if(dock_step[8*i+:8]!==step && !(mode==1 && i==0 && lap==3 && r==94))
                            $fatal(1,"dock step %0d",t);
                    end
                    if(strobe) begin
                        starts=starts+1;
                        expected=word[lap+1]==31 || word[lap+1]==16 ? 7 : 0;
                        if(mode==1) expected=expected ^ 1;
                        if(mode>=6) expected[mode-6]=(mode!=7);
                        if(source_j!==expected) $fatal(1,"source %0d",t);
                    end
                    if(r==93 && active==22 && mode==1 && lap==3)
                        force dut.lanes[0].lane.stored.step = 8'd71;
                    // Once the receiver has installed the command, even
                    // overwriting the old source latches cannot change
                    // the check against what was actually dispatched.
                    if(mode==1 && lap==4 && r==49) begin
                        if(word[4]==31) force dut.source_j=3'b000;
                        else force dut.source_j=3'b111;
                    end
                end
                tick();
                if(r==93 && active==22 && mode==1 && lap==3)
                    release dut.lanes[0].lane.stored.step;
                if(mode==1 && lap==4 && r==49) release dut.source_j;
                if(must_finish) begin
                    if(fault!==0 || done!==(t>=36*112) || frame_done!==(t>=36*112+49))
                        $fatal(1,"fault or done %0d",t);
                    if(dispatch!==(lap<35 && r==(word[lap]==22 ? 95 : 50)))
                        $fatal(1,"dispatch %0d",t);
                    if(dispatch && code!==word[lap+1]) $fatal(1,"code %0d",t);
                    if(latch) begin
                        commits=commits+1;
                        i=lap-1;
                        if(frame_x!==x[i] || frame_z!==z[i] || checks!==chk[i] ||
                           need_s!==need[i] || raw!==pkt[i] || signs!==(pkt[i] ^ corr[i]))
                            $fatal(1,"commit %0d mode %0d",i,mode);
                    end
                end
                if(t>=37*112) reply={reply[2:0],dout};
                else if(dout!==0) $fatal(1,"early reply");
                ce=0; repeat(3) tick();
            end
            if(must_finish) begin
                if(commits!=35 || starts!=15 || disagree!==(mode!=0)) $fatal(1,"count");
                if(reply!=={1'b1,chk[35]==0,x[35][0],z[35][0]}) $fatal(1,"reply");
            end else if(fault!==1 || reply!==0) $fatal(1,"missed error %0d",mode);
            case(mode)
                6: begin release dut.a; release dut.lanes[0].lane.j; end
                7: begin release dut.b; release dut.lanes[1].lane.j; end
                8: begin release dut.c; release dut.lanes[2].lane.j; end
            endcase
        end
        $display("ok");
    end
endmodule
"""


@unittest.skipUnless(HAVE, "requires walking packages and Icarus")
class TestEarlyControl(unittest.TestCase):
    @unittest.skipUnless(YOSYS, "requires Yosys")
    def test_synthesized_bank_width(self):
        # A packed struct in an unpacked array elaborated as three bits
        # with one front end. Both RTL simulation and check -assert passed.
        # Run the synthesized controller through one full decision instead.
        probe = r"""
        module probe;
            logic clk=0, rst=1;
            wire [7:0] step;
            wire [5:0] code;
            wire dispatch, fault;
            walk_early_control dut (
                .clk(clk), .rst(rst), .din(1'b1), .ce(1'b1), .bits(507'd0),
                .correction(42'd0), .correction_valid(3'b111),
                .t_correction(3'b101), .t_correction_valid(3'b111),
                .flip_lane(3'b0), .step(step), .code(code),
                .fault(fault), .dispatch(dispatch)
            );
            integer t;
            initial begin
                #1 clk=1; #1 clk=0; rst=0;
                for(t=0; t<=3*112+95; t=t+1) begin
                    if(step!==t%112 || fault!==0) $fatal(1,"phase %0d",t);
                    #1 clk=1; #1 clk=0;
                end
                if(dispatch!==1 || code!==31) $fatal(1,"S+NARROW");
            end
        endmodule
        """
        with tempfile.TemporaryDirectory() as folder:
            src = BENCH.split("module bench;")[0] + RTL.read_text()
            Path(folder, "lanes.sv").write_text(src)
            Path(folder, "probe.sv").write_text(probe)
            subprocess.run([YOSYS, "-q", "-p",
                            "read_verilog -sv lanes.sv; hierarchy -top walk_early_control; "
                            "proc; opt; check -assert; write_verilog -noattr out.v"],
                           cwd=folder, check=True)
            subprocess.run(["iverilog", "-g2012", "-s", "probe", "-o", "sim",
                            "out.v", "probe.sv"], cwd=folder, check=True)
            subprocess.run(["vvp", "sim"], cwd=folder, check=True)

    def test_triplicated_job(self):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "test.sv").write_text(BENCH)
            subprocess.run(["iverilog", "-g2012", "-s", "bench", "-o", "sim", RTL, "test.sv"],
                           cwd=folder, check=True)
            for accept in (True, False):
                words = list(_stimuli(accept))
                self.assertEqual(len(words), 35)
                self.assertTrue({29, 31} <= {op[0] for op in words})
                run = subprocess.run(["vvp", "sim"], cwd=folder, text=True, capture_output=True,
                                     input="".join(" ".join(map(str, w)) + "\n" for w in words))
                self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
                self.assertIn("ok", run.stdout)
