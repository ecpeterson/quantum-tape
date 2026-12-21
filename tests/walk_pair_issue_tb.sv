// Replay decoder transactions into the controller and drive the station
// wires directly. Host supplies no expected branch or geometry signals.
module walk_pair_issue_tb;
    logic clk=0,rst=1,ce=0,din=0,valid=0,relay_tick=0;
    logic [7:0] limit;
    logic [5:0] beat;
    logic [13:0] packet;
    logic [9:0] compute;
    logic [3:0] raw;
    logic early;
    logic [97:0] link_flip=0;
    wire running,fault,done,exhausted;
    wire [9:0] out_frame;
    wire [6:0] step;
    wire [5:0] lap;
    wire [27:0] xx,zz,prep_x,prep_z,read_x,read_z;
    wire [1:0] launch_y,load_y;
    wire park_t;
    wire [97:0] taps,fresh;
    wire head_valid,check_valid,select_valid,branch,install;
    wire [3:0] checks;
    walk_pair_issue dut(.run_cx(1'b0),.retire_cx(1'b0),.invert_s(1'b0),.*);

    logic [111:0] host;
    integer t,i,n,finish_at,due,delay;
    integer active_tree=0;
    logic saved_j;
    wire [172:0] pins={park_t,load_y,launch_y,read_z,read_x,prep_z,prep_x,zz,xx};
    logic [172:0] last;
    task tick;
        begin
            #1; clk=1; #1; clk=0; #1;
            if (fault) $fatal(1,"control fault t=%0d",t);
            if (head_valid || select_valid) begin
                active_tree=1;
                delay=0;
                saved_j=select_valid ? install : branch;
                $display("J %0d %0d",t,saved_j);
            end
            if (check_valid) $display("C %0d %0d",t,checks);
        end
    endtask
    task sample;
        begin
            relay_tick=active_tree;
            tick();
            if (active_tree) begin
                if (delay%4==3 || delay==55) $display("T %0d %0d %h %h",t,delay,fresh,taps&fresh);
                if (delay==55) begin
                    if (fresh!=={98{1'b1}} || taps!=={98{saved_j}}) $fatal(1,"invalid relay");
                    active_tree=0;
                end
                delay=delay+1;
            end
            relay_tick=0;
        end
    endtask
    task receive;
        begin
            if ($fscanf('h80000000,"%h %h %h %h %h",beat,packet,compute,raw,early)!=5)
                $fatal(1,"truncated transaction");
            valid=1;
            tick();
            valid=0;
            n=n-1;
            if (n>0 && $fscanf('h80000000,"%d",due)!=1) $fatal(1,"missing timestamp");
        end
    endtask
    initial begin
        if ($fscanf('h80000000,"%h %d %d %d %d",host,limit,finish_at,n,due)!=5)
            $fatal(1,"bad header");
        tick(); rst=0;
        ce=1;
        for (i=111;i>=0;i=i-1) begin din=host[i]; tick(); end
        ce=0;
        for (t=0;t<finish_at;t=t+1) begin
            if (running!==1 || step!==t%112) $fatal(1,"missing comparison");
            if (t%112==0) $display("L %0d %0d",t,lap);
            if (pins!==last || t%112==0) $display("P %0d %h",t,pins);
            last=pins;
            while (n>0 && due==t) receive();
            if (active_tree) repeat(3) sample();
            ce=1; sample(); ce=0;
        end
        while (n>0 && due==t) receive();
        if (n!=0 || !done || exhausted || running) $fatal(1,"unfinished replay");
        $display("F %h",out_frame);
        $finish(0);
    end
endmodule
