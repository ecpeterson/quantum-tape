// Drive only external pins. Report the settled issue after every non-load
// edge, including the one which commits the full sequence.
module walk_lake_program_tb #(parameter CULTIVATION=0);
    reg clk=0, rst, load, din, advance, abort, head_in, mid_in;
    reg [3:0] checks_in;
    wire ready, fault, done, exhausted, aborted;
    wire [3:0] req, pc, regs, checks, mid;
    wire [1:0] mid_dest;
    wire [5:0] block_index;
    wire [1:0] attempt;
    wire [4:0] route;
    wire inverse, is_last, head, head_valid, check_valid;
    wire [1:0] cultivation_limit;
    walk_lake_program #(.CULTIVATION(CULTIVATION)) dut(.*);
    reg [10:0] pins;
    integer fd, n;
    string path;
    initial begin
        if(!$value$plusargs("INPUT=%s",path)) $fatal(1,"missing stimulus");
        fd=$fopen(path,"r");
        if(!fd) $fatal(1,"failed to open stimulus");
        while(!$feof(fd)) begin
            n=$fscanf(fd,"%b",pins);
            if(n==1) begin
                {mid_in,rst,load,din,advance,abort,head_in,checks_in}=pins;
                #1; clk=1; #1; clk=0;
                if(load && ready) $fatal(1,"issued before end of frame");
                if(!rst && !load)
                    $display("P %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d",
                             ready,fault,done,exhausted,aborted,req,attempt,block_index,
                             pc,regs,route,inverse,is_last,head_valid,head,check_valid,checks,mid,mid_dest);
            end else if(!$feof(fd)) $fatal(1,"bad stimulus");
        end
        $fclose(fd);
        $finish;
    end
endmodule
