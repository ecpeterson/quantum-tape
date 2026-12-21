// One geometric word per clock, three enabled read edges from request to
// result (counting the request as edge one). The banks are independent.
// Each must implement "if (bank_en) bank_data <= bank[bank_addr]" on clk.
// P and Q are data widths of the first and second banks, respectively.
module walk_stream_dictionary #(
    parameter integer ID=16, W=14, P=12, Q=12
) (
    input wire clk, rst, rom_en,
    input wire [ID+5:0] rom_addr,
    output wire rom_valid,
    output wire [W+15:0] rom_data,

    output wire pin_en, page_en, quartet_en,
    output wire [ID-1:0] pin_addr,
    input wire [P-1:0] pin_data,
    output wire [P+3:0] page_addr,
    input wire [Q-1:0] page_data,
    output wire [Q+1:0] quartet_addr,
    input wire [W+15:0] quartet_data
);
    logic [2:0] valid;
    logic [5:0] offset1;
    logic [1:0] offset2;
    always_ff @(posedge clk) begin
        if (rst) valid <= 0;
        else valid <= {valid[1:0],rom_en};
        if (pin_en) offset1 <= rom_addr[5:0];
        if (page_en) offset2 <= offset1[1:0];
    end

    assign pin_en = !rst && rom_en;
    assign pin_addr = rom_addr[ID+5:6];
    assign page_en = !rst && valid[0];
    assign page_addr = {pin_data,offset1[5:2]};
    assign quartet_en = !rst && valid[1];
    assign quartet_addr = {page_data,offset2};
    assign rom_valid = !rst && valid[2];
    assign rom_data = quartet_data;
endmodule
