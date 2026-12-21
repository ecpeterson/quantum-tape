// Decode the entire recorded detector stream. Commands stand in for the
// controller's dispatch for the open-loop stress test only. No geometry
// page numbers or corrections are supplied with the data.
module bench;
    // DIMENSIONS
    localparam integer ADDR=ID+6, CHANNEL=51+4*ID;
    reg clk=0, rst=1, row_valid=0, row_last=0, out_ready=1;
    reg [ID-1:0] row_base=0;
    reg [M-1:0] row_hits=0;
    wire row_ready,out_valid,out_end,out_last,overflow,fault;
    wire [ID-1:0] xy_addr,out_id;
    wire [2*C-1:0] xy_data;
    wire [LEVELS-1:0] commit;
    wire [LEVELS*T-1:0] commit_time;
    wire [LEVELS*42-1:0] delta;
    wire [BANKS*ADDR-1:0] channel_addr;
    wire [BANKS*CHANNEL-1:0] channel_data;
    wire [PORTS-1:0] rom_en;
    wire [PORTS*ADDR-1:0] rom_addr;
    wire [PORTS*58-1:0] rom_data;
    reg [ID+M-1:0] data [0:ROWS-1];
    reg [5:0] command [0:35];
    integer cycle=0,i,k,t=0,next_row=0,waits=0,interval,op=0;
    integer reads [0:PORTS-1],peak [0:PORTS-1];
    reg install=0;
    reg [5:0] template_code;
    walk_stream dut(.*);
    walk_resident_store #(.XY("XY_PATH"),.BANKS(BANKS),.PINS(PINS),
        .ID(ID),.C(C),.Y(Y),.SIZE(SIZE),.PIN(PIN),.LEVELS(LEVELS),.B1(B1),.B2(B2),.B3(B3)) memory(.*);
    initial begin
        $readmemh("rows.hex",data);
        $readmemh("commands.hex",command);
        if (!$value$plusargs("interval=%d",interval)) interval=64;
        for (k=0;k<PORTS;k=k+1) begin reads[k]=0; peak[k]=0; end
        repeat (5) begin #1 clk=1; #1 clk=0; end
        rst=0; install=1; template_code=command[0];
        #1 clk=1; #1 clk=0; op=1;
        while(cycle<2000000) begin
            row_valid=t<ROWS && cycle>=next_row;
            row_last=t==ROWS-1;
            {row_base,row_hits}=t<ROWS ? data[t] : 0;
            // Install one pitch before the boundary, even on fixed laps.
            install=row_valid && t==op*LAP-LAP/7 && op<36;
            template_code=op<36 ? command[op] : 63;
            #1;
            if (fault!==0 || overflow!==0 || (^{row_ready,rom_en,commit,out_valid})===1'bx)
                $fatal(1,"control error t=%d cycle=%d map=%b slots=%b stages=%b",
                       t,cycle,fault,overflow,dut.failed);
            if (install) op=op+1;
            if (row_valid && row_ready) begin
                $display("A %0d",cycle);
                t=t+1; next_row=cycle+interval;
            end else if (row_valid) waits=waits+1;
            for(k=0;k<PORTS;k=k+1) if(rom_en[k]) reads[k]=reads[k]+1;
            MONITOR
            if (out_valid) begin
                $display("O %0d %0d",out_end,out_id);
                if (out_last) begin
                    if (!out_end || t!=ROWS || op!=36) $fatal(1,"premature last");
                    $display("Z %0d %0d %0d",cycle,waits,overflow);
                    for (k=0;k<PORTS;k=k+1) $display("B %0d %0d %0d",k,reads[k],peak[k]);
                    $finish;
                end
            end
            clk=1; #1 clk=0; cycle=cycle+1;
        end
        $fatal(1,"timeout");
    end
endmodule
