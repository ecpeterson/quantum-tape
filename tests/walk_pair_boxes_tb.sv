// One synchronous load per record. The only geometry supplied is the raw
// directed adjacency and the original surviving detector coordinates.
module walk_pair_boxes_tb #(
    parameter integer N=8, W=56, V=12, E=15,
    localparam integer I=$clog2(N+1)
);
    reg clk=0, rst=0, start=0;
    reg [1:0] wr;
    reg [E-1:0] addr,a,z;
    reg [V-1:0] target;
    reg [47:0] point;
    reg [W-1:0] label;
    reg [15:0] period,b;
    reg [I-1:0] count;
    wire done,win,pending,proposal,visit,error;
    wire [47:0] key;
    wire [W-1:0] delta;
    wire [N-1:0] slots;
    walk_pair_boxes #(.N(N),.W(W),.V(V),.E(E)) dut(.*);
    task automatic tick;
        begin #1; clk=1; #1; clk=0; end
    endtask
    string path;
    integer fd,ok,i,n,vertices,arcs,clocks,visits,proposals;
    initial begin
        if (!$value$plusargs("images=%s",path)) $fatal(1,"missing input");
        fd=$fopen(path,"r");
        if (fd==0) $fatal(1,"bad input file");
        while (!$feof(fd)) begin
            ok=$fscanf(fd,"%d %d %d %d %d\n",n,period,b,vertices,arcs);
            if (ok!=5) $fatal(1,"bad header");
            if (vertices>=(1<<V) || arcs>=(1<<E) || n>N || n<=0) $fatal(1,"bad dimensions");
            count=n;
            rst=1; wr=0; tick(); rst=0;
            wr=1;
            for (i=0; i<n; i=i+1) begin
                addr=i;
                if ($fscanf(fd,"%d\n",target)!=1) $fatal(1,"bad hit");
                tick();
            end
            wr=2;
            for (i=1; i<=vertices; i=i+1) begin
                addr=i;
                if ($fscanf(fd,"%h %d %d\n",point,a,z)!=3) $fatal(1,"bad vertex");
                tick();
            end
            wr=3;
            for (i=0; i<arcs; i=i+1) begin
                addr=i;
                if ($fscanf(fd,"%d %h\n",target,label)!=2) $fatal(1,"bad arc");
                tick();
            end
            wr=0; start=1; tick(); start=0;
            clocks=1; visits=0; proposals=0;
            while (!done) begin
                if (clocks==200000000) $fatal(1,"timeout");
                if (proposal) proposals=proposals+1;
                if (visit) visits=visits+1;
                if (win) $display("W %h %h %h",slots,key,delta);
                if (pending) $display("P %h",slots);
                tick();
                clocks=clocks+1;
            end
            if (error!==0 || done!==1) $fatal(1,"solver failed");
            $display("D %0d %0d %0d",clocks,visits,proposals);
        end
        $fclose(fd);
        $finish;
    end
endmodule

