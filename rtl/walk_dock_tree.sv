// Distance-seven dock decision, from the 98-node diagonal subtree in
// php.walk_broadcast. Receiver index 0 is the root. Every index including
// the intermediate relays reports a decision for inspection. Only the 80
// physical taps selected by the gate masks are used by the seam.
//
// Start occupies one enabled clock. tx and tx_valid are sampled BEFORE that
// rising edge and every subsequent one. flip is a test port for a bit flip
// on the incoming link at the send edge, tied to zero in hardware.
// tap_j and tap_valid are sampled AFTER the edge, valid by start+55 and
// held until next start. No vote downstream of the root is shared across
// groups. Timing, relay storage and majority gates are assumed reliable.
module walk_dock_tree(
    input wire clk, rst, start, tick_enable,
    input wire [2:0] source_j,
    input wire [97:0] flip,
    output wire [97:0] tap_j, tap_valid, tx, tx_valid
);
    // Parent index per byte, node 0 in the least significant byte. Nodes
    // ordered by (depth, x, y) as in php.walk_dock_rtl.layout().
    localparam [98*8-1:0] PARENTS = {
        24'h5c5b5a,                 // depth 15
        40'h5857565554,             // depth 14
        48'h535251504f4e,           // depth 13
        48'h4c4b4a494847,           // depth 12
        56'h46454443424140,         // depth 11
        56'h3e3d3c3b3a3938,         // depth 10
        64'h3736353433323130,       // depth 9
        64'h2b2a292827262525,       // depth 8
        88'h24232221201f1e1d1c1b1b, // depth 7
        80'h1a191818171615141313,   // depth 6
        64'h1211100f0e0d0c0c,       // depth 5
        56'h0b0a0a09080707,         // depth 4
        40'h0605040303,             // depth 3
        32'h02020101,               // depth 2
        16'h0000,                   // depth 1
        8'h00                       // depth 0
    };
    // At hops 5 and 10 send the preceding group's majority five times.
    localparam [97:0] REGENERATE = 98'h7f0000000007f80000;

    // Separate registers preserve three decision lanes. A source voter
    // glitch for one symbol can affect both root edges for that symbol.
    // The local root tap is never used to launch the following symbols.
    (* keep *) logic [2:0] lanes;
    logic [27:0] burst;
    logic root_valid, root_j;
    wire [2:0] vote = start ? source_j : lanes;
    wire [97:0] send, data;
    assign data[0] = (vote[0] & vote[1]) | (vote[0] & vote[2]) | (vote[1] & vote[2]);
    assign send[0] = !rst && (start || burst[0]);
    assign tx[0] = 0;
    assign tx_valid[0] = 0;
    assign tap_j[0] = root_j;
    assign tap_valid[0] = root_valid;

    always_ff @(posedge clk) begin
        if (rst) begin
            lanes <= 0;
            burst <= 0;
            root_j <= 0;
            root_valid <= 0;
        end else if (tick_enable && start) begin
            lanes <= source_j;
            // Symbol zero passes combinationally on start.
            burst <= 28'b11111_0_11111_0_11111_0_11111_0_1111;
            root_j <= data[0];
            root_valid <= 1;
        end else if (tick_enable) burst <= burst >> 1;
    end

    for (genvar i = 1; i < 98; i = i+1) begin : site
        localparam integer P = PARENTS[8*i+:8];
        assign tx_valid[i] = send[P] && (P == 0 || !start) && !rst;
        assign tx[i] = tx_valid[i] && data[P];
        walk_dock_relay #(.REGENERATE(REGENERATE[i])) relay (
            .clk(clk), .rst(rst), .start(start), .tick_enable(tick_enable),
            .receive(tx_valid[i]), .symbol(tx[i] ^ flip[i]),
            .send(send[i]), .data(data[i]),
            .tap_j(tap_j[i]), .tap_valid(tap_valid[i])
        );
    end
endmodule


module walk_dock_relay #(parameter bit REGENERATE = 0) (
    input wire clk, rst, start, receive, symbol, tick_enable,
    output wire send, data,
    output logic tap_j, tap_valid
);
    function automatic majority(input logic [4:0] word);
        majority = (3'd0 + word[0] + word[1] + word[2] + word[3] + word[4]) >= 3'd3;
    endfunction

    logic [4:0] symbols, votes, filled;
    logic prior, decision, ready;
    wire complete = prior && !receive;
    // The one-cycle gap between groups supplies the inner voting edge.
    // Receiving the next group cannot overwrite the retransmit register.
    if (REGENERATE) begin : regenerate
        logic [4:0] repeat_valid;
        always_ff @(posedge clk) begin
            if (rst || (tick_enable && start)) repeat_valid <= 0;
            else if (tick_enable) repeat_valid <= complete ? 5'b11111 : repeat_valid >> 1;
        end
        assign send = repeat_valid[0];
        assign data = votes[0];
    end else begin : forward
        assign send = prior;
        assign data = symbols[0];
    end

    always_ff @(posedge clk) begin
        if (rst || (tick_enable && start)) begin
            // First-hop relays receive their first symbol on start.
            symbols <= {4'd0, !rst && receive && symbol};
            prior <= !rst && receive;
            votes <= 0;
            filled <= 0;
            ready <= 0;
            decision <= 0;
            tap_j <= 0;
            tap_valid <= 0;
        end else if (tick_enable) begin
            prior <= receive;
            if (receive) symbols <= {symbols[3:0], symbol};
            if (complete) begin
                votes <= {votes[3:0], majority(symbols)};
                filled <= {filled[3:0], 1'b1};
            end
            // Outer majority followed by a local actuation register.
            ready <= filled[4];
            decision <= filled[4] && majority(votes);
            tap_valid <= ready;
            tap_j <= decision;
        end
    end
endmodule
