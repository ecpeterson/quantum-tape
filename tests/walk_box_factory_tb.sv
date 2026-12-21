// Only the physical reports are read from a file. All template selections,
// correction words, lane decisions and frame changes happen in hardware.
module bench;
    reg clk=0, rst=1, din=0;
    reg [506:0] bits=0, rom[0:3926];
    wire [2:0] phase, source_j;
    wire ce, fault, dout, frame_done, commit, start_j;
    wire [5:0] active, retired;
    wire [7:0] step;
    wire [4:0] frame_x, frame_z;
    wire [13:0] raw, signs;
    wire [97:0] site_use, site_join;
    wire [1791:0] reset_x, reset_z, seed, check_x, cx_se, cx_sw, cx_ne, cx_nw, meas_x, meas_z;
    walk_box_factory dut(.*);
    integer t, p, uses=0, launches=0, commits=0;
    reg [3:0] reply=0;
    reg latch, failed=0;
    initial begin
        $readmemh("reports.hex",rom);
        repeat (2) begin #1 clk=1; #1 clk=0; end
        rst=0;
        for (t=0;t<37*112+4;t=t+1) begin
            din=t==0;
            for (p=0;p<8;p=p+1) begin
                bits=p==5 && t>=112 && t<112+3927 ? rom[t-112] : 0;
                #1;
                if (phase!==p || ce!==(p==5)) $fatal(1,"clock framing");
                if (fault!==0 && !failed) begin
                    failed=1;
                    $display("fault %0d %0d %0d %0d",t,p,dut.invalid,dut.control_fault);
                end
                if (p==0 && !failed && (|seed)!==(step==0 && active==22))
                    $fatal(1,"T preparation");
                if (p==5) begin
                    if (step!==t%112) $fatal(1,"step");
                    if (step==0) $display("lap %0d %0d",t/112,active);
                    if (start_j) begin
                        $display("launch %0d %0d",t,source_j);
                        launches=launches+1;
                    end
                    if (active==22 && step==93)
                        $display("early %0d %0d %0d",t,dut.t_mask,dut.t_ok);
                    if (|site_use) begin
                        uses=uses+$countones(site_use);
                        if (!failed && site_join!==(active==31 || active==16 ? site_use : 98'd0))
                            $fatal(1,"seam disagrees with template");
                    end
                end
                if (dut.sample && dut.outside!==0)
                    $display("outside %0d %0d %0d %h %h",t,dut.measured,dut.measured_step,
                             dut.events,dut.wedge_hits);
                if (dut.head_send) $display("issue head %0d %0d",8*t+p,dut.head_hits);
                if (dut.narrow_send) $display("issue narrow %0d %0d",8*t+p,dut.narrow_hits);
                if (dut.joint_send) $display("issue joint %0d %0d",8*t+p,dut.joint_hits);
                if (dut.head_out) $display("result head %0d %0d %0d",8*t+p,dut.head_word,dut.head_more);
                if (dut.narrow_out) $display("result narrow %0d %0d %0d",8*t+p,dut.narrow_word,dut.narrow_more);
                if (dut.joint_out) $display("result joint %0d %0d %0d",8*t+p,dut.joint_word,dut.joint_more);
                latch=ce && commit;
                if (latch) begin
                    $display("packet %0d %0d %0d %0d",t,retired,raw,signs);
                    commits=commits+1;
                end
                clk=1; #1 clk=0;
                if (latch) $display("frame %0d %0d",frame_x,frame_z);
                if (p==5 && t>=37*112) reply={reply[2:0],dout};
            end
        end
        $display("final %0d %0d %0d %0d %0d %0d",reply,frame_done,fault,commits,launches,uses);
        $finish;
    end
endmodule
