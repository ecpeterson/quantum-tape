// One physical track of moving check state. Site x stands for (x,2*j+(x&1))
// on a fixed j. Every link therefore follows a hardware diagonal. Instantiate
// a track for each j. Parallel state ports are local at their own sites.
//
// When ready and start, latch the selected local updates, keeping other
// sites unchanged. Then move EVERY word east one column in ceil(BITS/LANES)
// enabled clocks. Each site sends low lanes first while receiving into the
// vacated high bits. Its register is scratch until busy deasserts. No extra
// packet bank. Assert en=0 to pause the whole track coherently.
module walk_slide #(
    parameter integer WIDTH=112, BITS=120, LANES=4,
    localparam integer BEATS=(BITS+LANES-1)/LANES,
    localparam integer PAD=BEATS*LANES
) (
    input wire clk, rst, en, start,
    input wire [WIDTH-1:0] write_mask,
    input wire [WIDTH*BITS-1:0] next_state,
    output wire [WIDTH*BITS-1:0] state,
    output wire ready, busy
);
    reg [$clog2(BEATS+1)-1:0] remaining;
    assign busy = |remaining;
    assign ready = !rst && en && !busy;
    always @(posedge clk) begin
        if (rst) remaining <= 0;
        else if (en) begin
            if (busy) remaining <= remaining - 1'b1;
            else if (start) remaining <= BEATS;
        end
    end

    wire [WIDTH*LANES-1:0] links;
    for (genvar x=0; x<WIDTH; x=x+1) begin : site
        localparam integer WEST=(x+WIDTH-1)%WIDTH;
        reg [PAD-1:0] word;
        assign state[x*BITS+:BITS] = word[BITS-1:0];
        assign links[x*LANES+:LANES] = word[LANES-1:0];
        wire [PAD+LANES-1:0] stream = {links[WEST*LANES+:LANES],word};
        always @(posedge clk) begin
            if (rst) word <= 0;
            else if (en) begin
                if (busy) word <= stream[PAD+LANES-1:LANES];
                else if (start && write_mask[x])
                    word <= {{(PAD-BITS){1'b0}},next_state[x*BITS+:BITS]};
            end
        end
    end
endmodule
