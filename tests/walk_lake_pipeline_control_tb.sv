// Exercise the serial loader, lap reservation, held spans and local barriers.
// Test stimuli describe logical replies and optional handshaking faults only.
`include "walk_lake_pipeline_stages.svh"
module walk_lake_pipeline_control_tb #(parameter integer DATA_PHASE=5);
    reg clk=0,rst=0,load=0,din=0,abort_in=0,advance=0,basis=0;
    reg [9:0] advance_rows=0;
    reg station_valid=0,station_accepted=0,station_exhausted=0;
    wire valid,fault,done,aborted,exhausted;
    wire [5:0] stage;
    wire [3:0] req,data_phase,station_req;
    wire [31:0] now;
    wire [1:0] leg,limit;
    wire first,read_y,is_h,last,inverse,prefetch,station_start,station_active,buffered;
    wire [10:0] remaining,stage_left;
    walk_lake_pipeline_control #(.DATA_PHASE(DATA_PHASE)) dut(.*);

    task tick;
        begin #1; clk=1; #1; clk=0; #1; end
    endtask

    reg [1023:0] path;
    reg [1023:0] wire_image;
    reg [31:0] attempts;
    reg [15:0] bases;
    integer fd,task_id=0,mode,bits,i,cycles,trial,needed,budget;
    reg [127:0] held;
    wire [127:0] command={valid,stage,req,now,leg,first,read_y,is_h,last,
        inverse,prefetch,data_phase,remaining,stage_left,station_active,buffered,limit,station_req};
    initial begin
        if(!$value$plusargs("INPUT=%s",path)) $fatal(1,"no path");
        fd=$fopen(path,"r");
        if(!fd) $fatal(1,"no stimuli");
        while($fscanf(fd,"%d %d %h %h %h",mode,bits,wire_image,attempts,bases)==5) begin
            rst=1; tick(); rst=0;
            load=1;
            for(i=bits-1;i>=0;i=i-1) begin
                din=wire_image[i];
                tick();
                if(valid || station_start || now!=0) $fatal(1,"early issue");
            end
            load=0; tick(); tick();
            if(mode==0) begin
                if(fault!==1 || valid || station_start || now!=0)
                    $fatal(1,"unsafe program %0d",task_id);
            end else begin
                for(cycles=0;!done && !fault && cycles<200000;cycles=cycles+1) begin
                    if(station_start) begin
                        if(valid || now%128 || station_active || buffered || !limit)
                            $fatal(1,"wrong start");
                        needed=attempts[2*station_req+:2];
                        budget=limit;
                        trial=1;
                        $display("S %0d %0d %0d",station_req,now,limit);
                        tick();
                    end else if(station_active && !valid) begin
                        // A delayed verdict must stop both lanes.
                        held=command;
                        repeat(2) tick();
                        if(held!==command || now%128) $fatal(1,"verdict race");
                        station_valid=1;
                        station_accepted=trial==needed;
                        station_exhausted=!station_accepted && trial==budget;
                        if(mode==4) station_exhausted=1;
                        if(mode==5) abort_in=1;
                        $display("V %0d %0d %0d %0d",station_req,now,
                                 station_accepted,station_exhausted);
                        tick();
                        station_valid=0; station_accepted=0; station_exhausted=0;
                        abort_in=0;
                        trial=trial+1;
                    end else if(valid) begin
                        if(first && stage!=`BP_SUPPLY)
                            $display("A %0d %0d %0d %0d %0d %0d %0d %0d",req,stage,
                                     now,stage_left,leg,inverse,last,read_y);
                        held=command;
                        if(cycles%3==0) tick();
                        if(held!==command) $fatal(1,"moved during hold");
                        basis=bases[req];
                        advance_rows=remaining==0 ? 0 : mode==2 ? 1 :
                                     remaining>1022 ? 1022 : remaining;
                        if(mode==3) advance_rows=remaining+1;
                        advance=1; tick(); advance=0; advance_rows=0;
                    end else tick();
                end
                if(!done && !fault) $fatal(1,"stuck %0d",task_id);
                if(valid || station_start) $fatal(1,"activity after stop");
            end
            $display("D %0d %0d %0d %0d %0d",now,done,fault,aborted,exhausted);
            task_id=task_id+1;
        end
        $fclose(fd);
    end
endmodule
