// Receiver for one framed repetition-coded wire, at either end.
// Drive three consecutive fast samples. Take "decoded" immediately
// BEFORE the rising edge of the third sample. Timing comes from the
// trusted clock. There is no asynchronous framing recovery here.
module walk_serial_vote(
    input wire clk, rst, sample,
    output wire decoded
);
    logic [1:0] history;
    always_ff @(posedge clk) begin
        if (rst) history <= 0;
        else history <= {history[0], sample};
    end
    assign decoded = (history[1] & history[0]) |
                     (history[1] & sample) | (history[0] & sample);
endmodule
