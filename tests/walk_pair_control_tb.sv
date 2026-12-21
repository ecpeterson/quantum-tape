// Hex transactions on stdin, one voted output sample per rising edge.
module walk_pair_control_tb #(
    parameter bit PROGRAMMED=0
);
    logic clk, rst, valid;
    logic [7:0] limit;
    logic [5:0] beat;
    logic [41:0] packet;
    logic [29:0] compute;
    logic [3:0] raw;
    logic [2:0] zz, flip;
    wire ready, disagree, fault, done, exhausted;
    wire head_valid, branch, check_valid, send_port, retry, start_cx;
    wire select_valid, install, return_cx;
    wire [3:0] checks;
    wire [4:0] fx, fz;
    wire [1:0] port_frame;
    wire [9:0] data_frame, out_frame;
    // One computer instruction per retired lap, up to the eight-bit
    // attempt limit. Stalls and the final folded FIX consume no bits.
    logic [35*255-1:0] schedule;
    logic invert_s;
    integer status, retired;
    wire retire_cx = beat<35 && schedule[retired];
    walk_pair_control #(.PROGRAMMED(PROGRAMMED)) dut(.*);
    initial begin
        clk = 0;
        rst = 1;
        valid = 0;
        flip = 0;
        schedule = 0;
        invert_s = 0;
        retired = 0;
        if (!$value$plusargs("limit=%d", limit)) $fatal(1, "missing limit");
        if (PROGRAMMED) begin
            if (!$value$plusargs("schedule=%h", schedule)) $fatal(1, "missing schedule");
            if (!$value$plusargs("invert=%d", invert_s)) $fatal(1, "missing phase bit");
        end
        #5 clk = 1;
        #5 clk = 0;
        rst = 0;
        status = 7;
        while (status == 7) begin
            status = $fscanf(32'h80000000, "%h %h %h %h %h %h %h",
                             valid, beat, packet, compute, raw, zz, flip);
            if (status == 7) begin
                #5 clk = 1;
                #1;
                $display("%h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h",
                    ready, disagree, fault, done, exhausted, head_valid, branch,
                    check_valid, send_port, retry, start_cx, select_valid, install,
                    return_cx, checks, fx, fz, port_frame, data_frame, out_frame);
                #4 clk = 0;
                if (valid && beat<35) retired = retired+1;
            end
        end
    end
endmodule

