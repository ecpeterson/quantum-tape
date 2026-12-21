// Buffer physical pin rows while the stationary Y reader finishes at E.
// Each push advances one round. Hold ready low through the face_valid
// edge. That edge amends the contraction half of the first queued row,
// even if the row arrives on this same edge or later. The expansion
// half goes to the next walking comparison unchanged.
module walk_lake_reader_fifo #(
    parameter integer D=7, DEPTH=2*(2*D+2)
) (
    input wire clk,rst,
    input wire push_valid,
    output wire push_ready,
    input wire [56*(D+1)*(D+1)-1:0] push_pins,
    input wire face_valid,
    input wire [28*(D+1)*(D+1)-1:0] face_pins,
    output wire valid,
    input wire ready,
    output wire [56*(D+1)*(D+1)-1:0] pins,
    output wire [$clog2(DEPTH+1)-1:0] fill
);
    localparam integer B=(D+1)*(D+1), M=28*B;
    localparam integer PTR=DEPTH>1 ? $clog2(DEPTH) : 1;
    reg [PTR-1:0] rd,wr;
    reg [$clog2(DEPTH+1)-1:0] count;
    assign fill=count;
    assign valid=count!=0;
    wire pop=valid && ready;
    assign push_ready=count<DEPTH || pop;
    wire push=push_valid && push_ready;

    always @(posedge clk) begin
        if(rst) begin rd<=0; wr<=0; count<=0; end
        else begin
            if(push) wr<=wr==DEPTH-1 ? 0 : wr+1'b1;
            if(pop) rd<=rd==DEPTH-1 ? 0 : rd+1'b1;
            if(push!=pop) count<=push ? count+1'b1 : count-1'b1;
        end
    end

    // Only addresses and enables are shared. No row moves between panels.
    // The sink samples the old head before a full-queue write replaces it.
    generate for(genvar g=0;g<28;g=g+1) begin: panel
        reg [2*B-1:0] rows[0:DEPTH-1];
        reg [B-1:0] face;
        wire [2*B-1:0] head=rows[rd];
        always @(posedge clk) begin
            if(!rst && push)
                rows[wr]<={push_pins[M+g*B+:B],push_pins[g*B+:B]};
            if(rst) face<=0;
            else if(face_valid) face<=face_pins[g*B+:B];
            else if(pop) face<=0;
        end
        assign pins[g*B+:B]=valid ? head[0+:B] ^ face : {B{1'b0}};
        assign pins[M+g*B+:B]=valid ? head[B+:B] : {B{1'b0}};
    end endgenerate
endmodule
