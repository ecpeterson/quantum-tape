// One round issues four instruction fields in turn. The two exit fields
// at a cut are comparison-only. Both physical lanes then execute each of
// six layers together. No host descriptor, address or detector crosses
// the gate link. Each accepted measurement bundle returns its outcomes
// in lane order. Only the final ideal scoring probes use the same wires at end of run.
module walk_pair_front(
    input wire clk,rst,start,terminal,advance,align,
    input wire [47:0] addresses,
    input wire [7:0] slot,
    input wire [1:0] plane,
    output wire [15:0] sensor,
    output wire [63:0] ids,
    output wire [27:0] measured_packets,
    output wire complete,fault,bind_row,
    output wire [11:0] instruction,
    output wire [53:0] layout_word,
    input wire gate_ready,
    input wire [15:0] read_bits,
    output wire [1:0] gate_valid,
    output wire [447:0] gate_words,
    output wire [2:0] gate_layer,
    output wire layer_end,scoring
);
    localparam IDLE=0, FETCH=1, ISSUE=2, START=3, RUN=4, EXIT=5, FINISH=6;
    reg [2:0] state;
    reg [1:0] port;
    reg error;
    reg [247:0] station [0:4095];
`ifdef SYNTHESIS
    initial $readmemh("station.hex",station);
`else
    string folder;
    initial begin
        if(!$value$plusargs("MICRO=%s",folder)) $fatal(1,"missing shared instructions");
        $readmemh({folder,"/station.hex"},station);
    end
`endif
    reg [247:0] word;
    reg [555:0] descriptors;
    reg [79:0] gates;
    reg [29:0] flow_ptr;
    assign instruction=addresses[port*12+:12];
    assign layout_word=word[232:179];
    assign bind_row=state==ISSUE && instruction!=0;
    assign scoring=state==EXIT;
    assign complete=state==FINISH;

    wire [1:0] ready,last,barrier,invalid;
    wire [2:0] layer[0:1];
    wire [3:0] reads[0:1],count[0:1];
    wire [9:0] ordinal[0:1];
    reg [1023:0] record[0:1];
    reg [1023:0] probes;
    reg [5:0] beat;
    wire [39:0] sizes;
    wire mismatch;
    assign gate_layer=layer[0];
    assign layer_end=&barrier;
    for(genvar g=0;g<2;g=g+1) begin : lanes
        wire [8:0] prefix;
        wire [16:0] measured;
        wire [223:0] bundle;
        // A faster lane parks at its final bundle. Gate pins use the
        // strip's local site numbering. Lane 1 starts 1792 sites higher.
        assign gate_valid[g]=ready[g] && (!barrier[g] || layer_end);
        assign gate_words[g*224+:224]=bundle;
        wire take=gate_valid[g] && gate_ready;
        walk_pair_gates emitter(.clk(clk),.rst(rst),.start(state==START),
            .enable(take),.descriptor(gates[g*40+:40]),.valid(ready[g]),
            .last(last[g]),.layer_last(barrier[g]),.fault(invalid[g]),
            .layer(layer[g]),.gates(bundle),.gate_count(count[g]),.read_count(reads[g]),
            .row_readout(ordinal[g]),.readout(measured),.mpp_count(prefix));
        walk_pair_logical logicals(.clk(clk),.rst(rst),.start(state==START),
            .address(addresses[24+g*12+:12]),.pointer(flow_ptr[g*15+:15]),
            .take(take && reads[g]!=0),.bits(read_bits[8*g+:8]),
            .packet(measured_packets[g*14+:14]));
        always @(posedge clk) begin
            if(rst || start) record[g]<=0;
            else if(take && reads[g]!=0)
                for(integer k=0;k<8;k=k+1)
                    if(k<reads[g]) record[g][ordinal[g]+k]<=read_bits[g*8+k];
        end
    end
    wire [4095:0] history={record[1],record[0],512'd0,probes[1023:512],512'd0,probes[511:0]};
    walk_pair_compare comparisons(.clk(clk),.rst(rst),.advance(advance),
        .align(align),.descriptors(descriptors),.raw(history),.slot(slot),.plane(plane),
        .sensor(sensor),.ids(ids),.probes(sizes),.fault(mismatch));
    assign fault=error || mismatch || |invalid;
    always @(posedge clk) begin
        if(rst) begin
            state<=IDLE; error<=0; port<=0; probes<=0;
        end else begin
            if(start && state!=IDLE) error<=1;
            case(state)
                IDLE: if(start) begin port<=0; state<=FETCH; probes<=0; beat<=0; end
                FETCH: begin word<=station[instruction]; state<=ISSUE; end
                ISSUE: begin
                    descriptors[port*139+:139]<=word[138:0];
                    if(instruction!=0 && (!layout_word[15:0] ||
                        (word[15:0]!=0 && word[15:0]!=layout_word[15:0]))) error<=1;
                    if(port[1]) begin
                        flow_ptr[port[0]*15+:15]<=word[247:233];
                        gates[port[0]*40+:40]<=word[178:139];
                        if(!terminal && (!word[178:165] || word[147:139]!=word[34:26])) error<=1;
                    end
                    port<=port+1'b1;
                    state<=port==3 ? (terminal ? EXIT : START) : FETCH;
                end
                START: state<=RUN;
                RUN: begin
                    if(layer[0]!=layer[1] || (layer_end && (last[0]!=last[1]))) error<=1;
                    if(gate_ready && &last) state<=FINISH;
                end
                // Test-only boundary condition. No extra probe wires.
                EXIT: if(gate_ready) begin
                    probes[beat*8+:8]<=read_bits[7:0];
                    probes[512+beat*8+:8]<=read_bits[15:8];
                    beat<=beat+1'b1;
                    if(&beat) state<=FINISH;
                end
                FINISH: begin
                    if(!terminal && (ordinal[0]!=descriptors[294+:10] ||
                                     ordinal[1]!=descriptors[433+:10])) error<=1;
                    state<=IDLE;
                end
                default: error<=1;
            endcase
        end
    end
endmodule
