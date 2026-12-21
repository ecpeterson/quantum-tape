// Icarus ROM peripheral. It knows the physical dictionary and active
// addresses, never a target word. Q requests an inverse-index page from
// Python. Both cursors remain readable across stalls.
module walk_pair_filter_tb;
    parameter integer CAP=8192, DEPTH=262144;
    reg clk,reset;
    reg [1:0] policy;
    reg [15:0] count;
    reg [31:0] near_count,page_count;
    reg [9:0] width,period;
    reg [169:0] rom [0:DEPTH];
    reg [133:0] a [0:65535], b [0:65535];

    wire [31:0] addr;
    wire [1:0] bank;
    wire [31:0] offset = bank==1 ? 0 : bank==2 ? count : count+near_count;
    wire [169:0] data = addr==0 || bank==0 ? 0 : rom[offset+addr];
    wire [73:0] hit_data = data[73:0];
    wire [32:0] near_data = data[32:0];
    wire [169:0] page_data = data;

    wire query,query_b,inverse_b,done,invalid,packet_valid;
    wire [27:0] query_id;
    wire [15:0] inverse_addr;
    wire [133:0] inverse_row = inverse_b ? b[inverse_addr] : a[inverse_addr];
    reg reply;
    reg [15:0] page_size;
    wire [1:0] event_kind;
    wire [7:0] packet;
    wire [13:0] delta;
    wire [127:0] event_slots;
    wire [133:0] event_a,event_b;
    walk_pair_filter #(.CAP(CAP)) dut(.*);

    integer cycles,k,size;
    reg [133:0] entry;
    string path;
    initial begin
        if (!$value$plusargs("FILE=%s",path) ||
            !$value$plusargs("COUNT=%d",count) ||
            !$value$plusargs("NEAR=%d",near_count) ||
            !$value$plusargs("PAGES=%d",page_count) ||
            !$value$plusargs("WIDTH=%d",width) ||
            !$value$plusargs("PERIOD=%d",period) ||
            !$value$plusargs("POLICY=%d",policy)) $fatal(1,"missing parameter");
        if (count+near_count+page_count>DEPTH) $fatal(1,"ROM capacity exceeded");
        if (count>0) $readmemh(path,rom,1,count+near_count+page_count);
        cycles = 0;
        reset = 1;
        reply = 0;
        clk = 0;
        #1 clk=1;
        #1 clk=0;
        reset = 0;
        while (!done) begin
            reply = 0;
            if (query) begin
                $display("Q %0h",query_id);
                $fflush();
                if ($fscanf(32'h80000000,"%d",size)!=1 || size<0 || size>65535)
                    $fatal(1,"invalid reply");
                page_size = size;
                for (k=0;k<size;k=k+1) begin
                    if ($fscanf(32'h80000000,"%h",entry)!=1) $fatal(1,"missing row");
                    if (query_b) b[k]=entry;
                    else a[k]=entry;
                end
                reply = 1;
            end
            #1 clk=1;
            #1 clk=0;
            cycles=cycles+1;
            if (cycles>100000000) $fatal(1,"filter timeout");
            if (invalid) $fatal(1,"invalid input to filter");
            if (event_kind==1 || event_kind==2)
                $display("C %d %0h %0h %0h",event_kind,event_slots,event_a,event_b);
            if (event_kind==3) $display("R %0d",event_slots);
            if (packet_valid) $display("P %0d %0d",packet,delta);
        end
        $display("D %0d",cycles);
        $finish;
    end
endmodule
