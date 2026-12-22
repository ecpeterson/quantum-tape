// Isolate a single accepted PORT block. The sequence ROM and the two
// consumers are checked separately. Here the real merge sequencer owns
// the countdown, packet inputs and every acquisition cut.
module walk_lake_flyby_control_tb #(
    parameter integer D=7, parameter ROM_FILE="walk_lake_layers.hex"
);
    reg clk=0,rst=1,row_valid=0,can_push=1,busy=0;
    reg [9:0] row_count;
    reg [83:0] signs;
    wire walk_lake_command cmd;
    walk_lake_control #(.D(D),.ROM_FILE(ROM_FILE)) dut(
        .clk(clk),.rst(rst),.load(1'b0),.din(1'b0),
        .row_valid(row_valid),.has_hits(1'b0),.row_count(row_count),
        .source_valid(1'b0),.source_signs(2'b0),.meter_valid(1'b0),
        .raw(4'b0),.busy(busy),.active(1'b0),.can_push(can_push),
        .rejected(1'b0),.signs(signs),.command(cmd)
    );
    task pulse;
        begin #1; clk=1; #1; clk=0; #1; end
    endtask
    integer fd,route,arrival,watch,before_tick,seed;
    initial begin
        fd=$fopen("cases.txt","r");
        if(!fd) $fatal(1,"missing test inputs");
        force dut.block_index=6'd34;
        force dut.checks=4'd0;
        force dut.ready=1;
        force dut.is_last=0;
        force dut.route=route;
        signs=0;
        while($fscanf(fd,"%d %d %d",route,arrival,seed)==3) begin
            rst=1; pulse(); rst=0;
            dut.now=arrival;
            watch=0;
            #1;
            while(dut.state!=dut.RETIRE) begin
                watch=watch+1;
                if(watch>300 || cmd.io_fault) $fatal(1,"PORT stuck");
                if(cmd.layer_start)
                    $display("L %0d %h %h %h",cmd.now,cmd.kind,cmd.count,cmd.ops);
                if(cmd.state==dut.PORT_WAIT && cmd.span>0) begin
                    if(cmd.enter || cmd.layer_start || cmd.settle || cmd.align_request)
                        $fatal(1,"layer issued during rendezvous");
                    $display("A %0d %0d",cmd.now,cmd.span);
                end
                if(cmd.row_ready) begin
                    before_tick=cmd.now;
                    row_count=cmd.span;
                    row_valid=1; can_push=0;
                    pulse();
                    if(cmd.now!==before_tick || cmd.accept) $fatal(1,"advanced on stall");
                    can_push=1;
                    pulse();
                    if(cmd.now!==before_tick+row_count) $fatal(1,"wrong row count");
                    row_valid=0; busy=1;
                    pulse();
                    if(cmd.layer_start || cmd.enter || cmd.settle)
                        $fatal(1,"advanced before service finished");
                    busy=0;
                end else if(cmd.settle) begin
                    signs={$random(seed),$random(seed),$random(seed)};
                    #1;
                    $display("F %0d %h %h %h %h",cmd.now,signs,dut.factory_delta,
                             dut.data_delta,cmd.clear_mask);
                    pulse(); signs=0;
                end else pulse();
                #1;
            end
            $display("P %0d %h %h",cmd.now,cmd.factory_packet,cmd.data_packet);
        end
        $finish(0);
    end
endmodule
