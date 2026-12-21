// Exact maximum-gain partial matching on an isolated group of <=6 hits.
// Vertex numbers are the BFS indices of walk_offers.cpp Net::six.
// For i<j, link i*6-i*(i+1)/2+j-i-1 carries its 12-bit gain (0 if
// missing), and the 3-bit port at vertex i. Slot zero is always at the
// LSB. Missing vertices are isolated. The initial symmetric mate array
// uses 7 for unmatched and must only contain valid pairs.
//
// Pulse start on an idle edge. Inputs are sampled on that edge only.
// Nine clocks later done pulses, busy clears and mates holds the winner.
// Reset is synchronous and aborts an in-flight request.
module walk_six(
    input wire clk, rst, start,
    input wire [15*12-1:0] gains,
    input wire [15*3-1:0] ports,
    input wire [17:0] initial_mates,
    output logic [17:0] mates,
    output logic busy, done
);
    // For each reachable remaining set, remove its lowest vertex i.
    // Either leave i unmatched or pair it with one remaining neighbor.
    // A child has one or two fewer vertices. The same child is reused
    // across alternatives. This covers 76 matchings with only 21 sets.
    function automatic integer first(input integer set_bits);
        integer k;
        begin
            first = 6;
            for (k=5; k>=0; k=k-1)
                if (set_bits[k]) first = k;
        end
    endfunction
    function automatic integer count(input integer set_bits);
        integer k;
        begin
            count = 0;
            for (k=0; k<6; k=k+1)
                if (set_bits[k]) count = count + 1;
        end
    endfunction
    function automatic integer link(input integer i, input integer j);
        link = 6*i-i*(i+1)/2+j-i-1;
    endfunction
    // Child leaves both endpoint slots at 7. AND overlays the new pair.
    function automatic [17:0] pair_bits(input integer i, input integer j);
        pair_bits = 18'h3ffff ^ ((7-j) << (3*i)) ^ ((7-i) << (3*j));
    endfunction
    // Alternative = 14-bit total gain, 4-bit local tie order, 6 mates.
    // The recursive traversal visits skip first, then lower ports first.
    // Each child has already broken ties within its own subtree.
    function automatic [35:0] better(input [35:0] a, input [35:0] b);
        better = a[35:18] >= b[35:18] ? a : b;
    endfunction

    logic [8:0] phase;
    assign busy = |phase;
    wire launch = start && !busy;
    logic [179:0] weight;
    logic [44:0] port_order;
    logic [17:0] old_mates;
    localparam [31:0] EMPTY = {14'd0,18'h3ffff};
    wire [31:0] best [0:63];

    // Compute the incumbent's score once in parallel with the subset
    // solver. Count each pair at its smaller index. No more than three
    // gains contribute, so every partial sum fits in fourteen bits.
    wire [13:0] terms [0:15];
    for (genvar a=0; a<5; a=a+1) begin : old_row
        for (genvar b=a+1; b<6; b=b+1) begin : old_column
            localparam integer E = link(a,b);
            assign terms[E] = old_mates[3*a+:3] == b ? {2'b0,weight[12*E+:12]} : 14'd0;
        end
    end
    assign terms[15] = 0;
    logic [13:0] part [0:3];
    logic [13:0] incumbent;
    for (genvar t=0; t<4; t=t+1) begin : adder
        always_ff @(posedge clk) if (phase[0])
            part[t] <= (terms[4*t] + terms[4*t+1]) + (terms[4*t+2] + terms[4*t+3]);
    end
    always_ff @(posedge clk) if (phase[1])
        incumbent <= (part[0]+part[1]) + (part[2]+part[3]);

    for (genvar s=0; s<64; s=s+1) begin : subset
        localparam integer I = first(s);
        localparam integer N = count(s);
        localparam integer REST = s ^ (1 << I);
        // At most I higher-numbered vertices could have been removed
        // as partners of the I vertices below the first remaining one.
        if (N < 2 || 6-N > 2*I) begin : trivial
            assign best[s] = EMPTY;
        end else if (N == 2) begin : base
            localparam integer J = first(REST);
            localparam integer E = link(I,J);
            wire [11:0] gain = weight[12*E+:12];
            logic [31:0] value;
            always_ff @(posedge clk) if (phase[0])
                value <= |gain ? {2'b0,gain,pair_bits(I,J)} : EMPTY;
            assign best[s] = value;
        end else begin : choose
            // Sets of size 3 use just the comparison clock. Larger
            // sets first register the alternatives on an addition clock.
            localparam integer STAGE = 2*N-5;
            wire [35:0] option [0:5];
            for (genvar j=0; j<6; j=j+1) begin : lane
                if (j == I) begin : skip
                    assign option[j] = {best[REST][31:18],4'b1000,best[REST][17:0]};
                end else if ((REST >> j) & 1) begin : take
                    localparam integer E = link(I,j);
                    localparam integer CHILD = REST ^ (1 << j);
                    wire [13:0] score = best[CHILD][31:18] + {2'b0,weight[12*E+:12]};
                    wire [17:0] paired = best[CHILD][17:0] & pair_bits(I,j);
                    wire [3:0] order = {1'b0,~port_order[3*E+:3]};
                    // A missing (gain zero) link can never beat skip,
                    // which also admits every matching of CHILD.
                    if (N == 3) begin : direct
                        assign option[j] = {score,order,paired};
                    end else begin : registered
                        logic [35:0] pending;
                        always_ff @(posedge clk) if (phase[STAGE-1])
                            pending <= {score,order,paired};
                        assign option[j] = pending;
                    end
                end else begin : pad
                    assign option[j] = 0;
                end
            end
            wire [35:0] left = better(better(option[0],option[1]),better(option[2],option[3]));
            wire [35:0] winner = better(left,better(option[4],option[5]));
            logic [31:0] value;
            always_ff @(posedge clk) if (phase[STAGE])
                value <= {winner[35:22], winner[17:0]};
            assign best[s] = value;
        end
    end

    always_ff @(posedge clk) begin
        if (rst) begin
            phase <= 0;
            done <= 0;
            mates <= 18'h3ffff;
        end else begin
            phase <= {phase[7:0], launch};
            done <= phase[8];
            if (launch) begin
                weight <= gains;
                port_order <= ports;
                old_mates <= initial_mates;
            end
            if (phase[8]) begin
                mates <= best[63][31:18] > incumbent ? best[63][17:0] : old_mates;
            end
        end
    end
endmodule
