module walk_pair_bus_tb;
    logic clk=0, rst=1, valid=0, end_prefix=0;
    logic [31:0] detector;
    logic [7:0] owner;
    logic [13:0] delta;
    wire emit, fault;
    wire [31:0] hit;
    wire [13:0] packet;
    integer n, i, mode;
    walk_pair_ingress ingress(.valid(valid && !mode), .*);
    walk_pair_packets packets(.valid(valid && mode != 0), .*);
    task tick;
        begin
            #1; clk=1; #1; clk=0;
            if (fault) $fatal(1,"detector order");
            if (emit) $display("h %h",hit);
        end
    endtask
    initial begin
        owner=0; detector=0; delta=0;
        tick(); rst=0;
        if ($fscanf('h80000000,"%d %d",mode,n)!=2) $fatal(1,"missing header");
        for(i=0;i<n;i=i+1) begin
            if (!mode) begin
                if ($fscanf('h80000000,"%h",detector)!=1) $fatal(1,"missing detector");
            end else if ($fscanf('h80000000,"%h %h",owner,delta)!=2) $fatal(1,"missing packet");
            valid=1;
            tick();
        end
        valid=0; end_prefix=1;
        tick();
        if (mode)
            for(i=0;i<256;i=i+1) begin
                owner=i; #1;
                if (packet!=0) $display("p %h %h",owner,packet);
            end
        $finish(0);
    end
endmodule
