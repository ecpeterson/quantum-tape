// One line per clock. Record the command before the issue edge, and the
// new local state after it. Keep the oracle outside the simulated device.
module walk_pair_program_tb;
    reg clk=0, rst=1, load=0, din=0, issue=0;
    reg [5:0] lap=0;
    reg head_valid=0, branch=0, check_valid=0;
    reg [3:0] checks=0;
    wire loaded, execute, fault;
    wire [3:0] pc, regs;
    wire [15:0] word;
    walk_pair_program dut(.*);
    integer fd, n;
    string path;

    initial begin
        if(!$value$plusargs("INPUT=%s",path)) $fatal(1,"missing stimulus");
        fd=$fopen(path,"r");
        if(fd==0) $fatal(1,"cannot read stimulus");
        #1; clk=1; #1; clk=0; rst=0;
        while(!$feof(fd)) begin
            n=$fscanf(fd,"%d %d %d %d %d %d %d %d %d",
                      rst,load,din,issue,lap,head_valid,branch,check_valid,checks);
            if(n==9) begin
                #1;
                $write("P %0d %0d %0d %0d %0d %0d ",loaded,pc,word,regs,execute,fault);
                clk=1; #1; clk=0;
                load=0; issue=0; head_valid=0; check_valid=0;
                #1;
                $display("%0d %0d %0d %0d",loaded,pc,regs,fault);
            end else if(!$feof(fd)) $fatal(1,"invalid stimulus");
        end
        $fclose(fd);
        $finish;
    end
endmodule
