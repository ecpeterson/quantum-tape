module walk_pair_byproducts_tb;
    logic clk, rst, advance;
    logic [5:0] lap;
    logic [3:0] factory_code, computer_code;
    logic [13:0] factory_packet, computer_packet;
    wire [3:0] carry;
    wire [9:0] gauge;
    walk_pair_byproducts dut(.*);
    integer status, row;
    logic [3:0] expected_carry;
    logic [9:0] expected_gauge;

    initial begin
        clk = 0;
        row = 0;
        status = 8;
        while(status==8) begin
            status = $fscanf(32'h80000000, "%h %h %h %h %h %h %h %h",
                             rst, lap, factory_code, computer_code,
                             factory_packet, computer_packet, expected_carry, expected_gauge);
            if(status==8) begin
                // The previous state and the incoming instruction determine
                // carry even while this lap's two packets are incomplete.
                advance = 0;
                factory_packet = ~factory_packet;
                computer_packet = ~computer_packet;
                #1 clk = 1;
                #1 clk = 0;
                if(carry!==expected_carry) $fatal(1, "carry on row %0d", row);
                factory_packet = ~factory_packet;
                computer_packet = ~computer_packet;
                advance = 1;
                rst = 0;
                #1 clk = 1;
                #1 clk = 0;
                if(gauge!==expected_gauge) $fatal(1, "gauge on row %0d", row);
                row = row+1;
            end
        end
        $display("Checked %0d laps", row);
    end
endmodule
