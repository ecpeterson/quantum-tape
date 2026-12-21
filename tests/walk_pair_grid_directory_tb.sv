// Probe the programmed directory using only branch bits and query vectors.
// No ports, coordinates, page pointers or template codes enter as stimulus.
module walk_pair_grid_directory_tb #(
    parameter integer D=7, PERIOD=56
);
    reg clk=0,rst=1,install=0,choice=0,req=0;
    reg [15:0] through=0,idx=0;
    reg [2:0] op=0;
    reg [27:0] vid=0;
    wire installed,fault,ack,last,empty;
    wire [8:0] blocks;
    wire [3:0] code;
    wire [27:0] resolved;
    wire [47:0] pos;
    wire [9:0] raw_x;
    wire [133:0] item;
    wire [31:0] addr_a,addr_b;
    reg [127:0] data_a,data_b;
    walk_pair_grid #(.D(D), .PERIOD(PERIOD)) dut(.*);
    always @(posedge clk) begin
        data_a <= $grid_read(addr_a);
        data_b <= $grid_read(addr_b);
    end

    task tick;
        begin
            #1; clk=1; #1; clk=0; #1;
            if(fault!==0) $fatal(1,"directory error at block %d op %d ID %h",blocks,op,vid);
        end
    endtask

    task query;
        integer delay;
        begin
            req=1;
            for(delay=0; delay<8 && !ack; delay=delay+1) tick();
            if(ack!==1) $fatal(1,"query timeout");
            req=0;
        end
    endtask

    reg finished;
    integer n, count;
    initial begin
        tick();
        rst=0;
        while($fscanf('h80000000,"%d %h %d %d",op,vid,count,through)==4) begin
            if(op==6) begin
                choice=vid[0]; install=1;
                tick();
                if(!installed) $fatal(1,"install timeout");
                $display("I %h %h",blocks,code);
                install=0;
                tick();
            end else if(op==0) begin
                for(n=0; n<count; n=n+1) begin
                    query();
                    $display("C %h %h %h",resolved,pos,raw_x);
                    tick();
                    vid=vid+1;
                end
            end else if(op==5) begin
                idx=count;
                query();
                if(empty) $display("T 0");
                else $display("T %h",item);
                tick();
            end else begin
                idx=0;
                finished=0;
                while(!finished) begin
                    query();
                    if(!empty) $display("P %h",item);
                    finished=last;
                    tick();
                    if(idx==65535) $fatal(1,"unterminated page");
                    idx=idx+1;
                end
                $display("E");
            end
        end
        $display("D %h",blocks);
        $finish(0);
    end
endmodule

