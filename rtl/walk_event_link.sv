// The controller emits a row immediately AFTER a ce edge. Each independent
// sender streams the row and count during the following 13 edges. The final
// word contains 16 detector bits and the 16-bit count. No variable-length
// queue, termination marker or shared selection counter is needed.
(* keep_hierarchy = "yes" *)
module walk_event_sender(
    input wire clk, rst, ce,
    input wire [415:0] frame,
    output wire [31:0] data
);
    logic [3:0] slot;
    always_ff @(posedge clk) begin
        if (rst || ce) slot <= 0;
        else slot <= slot + 1'b1;
    end
    wire [511:0] padded = {96'b0, frame};
    assign data = padded[32*slot+:32];
endmodule

// Vote at the decoder end. flip_row inverts an entire link for one beat
// for fault injection. Tie it low for ordinary operation. The caller owns
// the shared ce framing and consumes the word before its sampling edge.
module walk_event_link(
    input wire clk, rst, ce,
    input wire [415:0] a, b, c,
    input wire [2:0] flip_row,
    output wire [31:0] word,
    output wire mismatch
);
    wire [31:0] x, y, z;
    walk_event_sender tx_a (.frame(a), .data(x), .*);
    walk_event_sender tx_b (.frame(b), .data(y), .*);
    walk_event_sender tx_c (.frame(c), .data(z), .*);
    wire [31:0] rx_a = x ^ {32{flip_row[0]}};
    wire [31:0] rx_b = y ^ {32{flip_row[1]}};
    wire [31:0] rx_c = z ^ {32{flip_row[2]}};
    assign word = (rx_a & rx_b) | (rx_b & rx_c) | (rx_c & rx_a);
    assign mismatch = (rx_a != rx_b) || (rx_b != rx_c);
endmodule
