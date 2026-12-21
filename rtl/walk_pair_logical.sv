// One read-only flow program per gate lane. A gate with n physical
// measurements has n masks in the next bundle, padded with zeros to 8.
// Prefetch the next index on acceptance. The final vector contributes
// directly to packet during FINISH, without a drain or a second read.
module walk_pair_logical(
    input wire clk,rst,start,take,
    input wire [11:0] address,
    input wire [14:0] pointer,
    input wire [7:0] bits,
    output wire [13:0] packet
);
    reg [8:0] indices[0:32767];
    reg [119:0] vectors[0:511];
`ifdef SYNTHESIS
    initial begin
        $readmemh("flow_index.hex",indices);
        $readmemh("flow_vector.hex",vectors);
    end
`else
    string folder;
    initial begin
        if(!$value$plusargs("MICRO=%s",folder)) $fatal(1,"missing logical flows");
        $readmemh({folder,"/flow_index.hex"},indices);
        $readmemh({folder,"/flow_vector.hex"},vectors);
    end
`endif
    reg [14:0] cursor,accum;
    reg [8:0] index;
    reg [119:0] masks;
    reg [7:0] held;
    reg use_s;
    wire [14:0] next=start ? pointer : cursor+1'b1;
    wire [14:0] value[0:8];
    assign value[0]=accum;
    for(genvar k=0;k<8;k=k+1)
        assign value[k+1]=value[k]^(held[k] ? masks[k*15+:15] : 15'd0);

    // FIX spans two laps. Under S the Z0 and Z4 interpretations of
    // some earlier readouts change. Bit 14 is precisely that difference.
    assign packet=value[8][13:0] ^ (use_s && value[8][14] ? 14'd544 : 14'd0);
    always @(posedge clk) begin
        if(start || take) begin
            index<=indices[next];
            cursor<=next;
        end
        if(take) masks<=vectors[index];
        if(rst) begin
            accum<=0; held<=0; use_s<=0;
        end else begin
            if(start) use_s<=address[11:8]==6;
            accum<=start && address[7:0]==0 ? 15'd0 : value[8];
            held<=take ? bits : 8'd0;
        end
    end
endmodule
