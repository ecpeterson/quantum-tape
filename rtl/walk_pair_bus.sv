// The experiment supplies a sorted sparse stream of canonical detector IDs.
// A shared output/input pair has the same ID twice. Only odd runs escape.
// end_prefix is an extra beat after the last ID, including for an empty cut.
module walk_pair_ingress #(
    parameter integer WIDTH=32
) (
    input wire clk, rst, valid, end_prefix,
    input wire [WIDTH-1:0] detector,
    output logic emit, fault,
    output logic [WIDTH-1:0] hit
);
    logic occupied, odd;
    logic [WIDTH-1:0] prev;
    always_ff @(posedge clk) begin
        emit <= 0;
        if (rst) begin
            occupied <= 0;
            odd <= 0;
            fault <= 0;
            prev <= 0;
            hit <= 0;
        end else if (valid || end_prefix) begin
            if ((valid && end_prefix) || (valid && occupied && detector < prev))
                fault <= 1;
            if (occupied && odd && (end_prefix || detector != prev)) begin
                emit <= 1;
                hit <= prev;
            end
            occupied <= valid;
            odd <= valid && (!occupied || detector != prev || !odd);
            prev <= detector;
        end
    end
endmodule

// Each physical claim or box can change several packet owners. Submit all
// its nonzero packet fragments before reading the settled prefix. A fresh
// bank is used per prefix so a provisional choice cannot be committed twice.
module walk_pair_packets #(
    parameter integer OWNERS=256
) (
    input wire clk, rst, valid,
    input wire [$clog2(OWNERS)-1:0] owner,
    input wire [13:0] delta,
    output wire [13:0] packet
);
    logic [13:0] data[0:OWNERS-1];
    logic [OWNERS-1:0] present;
    assign packet = present[owner] ? data[owner] : 14'b0;
    always_ff @(posedge clk) begin
        if (rst) present <= 0;
        else if (valid) begin
            data[owner] <= packet ^ delta;
            present[owner] <= 1;
        end
    end
endmodule
