// Connect the walking pin panels and late stationary T/Y or MY face to
// walk_lake_system. Ordinary rows take the combinational path. While
// the reader is busy, accept one uncompressed row per physical cycle.
// Preserve that FIFO order until the decoder has caught up. The pins
// on the reader's local port are at E, even though they arrive later.
module walk_lake_reader_input #(
    parameter integer D=7, DEPTH=2*(2*D+2),
    localparam integer M=28*(D+1)*(D+1)
) (
    input wire clk,rst,
    input wire [1:0] kind,
    input wire source_ready,source_valid,
    input wire [M-1:0] reader_face,
    input wire in_valid,buffer_inhibit,
    output wire in_ready,
    input wire [2*M-1:0] in_pins,
    input wire [9:0] in_count,
    output wire row_valid,
    input wire row_ready,
    output wire [2*M-1:0] pins,
    output wire [9:0] row_count,
    output wire [$clog2(DEPTH+1)-1:0] fill
);
    // Stationary instruments share one port. While parked the physical
    // producer keeps walking. OPEN waits at the launch output boundary,
    // WALK at the Y-read input boundary. Neither accepts decoder rows.
    wire parked=(kind==2 || kind==0) && source_ready;
    wire queued, space;
    wire [2*M-1:0] head;
    // If acquisition was itself delayed, the first sample still owes
    // the face XOR. Route it through storage before allowing bypass.
    reg awaiting_row;
    always @(posedge clk) begin
        if(rst) awaiting_row<=0;
        else if(parked && source_valid)
            awaiting_row<=!queued && !(in_valid && in_ready) && |reader_face;
        else if(in_valid && in_ready) awaiting_row<=0;
    end
    wire buffering=parked || queued || awaiting_row;
    // On bypass, present the offer unchanged to the controller vote.
    // Acceptance and the fault interlock both depend on this proposal.
    // A physical fence can only block new buffer writes. Leave the
    // decoder free to finish queued rows and receive the late face.
    assign row_valid=queued || (!awaiting_row && in_valid);
    assign pins=queued ? head : in_pins;
    assign row_count=queued ? 10'd1 : in_count;
    wire buffer_allowed=!buffer_inhibit && in_count==1;
    assign in_ready=buffering ? space && buffer_allowed : row_ready;
    walk_lake_reader_fifo #(.D(D),.DEPTH(DEPTH)) backlog(
        .clk(clk),.rst(rst),
        .push_valid(buffering && in_valid && buffer_allowed),
        .push_ready(space),.push_pins(in_pins),
        .face_valid(parked && source_valid),.face_pins(reader_face),
        .valid(queued),.ready(row_ready),.pins(head),.fill(fill)
    );
endmodule
