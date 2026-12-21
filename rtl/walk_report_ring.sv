// One readout register per physical site. 16 edges per comparison, ce at
// phase 0. Each lane owns a copy. Load unshifted lab data on phase 1, then
// advance by eight columns (up to six times) and one (up to seven times).
// The low bit of the step remains a separate phase of the meter wiring.
// On phase 0 of the next comparison walk_meter samples the aligned row.
module walk_report_ring (
    input wire clk, rst, ce,
    input wire [7:0] step,
    input wire park,
    input wire [1791:0] bits,
    output wire [1791:0] aligned
);
    logic [3:0] phase;
    always_ff @(posedge clk) begin
        if (rst) phase <= 0;
        else if (ce) phase <= 1;
        else phase <= phase + 1'b1;
    end
    wire load_row = phase == 1;
    wire coarse = !park && phase >= 2 && phase <= 7 && phase <= step[6:4] + 4'd1;
    wire fine = !park && phase[3] && phase[2:0] < step[3:1];
    for (genvar y=0; y<32; y=y+1) begin : row
        logic [55:0] ring;
        // Reset also makes LUT simulations deterministic. A lookup index
        // includes the old neighbors even while selecting a fresh load.
        always_ff @(posedge clk) begin
            if (rst) ring <= 0;
            else if (load_row) ring <= bits[56*y+:56];
            else if (coarse) ring <= {ring[7:0],ring[55:8]};
            else if (fine) ring <= {ring[0],ring[55:1]};
        end
        assign aligned[56*y+:56] = ring;
    end
endmodule
