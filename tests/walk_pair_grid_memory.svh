`ifdef VERILATOR
    import "DPI-C" function int grid_open(input string name);
    import "DPI-C" function void grid_read(input int unsigned address,output bit [127:0] value);
    always @(posedge clk) begin : memory
        bit [127:0] a,b;
        grid_read(addr_a,a);
        grid_read(addr_b,b);
        data_a<=a;
        data_b<=b;
    end
`else
    always @(posedge clk) begin
        data_a<=addr_a ? $grid_read(addr_a) : 0;
        data_b<=addr_b ? $grid_read(addr_b) : 0;
    end
`endif

