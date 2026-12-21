// No instruction stream after the initial program. The input is the
// recorded, unstitched detector log plus raw parity taps in acquisition order.
module walk_pair_machine_tb;
    reg clk=0,rst=1,program_valid=0,din=0,load_hit=0,launch=0,meter_valid=0;
    reg [27:0] hit=0;
    reg [3:0] meter=0;
    reg [1:0] policy;
    reg [7:0] limit;
    wire [31:0] addr_a,addr_b;
    reg [127:0] data_a,data_b;
    wire need_meter,fault,done,exhausted,park_t,head_valid,check_valid,select_valid;
    wire branch,install,compare;
    wire [3:0] checks;
    wire [9:0] out_frame;
    wire [6:0] step;
    wire [5:0] lap;
    wire [27:0] xx,zz,prep_x,prep_z,read_x,read_z;
    wire [1:0] launch_y,load_y;
    wire [97:0] taps,fresh;
    wire [15:0] t,pending;
    wire [172:0] pins={park_t,load_y,launch_y,read_z,read_x,prep_z,prep_x,zz,xx};
    reg [172:0] previous;
    integer delay=-1,cycles=0,n,i,fd;
    reg relay_edge;
    reg [111:0] host;
    string rom,path;
    walk_pair_machine dut(.*);
    `include "walk_pair_grid_memory.svh"

    task tick;
        begin
            #1;
            if(!rst) begin
                if(fault!==0 || cycles>700000000)
                    $fatal(1,"machine error t=%0d state=%0d",t,dut.state);
                if(dut.valid) $display("B %0d %0d %0d %0d %0d %0d",t,dut.beat,
                                      dut.packet,dut.compute,dut.raw,dut.early);
                if(head_valid || select_valid) begin
                    $display("J %0d %0d",t,select_valid ? install : branch);
                    delay=0;
                end
                if(check_valid) $display("C %0d %0d",t,checks);
                if(compare) begin
                    if(step==0) $display("L %0d %0d",t,lap);
                    if(step==0 || previous!==pins) $display("P %0d %h",t,pins);
                    previous=pins;
                end
                // Trace only the terminal solve here. All earlier retired
                // corrections are compared at their B strobes.
                if(dut.terminal && dut.installed) $display("I %0d",dut.decoder.code);
                if(dut.terminal && dut.state==6) begin
                    if(dut.decoder.report_valid) $display("H %h %h",dut.decoder.report_id,dut.decoder.report_pos);
                    if(dut.decoder.event_kind)
                        $display("E %d %h %h %h",dut.decoder.event_kind,
                            dut.decoder.event_slots,dut.decoder.event_kind==3?134'd0:dut.decoder.event_a,
                            dut.decoder.event_kind==3?134'd0:dut.decoder.event_b);
                    if(dut.decoder.win)
                        $display("W %d %h %h %h %h",dut.decoder.radius,dut.decoder.key,
                            dut.decoder.members,dut.decoder.owners,dut.decoder.masks);
                end
            end
            relay_edge=dut.stations.relay_tick;
            clk=1; #1; clk=0; #1;
            if(delay>=0 && relay_edge) begin
                if(delay%4==3) $display("T %0d %0d %h %h",t-1,delay,fresh,taps&fresh);
                delay=delay==55 ? -1 : delay+1;
            end
            cycles=cycles+1;
        end
    endtask
    initial begin
        if(!$value$plusargs("GRID_ROM=%s",rom) || !$value$plusargs("INPUT=%s",path))
            $fatal(1,"missing image or log");
`ifdef VERILATOR
        if(grid_open(rom)!=1) $fatal(1,"cannot map geometry");
`endif
        fd=$fopen(path,"r");
        if(!fd || $fscanf(fd,"%h %d %d %d",host,limit,policy,n)!=4) $fatal(1,"bad log");
        tick(); rst=0; program_valid=1;
        for(i=111;i>=0;i=i-1) begin din=host[i]; tick(); end
        program_valid=0; load_hit=1;
        for(i=0;i<n;i=i+1) begin
            if($fscanf(fd,"%h",hit)!=1) $fatal(1,"missing report");
            tick();
        end
        load_hit=0; launch=1; tick(); launch=0;
        while(!done) begin
            if(need_meter) begin
                if($fscanf(fd,"%h",meter)!=1) $fatal(1,"missing tap");
                meter_valid=1;
            end
            tick();
            meter_valid=0;
        end
        if(fault!==0 || $fscanf(fd,"%h",meter)==1) $fatal(1,"bad end");
        $fclose(fd);
        if(exhausted) $display("X %0d",t);
        else $display("F %h",out_frame);
        $display("D %0d %0d %0d",t,pending,cycles);
        $finish(0);
    end
endmodule
