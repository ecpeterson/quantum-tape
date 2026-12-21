// One physical read trajectory. Capture events, data and occupancy all
// need independent state. A shared timer upset could otherwise make
// every copy sample a perfectly good measurement on the wrong row.
module walk_lake_capture #(
    parameter integer D=7, SLOT=328
)(
    input wire clk,rst,arm,step,consume,
    input wire [9:0] span,
    input wire [1:0] late,
    input wire [3:0] physical_raw,
    output wire [17:0] state
);
    reg [1:0] delayed;
    reg [9:0] left;
    reg [3:0] store;
    reg full,invalid;
    wire [3:0] mask = {2'b00,delayed};
    wire [9:0] tail = |delayed ? 2*D+2 : 0;
    wire first = step && left>tail && span>=left-tail;
    wire last = step && left!=0 && span>=left;
    assign state={invalid,full,delayed,left,store};
    always @(posedge clk) begin
        if(rst) begin left<=0; delayed<=0; full<=0; invalid<=0; store<=0; end
        else begin
            if(arm) begin
                if(left!=0 || full) invalid<=1;
                left<=SLOT+(|late ? 2*D+2 : 0);
                delayed<=late;
            end else if(step && left!=0) begin
                left<=last ? 0 : left-span;
                if(last) full<=1;
                if(first) store<=physical_raw & (last ? 4'hf : ~mask);
                else if(last) store<=(store & ~mask) | (physical_raw & mask);
            end
            if(consume) begin
                if(!full) invalid<=1;
                full<=0;
            end
        end
    end
endmodule

// Register at the physical read interface. No wait on matching, the
// comparison FIFO, or a Pauli frame. Two X reports can arrive together.
// A Y report is only available at the end of its stationary pitch.
// One outstanding record suffices: retirement precedes the next read.
module walk_lake_samples #(
    parameter integer D=7, SLOT=328
)(
    input wire clk,rst,arm,step,consume,
    input wire [9:0] span,  // one for hardware, >1 for quiet co-simulation
    input wire [1:0] late, // bit mask of stationary meters
    input wire [3:0] physical_raw,
    output wire [3:0] data,
    output wire pending,valid,fault
);
    wire [17:0] trajectory[0:2];
    for(genvar g=0;g<3;g=g+1) begin: replica
        (* keep_hierarchy="yes", dont_touch="yes" *)
        walk_lake_capture #(.D(D),.SLOT(SLOT)) track(
            .state(trajectory[g]),.*
        );
    end
    wire [17:0] chosen;
    wire [2:0] pairs;
    reg [2:0] bad;
    reg lost;
    walk_lake_control_vote #(.WIDTH(18)) vote(
        .a(trajectory[0]),.b(trajectory[1]),.c(trajectory[2]),
        .bad(bad),.pairs(pairs),.word(chosen)
    );
    wire invalid,full;
    wire [9:0] left;
    wire [1:0] delayed;
    assign {invalid,full,delayed,left,data}=chosen;
    assign fault=lost || !(|pairs) || invalid;
    assign pending=(left!=0 || full) && !fault;
    assign valid=full && !fault;
    always @(posedge clk) begin
        if(rst) begin bad<=0; lost<=0; end
        else begin
            bad<=~{pairs[1]||pairs[2],pairs[0]||pairs[2],pairs[0]||pairs[1]};
            lost<=fault;
        end
    end
endmodule
