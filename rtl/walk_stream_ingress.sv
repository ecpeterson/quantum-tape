// Row FIFO and detector serializer. A successful row_valid/row_ready
// transfer reserves all of row_hits, including an empty row. Emit set
// bits in increasing row_base + bit order, then one end token. out_last
// is set only on the end token of a row marked row_last. ID must suffice
// for the entire detector address space. DEPTH includes the active row.
//
// Connect to a one-cycle synchronous, unconditional geometry ROM:
//   always_ff @(posedge clk) xy_data <= rom[xy_addr];
// The address repeats during a stall to keep coordinates stable. The
// end token has zero ID and coordinates. A continuous supply of rows
// yields one output token per clock, also across empty rows.
module walk_stream_ingress #(
    parameter integer M=400, ID=16, DEPTH=8, C=6
) (
    input wire clk, rst, row_valid, row_last,
    input wire [M-1:0] row_hits,
    input wire [ID-1:0] row_base,
    output wire row_ready,
    output wire [ID-1:0] xy_addr,
    input wire [2*C-1:0] xy_data,
    output logic out_valid, out_end, out_last,
    output logic [ID-1:0] out_id,
    output wire [C-1:0] out_x, out_y,
    input wire out_ready
);
    localparam integer COUNT=$clog2(DEPTH+1);
    localparam integer INDEX=M>1 ? $clog2(M) : 1;
    localparam integer BANK=16, NB=(M+BANK-1)/BANK;
    logic [COUNT-1:0] used;
    logic [M-1:0] hits;
    logic [ID-1:0] base;
    logic last;

    // Two small priorities avoid a carry chain as wide as the full row.
    wire [NB*BANK-1:0] padded = hits;
    wire [NB-1:0] occupied, first;
    wire [NB*BANK-1:0] pick;
    assign first = occupied & -occupied;
    for (genvar b=0; b<NB; b=b+1) begin : bank
        wire [BANK-1:0] part = padded[b*BANK+:BANK];
        assign occupied[b] = |part;
        assign pick[b*BANK+:BANK] = first[b] ? part & -part : 0;
    end
    function automatic [M-1:0] index_mask(input integer j);
        integer i;
        for (i=0; i<M; i=i+1) index_mask[i] = (i >> j) & 1;
    endfunction
    wire [INDEX-1:0] offset;
    for (genvar j=0; j<INDEX; j=j+1)
        assign offset[j] = |(pick[M-1:0] & index_mask(j));

    wire advance = !out_valid || out_ready;
    wire issue = used!=0 && advance;
    wire finish = !(|occupied);
    wire pop = issue && finish;
    assign row_ready = !rst && (used<DEPTH || pop);
    wire push = row_valid && row_ready;
    wire [ID-1:0] address = base + offset;
    assign xy_addr = rst ? 0 : !advance ? out_id :
                     issue && !finish ? address : 0;
    assign {out_x,out_y} = out_valid && !out_end ? xy_data : {2*C{1'b0}};

    always_ff @(posedge clk) begin
        if (rst) begin
            out_valid <= 0;
            out_end <= 0;
            out_last <= 0;
            out_id <= 0;
        end else if (advance) begin
            out_valid <= issue;
            out_end <= issue && finish;
            out_last <= issue && finish && last;
            out_id <= xy_addr;
        end
    end

    // The oldest queued row enters the active register on the same edge
    // as the preceding end token. If nothing is queued, bypass the FIFO.
    wire [M+ID:0] incoming = {row_last,row_base,row_hits};
    wire [M+ID:0] next_row;
    if (DEPTH>1) begin : fifo
        localparam integer D=DEPTH-1, PTR=D>1 ? $clog2(D) : 1;
        logic [M+ID:0] queue [0:D-1];
        logic [PTR-1:0] head, tail;
        wire dequeue = pop && used>1;
        wire enqueue = push && used!=0 && (!pop || used>1);
        assign next_row = dequeue ? queue[head] : incoming;
        // A simultaneous enqueue and dequeue from a full FIFO samples
        // the old head before that location is written at the edge.
        always_ff @(posedge clk) begin
            if (enqueue) queue[tail] <= incoming;
            if (rst) begin
                head <= 0;
                tail <= 0;
            end else begin
                if (dequeue) head <= head==D-1 ? 0 : head+1'b1;
                if (enqueue) tail <= tail==D-1 ? 0 : tail+1'b1;
            end
        end
    end else begin : bypass
        assign next_row = incoming;
    end

    always_ff @(posedge clk) begin
        if (rst) used <= 0;
        else begin
            if (push && !pop) used <= used+1'b1;
            if (pop && !push) used <= used-1'b1;
            if (pop || used==0 && push) {last,base,hits} <= next_row;
            else if (issue) hits <= hits & ~pick[M-1:0];
        end
    end
endmodule
