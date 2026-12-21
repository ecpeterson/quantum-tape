module walk_pair_compare_tb;
    reg clk=0,rst=1,advance=0,align=0;
    reg [555:0] descriptors=0;
    reg [4095:0] raw=0,expected;
    reg [7:0] slot=0;
    reg [1:0] plane=0;
    wire [15:0] sensor;
    wire [63:0] ids;
    wire [39:0] probes;
    wire fault;
    walk_pair_compare dut(.*);

    reg [4095:0] sector [0:3];
    integer fd,n,r,i,j;
    string path;
    task tick;
        begin #1; clk=1; #1; clk=0; end
    endtask
    initial begin
        if(!$value$plusargs("ROWS=%s",path)) $fatal(1,"missing rows");
        fd=$fopen(path,"r");
        if(!fd || $fscanf(fd,"%d",n)!=1) $fatal(1,"missing row count");
        tick();
        rst=0;
        for(r=0;r<n;r=r+1) begin
            if($fscanf(fd,"%b %h %h %h %h",align,plane,descriptors,raw,expected)!=5)
                $fatal(1,"missing row");
            for(j=0;j<4;j=j+1)
                if($fscanf(fd,"%h",sector[j])!=1) $fatal(1,"missing sector");
            for(i=0;i<256;i=i+1) begin
                slot=i[7:0];
                if(i==87) tick(); // no advance while stalled
                #1;
                if(sensor!==expected[16*i+:16])
                    $fatal(1,"row %d slot %d got %h want %h",r,i,sensor,expected[16*i+:16]);
                for(j=0;j<4;j=j+1)
                    if(ids[16*j+:16]!==sector[j][16*i+:16])
                        $fatal(1,"bad detector at row %d slot %d sector %d",r,i,j);
            end
            advance=1;
            tick();
            advance=0;
            if(fault!==0) $fatal(1,"fault at %d",r);
        end
        align=0;
        descriptors=0;
        raw=1;
        advance=1;
        tick();
        if(fault!==1) $fatal(1,"accepted unissued readout");
        $display("Checked %0d comparison rows",n);
        $finish;
    end
endmodule
