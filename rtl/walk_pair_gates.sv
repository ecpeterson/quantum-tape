// One physical gate lane. The shared instruction gives a segment address,
// the running measurement count and the number of input check variables.
// Drive start for one edge when idle. Take one bundle on valid && enable,
// advancing the physical clock only after layer_last. An empty layer has
// one explicit no-op bundle. The partner lane may stop us at the barrier.
//
// Lane i occupies gates[28*i+:28] = {opcode,first site,second site}.
// 0 pad, 1 R, 2 RX, 3 RT, 4 CX, 5 M, 6 MX, 7 CZ, 8 H, 9 C_XYZ,
// 10 C_ZYX, 11 SQRT_X. The first site controls CX. Site 56*y+floor(x/2)
// uses the local strip's doubled coordinates. Each of the three memories
// below is synchronous and single-ported. All additions wrap at 12 bits.
module walk_pair_gates #(
    parameter SEGMENTS="gate_segment.hex",
    parameter WORDS="gate_word.hex",
    parameter VECTORS="gate_vector.hex"
)(
    input wire clk,rst,start,enable,
    input wire [39:0] descriptor,
    output wire valid,last,layer_last,
    output reg fault,
    output reg [2:0] layer,
    output wire [223:0] gates,
    output wire [3:0] gate_count,read_count,
    // readout counts physical results since template start. row_readout
    // also reserves the virtual input check prefix in the opening row.
    output reg [16:0] readout,
    output reg [9:0] row_readout,
    output reg [8:0] mpp_count
);
    reg [32:0] segments [0:8191];
    reg [24:0] words [0:65535];
    reg [195:0] vectors [0:4095];
`ifdef SYNTHESIS
    initial begin
        $readmemh(SEGMENTS,segments);
        $readmemh(WORDS,words);
        $readmemh(VECTORS,vectors);
    end
`else
    string folder;
    initial begin
        if(!$value$plusargs("MICRO=%s",folder)) $fatal(1,"missing gate microcode");
        $readmemh({folder,"/gate_segment.hex"},segments);
        $readmemh({folder,"/gate_word.hex"},words);
        $readmemh({folder,"/gate_vector.hex"},vectors);
    end
`endif
    localparam IDLE=0,SEGMENT=1,FIRST=2,FILL=3,RUN=4;
    reg [2:0] state;
    reg [12:0] address;
    reg [32:0] segment;
    reg [15:0] next_word;
    reg [24:0] word;
    reg [195:0] vector;
    reg [11:0] base;
    reg end_word;

    wire [3:0] op=segment[31:28];
    assign valid=state==RUN;
    assign layer_last=valid && end_word && segment[32];
    assign last=layer_last && layer==5;
    assign gate_count=valid ? vector[195:192] : 0;
    assign read_count=(op==5 || op==6) ? gate_count : 0;
    for(genvar k=0;k<8;k=k+1) begin : issue
        wire [11:0] q=base+vector[24*k+12+:12];
        wire [11:0] r=base+vector[24*k+:12];
        assign gates[28*k+:28]=gate_count>k ? {op,q,(op==4 || op==7) ? r : 12'd0} : 0;
    end

    // Keep a one-word lookahead so a long layer issues a bundle every edge.
    // An unaccepted bundle freezes the pipeline including the counters.
    wire load_vector=state==FILL || (valid && enable && !end_word);
    wire [15:0] word_address=state==FIRST ? segment[15:0] : next_word;
    always @(posedge clk) begin
        if(state==SEGMENT) segment<=segments[address];
        if(state==FIRST || (load_vector && !word[24])) begin
            word<=words[word_address];
            next_word<=word_address+1'b1;
        end
        if(load_vector) begin
            vector<=vectors[word[11:0]];
            base<=segment[27:16]+word[23:12];
            end_word<=word[24];
        end
        if(rst) begin
            state<=IDLE; fault<=0; layer<=0;
            readout<=0; row_readout<=0; mpp_count<=0;
        end else begin
            if(start && (state!=IDLE || descriptor[39] || descriptor[38:26]==0)) fault<=1;
            case(state)
                IDLE: if(start) begin
                    state<=SEGMENT; layer<=0;
                    address<=descriptor[38:26];
                    readout<=descriptor[25:9];
                    row_readout<={1'b0,descriptor[8:0]};
                    mpp_count<=descriptor[8:0];
                end
                SEGMENT: state<=FIRST;
                FIRST: state<=FILL;
                FILL: state<=RUN;
                RUN: if(enable) begin
                    if(gate_count>8 || op>11 || (op==0)!=(gate_count==0)) fault<=1;
                    readout<=readout+{13'd0,read_count};
                    row_readout<=row_readout+{6'd0,read_count};
                    if(end_word) begin
                        address<=address+1'b1;
                        if(layer_last && !last) layer<=layer+1'b1;
                        state<=last ? IDLE : SEGMENT;
                    end
                end
                default: fault<=1;
            endcase
        end
    end
endmodule
