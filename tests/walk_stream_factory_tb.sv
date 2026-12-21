// The template file and counters below are assertions only. The DUT
// receives raw reports, start, and answers to its geometry lookups.
module bench;
    localparam integer D=20,L=3,IDS=IDS_PARAM,WORDS=WORDS_PARAM;
    reg clk=0,rst=1,din=0;
    reg [506:0] bits=0, reports[0:3926];
    reg [5:0] template_id[0:35];
    wire [19:0] xy_addr;
    reg [11:0] xy_data, xy[0:IDS-1];
    reg [19:0] page[0:IDS-1];
    reg [173:0] pipeline[0:2];
    wire [173:0] rom_data=pipeline[2];
    wire [77:0] rom_addr;
    wire [2:0] rom_en,source_j;
    wire [5:0] phase,active,retired;
    wire [7:0] step;
    wire ce,commit,start_j,fault,dout,frame_done;
    wire [4:0] frame_x,frame_z;
    wire [13:0] raw,signs;
    wire [97:0] site_use,site_join;
    integer reads[0:2];
    walk_stream_factory dut(.*);
`ifdef WALK_RESIDENT
    integer installations=0;
    always @(posedge clk) if(!rst) begin
        if (dut.install) begin
            if (installations>=36 || dut.template_code!==template_id[installations])
                $fatal(1,"unexpected install %d",installations);
            installations=installations+1;
        end
        for(integer j=0;j<3;j=j+1)
            reads[j]<=reads[j]+dut.rom_en[j*4]+dut.rom_en[j*4+1]
                             +dut.rom_en[j*4+2]+dut.rom_en[j*4+3];
    end
`else
    BANK_DECLARATIONS
    always @(posedge clk) begin
        xy_data<=xy[xy_addr];
        pipeline[1]<=pipeline[0];
        pipeline[2]<=pipeline[1];
        BANK_READS
    end
`endif
    integer t,p,k,rows=0,uses=0;
    reg [3:0] reply=0;
    reg latch,drained=0;
    initial begin
`ifndef WALK_RESIDENT
        $readmemh("xy.hex",xy);
        $readmemh("page.hex",page);
`endif
        $readmemh("reports.hex",reports);
        $readmemh("templates.hex",template_id);
        for (k=0;k<3;k=k+1) begin reads[k]=0; pipeline[k]=0; end
        repeat (3) begin #1 clk=1; #1 clk=0; end
        rst=0;
        for (t=0;t<37*112+4;t=t+1) begin
            din=t==0;
            for (p=0;p<64;p=p+1) begin
                bits=p==5 && t>=112 && t<112+3927 ? reports[t-112] : 0;
                #1;
                if (phase!==p || ce!==(p==5) || fault!==0)
                    $fatal(1,"control t=%d p=%d decoder=%b",t,p,dut.decode_fault);
                if (ce) begin
                    if (step!==t%112) $fatal(1,"step");
                    if (t>=112 && t<112+3927 && active!==template_id[t/112-1])
                        $fatal(1,"branch mismatch at %d",t);
                    if (active==22 && step==93)
                        $display("early %0d %0d",t,dut.t_correction);
                    if (start_j) $display("launch %0d %0d",t,source_j);
                    uses=uses+$countones(site_use);
                    if (site_join!==(active==31 || active==16 ? site_use : 98'd0))
                        $fatal(1,"dock disagrees with template");
                end
                if (dut.row_valid) begin
                    if (dut.row_ready!==1 || t!=112+rows || (^dut.row_hits)===1'bx)
                        $fatal(1,"row %d",rows);
                    if (|dut.row_hits) for (k=0;k<400;k=k+1)
                        if (dut.row_hits[k]) $display("hit %0d %0d",rows,dut.row_base+k);
                    rows=rows+1;
                end
                if (dut.out_valid && dut.out_last) drained=1;
                latch=ce && commit;
                if (latch) $display("packet %0d %0d %0d %0d",t,retired,raw,signs);
                clk=1; #1 clk=0;
                if (latch) $display("frame %0d %0d",frame_x,frame_z);
                if (p==5 && t>=37*112) reply={reply[2:0],dout};
            end
        end
        if (dut.row_base!==IDS-48 || rows!=3927 || !drained) $fatal(1,"incomplete stream");
`ifdef WALK_RESIDENT
        if (installations!=36) $fatal(1,"missing install");
`endif
        $display("final %0d %0d %0d %0d %0d %0d %0d",reply,frame_done,fault,uses,reads[0],reads[1],reads[2]);
        $finish;
    end
endmodule
