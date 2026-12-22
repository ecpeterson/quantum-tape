module walk_lake_layers_tb #(parameter ROM_FILE="build/walk_lake_layers.hex");
    reg clk=0, rst=1, begin_block=0, next_layer=0;
    reg [5:0] block_index;
    reg [4:0] route;
    reg head, prefetched, dock, inverse, cultivated=0;
    reg [3:0] checks;
    reg [83:0] signs;
    wire [3:0] factory_id, count;
    wire valid, early, finished;
    wire [1:0] kind;
    wire [95:0] ops;
    wire [13:0] factory_signs;
    wire [10:0] data_signs;
    wire [83:0] clear_mask;
    walk_lake_layers #(.ROM_FILE(ROM_FILE)) dut(.*);
    integer fd, n, start_block, step_layer;
    string path;
    task tick;
        begin #1; clk=1; #1; clk=0; end
    endtask
    initial begin
        if(!$value$plusargs("INPUT=%s",path)) $fatal(1,"missing stimulus");
        fd=$fopen(path,"r");
        if(!fd) $fatal(1,"cannot open stimulus");
        tick();
        rst=0;
        while(!$feof(fd)) begin
            n=$fscanf(fd,"%d %d %d %d %d %d %d %d %d %h",
                      start_block,step_layer,block_index,route,head,checks,prefetched,dock,inverse,signs);
            if(n==10) begin
                if(start_block) begin
                    begin_block=1;
                    tick();
                    begin_block=0;
                end
                #1;
                $display("L %h %h %h %h %h %h %h %h",factory_id,{finished,early,valid},
                         kind,count,ops,factory_signs,data_signs,clear_mask);
                if(step_layer) begin
                    next_layer=1;
                    tick();
                    next_layer=0;
                end
            end else if(!$feof(fd)) $fatal(1,"invalid stimulus");
        end
        $fclose(fd);
        $finish;
    end
endmodule
