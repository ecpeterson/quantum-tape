// Driven one uncompressed acquisition or clock hold at a time.
module walk_lake_seam_tb #(parameter integer D=7,SLOT=328);
    localparam integer G=$clog2(2*D+2),P=D+1;
    reg clk=0,rst=1,step=0,inhibit=0;
    reg [308:0] layers=0;
    reg [2:0] excluded=0;
    wire [2:0] isolated,bank;
    wire fault,ready,opening,split,guard,guard_last,odd;
    wire [G-1:0] phase;
    wire [27:0] zz,xx;
    wire [28*P-1:0] x_sites,z_sites;
    walk_lake_seam #(.D(D),.SLOT(SLOT)) dut(.*);
    walk_lake_seam_sites #(.D(D)) bridges(.*);
    task automatic pulse;
        begin #1 clk=1; #1 clk=0; #1; end
    endtask

    // Invalid schedules stop without issuing another bridge. One
    // dissenting control rail or one damaged stored flag is recoverable.
    localparam [102:0] GOOD={1'b1,2'd1,4'd1,84'd0,2'd0,5'd0,5'd6};
    task automatic load_good;
        begin
            excluded=0; inhibit=0; step=0; rst=1; layers=0; pulse(); rst=0;
            layers={3{GOOD}}; pulse(); layers=0;
            if(fault || !opening || zz!==28'h40) $fatal(1,"failed launch");
        end
    endtask
    task automatic stopped;
        begin
            #1;
            if(!fault || |{ready,opening,split,guard,guard_last,zz,xx,x_sites,z_sites})
                $fatal(1,"unsafe seam after loss");
        end
    endtask
    task automatic bad_layer(input reg [102:0] cmd);
        begin
            excluded=0; inhibit=0; step=0; rst=1; layers=0; pulse(); rst=0;
            layers={3{cmd}}; pulse(); layers=0; stopped();
        end
    endtask
    task automatic faults;
        integer i;
        begin
            // Corrupt the arriving command on each of the three paths.
            for(i=0;i<3;i=i+1) begin
                rst=1; step=0; pulse(); rst=0;
                layers={3{GOOD}}; layers[103*i+5]=1; pulse(); layers=0;
                if(fault || !opening || zz!==28'h40 || isolated!==(1<<i))
                    $fatal(1,"layer upset on path %0d",i);
                step=1; pulse();
                if(fault || isolated!==(1<<i)) $fatal(1,"lost exclusion");
            end
            load_good();
            // The horizontal marker has now crossed the ring wrap.
            step=1;
            repeat(2*P) pulse();
            if(zz!==1 || phase!==0) $fatal(1,"wrap before upset");
            dut.replica[0].track.zz=0;
            #1;
            if(fault || zz!==1 || isolated!==1) $fatal(1,"one damaged marker");
            step=0; pulse();
            dut.replica[0].track.zz=1;
            #1;
            if(isolated!==1) $fatal(1,"dissent was forgotten");
            dut.replica[1].track.phase=1;
            stopped(); pulse();
            dut.replica[1].track.phase=0; stopped();
            load_good(); excluded=2;
            dut.replica[2].track.left=0; stopped();
            load_good(); inhibit=1; stopped(); pulse(); inhibit=0; stopped();
            load_good(); layers={3{GOOD}}; pulse(); stopped();
            bad_layer({1'b1,2'd1,4'd0,96'd0});
            bad_layer({1'b1,2'd1,4'd9,96'd0});
            bad_layer({1'b1,2'd1,4'd1,84'd0,2'd0,5'd7,5'd6});
            bad_layer({1'b1,2'd1,4'd1,84'd0,2'd1,5'd28,5'd21});
            bad_layer({1'b1,2'd1,4'd1,84'd0,2'd2,5'd1,5'd0});
            bad_layer({1'b1,2'd1,4'd2,72'd0,2'd0,5'd1,5'd0,2'd1,5'd7,5'd0});
        end
    endtask
    integer fd,status;
    string name;
    reg [102:0] command;
    initial begin
        if(!$value$plusargs("input=%s",name)) $fatal(1,"no input");
        fd=$fopen(name,"r");
        if(!fd) $fatal(1,"input missing");
        pulse(); rst=0;
        while(!$feof(fd)) begin
            status=$fscanf(fd,"%d %h\n",step,command);
            if(status!=2) $fatal(1,"bad input");
            layers={3{command}};
            pulse();
            if(fault || |isolated) $fatal(1,"seam fault");
            $display("%0d %0d %0d %0d %0d %0d %0d %0h %0h %0d %0h %0h",
                bank,phase,ready,opening,split,guard,guard_last,zz,xx,odd,x_sites,z_sites);
        end
        $fclose(fd);
        if(SLOT==328) faults();
        $finish(0);
    end
endmodule
