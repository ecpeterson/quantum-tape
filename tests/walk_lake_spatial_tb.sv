// All 56 engines at once. Keep a pinned charge alive through L3,
// then superpose a fresh pair just before a full-pitch transfer.
module walk_lake_spatial_tb;
    localparam integer D=7,N=28,W=99*N;
    reg clk=0,rst=1,accept=0;
    reg [31:0] now=0;
    reg [56*N-1:0] hits=0;
    wire busy,active,can_push,rejected,received,geometry_fault;
    wire [3:0] reached;
    walk_lake_spatial #(.D(D),.PHASE(1)) dut(
        .clk(clk),.rst(rst),.enter(1'b0),.leave(1'b0),.settle(1'b0),
        .accept(accept),.probe(1'b0),.now(now),.row_count(10'd1),
        .kind(2'd0),.count(4'd0),.ops(96'd0),.source_word(84'd0),
        .clear_mask(84'd0),.hits(hits),.busy(busy),.active(active),
        .can_push(can_push),.rejected(rejected),.received(received),
        .geometry_fault(geometry_fault),.reached(reached),
        .recharted(),.signs()
    );

    reg [W-1:0] saved[0:55];
    integer i,west,taken,peak=0,hops=0;
    task automatic edge_step;
        begin
            #1 clk=1; #1 clk=0; #1;
            taken=taken+1;
            if(taken>41) $fatal(1,"row exceeded latency bound");
        end
    endtask
    initial begin
        edge_step();
        rst=0;
        for(now=0;now<164;now=now+1) begin
            taken=0;
            hits=0;
            for(i=0;i<56;i=i+1) begin
                if(now==0) hits[i*N+12+(i/2)%4]=1;
                if(now==62) begin
                    hits[i*N]=1; hits[i*N+4]=1;
                end
            end
            accept=1;
            edge_step();
            accept=0;
            if(now==63 && !(&dut.pending)) $fatal(1,"incomplete issue");
            while(|dut.pending) edge_step();
            if(dut.shifting) begin
                for(i=0;i<56;i=i+1) saved[i]=dut.bank[i];
                while(busy) edge_step();
                for(i=0;i<56;i=i+1) begin
                    west=14*(i/14)+(i+12)%14;
                    if(dut.bank[i]!==saved[west]) $fatal(1,"broken east link at %0d",i);
                end
                hops=hops+1;
            end
            if(taken>peak) peak=taken;
            if(rejected && now!=163) $fatal(1,"early rejection");
        end
        if(peak!=41 || hops!=10 || !received || !rejected || geometry_fault ||
           reached!=15) $fatal(1,"peak=%0d hops=%0d received=%0d reached=%0d",peak,hops,received,reached);
        $display("peak %0d, checked %0d moving banks",peak,56*hops);
    end
endmodule
