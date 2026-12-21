// The circuit sees only template choices and raw local hit IDs. The same
// immutable image is used in both simulators. Each address is sampled on
// the rising edge and the 128-bit word is available for the next cycle.
module walk_pair_grid_tb #(
    parameter integer D=7, PERIOD=56, LEVELS=3
);
    reg clk=0, rst=1, install=0, choice=0, push=0, start=0;
    reg [27:0] hit=0;
    reg [15:0] through;
    reg [1:0] policy;
    reg [7:0] read_owner=0;
    reg [127:0] data_a, data_b;
    wire [31:0] addr_a, addr_b;
    wire installed, ready, fault, done;
    wire [3:0] code;
    wire [13:0] packet_out;
    wire [15:0] pending, seen;
    wire [27:0] report_id;
    wire [47:0] report_pos;
    wire report_valid;
    wire [1:0] event_kind;
    wire [127:0] event_slots;
    wire [133:0] event_a,event_b;
    wire win;
    wire [15:0] radius;
    wire [47:0] key;
    wire [223:0] members;
    wire [31:0] owners;
    wire [55:0] masks;
    walk_pair_decoder #(.D(D),.PERIOD(PERIOD),.LEVELS(LEVELS)) dut(.*);

    string path, rom;
    integer fd,nblocks,nhits,i,cycles=0;
    integer p_count=0,p_lanes=0,p_vertices=0,p_arcs=0;
    integer pol,cut,c;
    reg [31:0] id;

    `include "walk_pair_grid_memory.svh"

    task tick;
        begin
            #1;
            if (!rst) begin
                if (fault!==1'b0 || cycles>=200000000) $fatal(1,"decoder failure at %d",cycles);
                if (installed) $display("I %0d",code);
                if (report_valid) $display("H %h %h",report_id,report_pos);
                // Unclaimed hits have no physical signature fields.
                if (event_kind!=0) $display("C %0d %h %h %h",event_kind,event_slots,
                                             event_kind==3 ? 134'b0 : event_a,
                                             event_kind==3 ? 134'b0 : event_b);
                if (win) $display("W %0d %h %h %h %h",radius,key,members,owners,masks);
                if (dut.hier.state==11) begin
                    if (dut.hier.count>p_count) p_count=dut.hier.count;
                    if (dut.hier.lanes>p_lanes) p_lanes=dut.hier.lanes;
                    if (dut.hier.vertices>p_vertices) p_vertices=dut.hier.vertices;
                    if (dut.hier.arcs>p_arcs) p_arcs=dut.hier.arcs;
                end
            end
            clk=1; #1; clk=0; #1;
            cycles=cycles+1;
        end
    endtask

    initial begin
        if (!$value$plusargs("GRID_ROM=%s",rom)) $fatal(1,"missing +GRID_ROM");
`ifdef VERILATOR
        if (grid_open(rom)!=1) $fatal(1,"cannot load +GRID_ROM");
`endif
        if (!$value$plusargs("INPUT=%s",path)) $fatal(1,"missing +INPUT");
        fd=$fopen(path,"r");
        if (fd==0) $fatal(1,"cannot open +INPUT");
        if ($fscanf(fd,"%d %d %d %d",pol,cut,nblocks,nhits)!=4 ||
            pol<0 || pol>2 || cut<0 || cut>65535 || nblocks<0 || nblocks>256 || nhits<0)
            $fatal(1,"bad header");
        policy=pol[1:0];
        through=cut[15:0];
        tick(); rst=0;
        for (i=0;i<nblocks;i=i+1) begin
            if ($fscanf(fd,"%d",c)!=1 || c<0 || c>1) $fatal(1,"bad choice");
            choice=c[0];
            install=1; tick(); install=0;
            if (installed!==1'b1) $fatal(1,"missing install %0d",i);
            tick();
        end
        for (i=0;i<nhits;i=i+1) begin
            if ($fscanf(fd,"%h",id)!=1 || id[31:28]!=0) $fatal(1,"bad hit");
            while (ready!==1'b1) tick();
            hit=id[27:0];
            push=1; tick(); push=0;
        end
        $fclose(fd);
        while (ready!==1'b1) tick();
        start=1; tick(); start=0;
        while (done!==1'b1) tick();
        if (fault!==1'b0) $fatal(1,"fault at retirement after %0d clocks",cycles);
        for (i=0;i<256;i=i+1) begin
            read_owner=i[7:0]; #1;
            if ((^packet_out)===1'bx) $fatal(1,"unknown correction");
            if (packet_out!=0) $display("P %h %h",read_owner,packet_out);
        end
        $display("D %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d",
                 pending,seen,cycles,dut.filt.anchor_reads,dut.filt.possible_reads,
                 dut.filt.lookups,dut.filt.search_rows,p_count,p_lanes,p_vertices,p_arcs);
        $finish(0);
    end
endmodule
