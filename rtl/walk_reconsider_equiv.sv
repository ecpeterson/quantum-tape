// Compare a d=7 coarse Yosys netlist with the RTL on a short, deterministic
// sequence. The supplied ROM wrappers use the netlist's own addresses.
// This is a simulation check, not an exhaustive equivalence proof.
module bench;
    logic fast=0, rst=1, start=0;
    logic [5:0] op, following;
    logic [7:0] row;
    logic [575:0] hits;
    wire busy, valid, failed;
    wire [13:0] correction;
    orig_reconsider reference(.*);
    wire busy2, valid2, failed2;
    wire [13:0] correction2;
    walk_reconsider converted(
        .busy(busy2), .valid(valid2), .failed(failed2), .correction(correction2), .*
    );
    integer i, j, total=0, active=0;
    task tick;
        begin
            #1 fast=1; #1 fast=0; #1;
            if ((^{busy,valid,failed,correction}) === 1'bx ||
                {busy,valid,failed,correction} !== {busy2,valid2,failed2,correction2})
                $fatal(1,"output mismatch at row %d / clk %d",i,total);
            total=total+1;
        end
    endtask
    initial begin
        tick(); rst=0;
        // INIT, CX0, XC1 and the first seven rows of SWAP1. Include
        // neighboring hits and detector pairs across the three handoffs.
        for (i=0;i<343;i=i+1) begin
            case(i/112)
                0: begin op=14; following=1; end
                1: begin op=1; following=6; end
                2: begin op=6; following=10; end
                3: begin op=10; following=11; end
            endcase
            row=i%112;
            if(row<50) following=63;
            hits=0;
            if(i%9==0 || row>=110 || row<3) hits[(19*i+11)%48]=1;
            if(i%47==16) hits[25:20]=6'b111111;
            if(i%31==0) hits[31:0]=32'h3192705a;
            start=1; tick(); start=0;
            j=0;
            while(busy && j<20000) begin
                tick();
                j=j+1;
            end
            if(j==20000 || failed) $fatal(1,"control error at row %d",i);
            // The discarded low occupancy lane expires on the next shift.
            if((^{reference.packet,reference.occupied[4095:512]}) === 1'bx ||
               reference.packet!==converted.packet ||
               reference.occupied[4095:512]!==converted.occupied[4095:512])
                $fatal(1,"state mismatch at row %d",i);
            if(valid !== (i%112==6 && i>=112)) $fatal(1,"wrong rotation at %d",i);
            if(valid) active=active+1;
        end
        $display("passed %0d %0d %0d",i,total,active);
        $finish;
    end
endmodule
