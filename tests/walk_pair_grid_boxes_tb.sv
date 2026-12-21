// Exercise the hierarchy sequencer against an unsliced canonical graph.
// All possible rows are available to the mock memory behind intermittent
// stalls. Only the DUT determines which components, hits and arcs survive.
module walk_pair_grid_boxes_tb;
    reg clk=0, rst=1, start=0, push=0;
    reg [9:0] period;
    reg [15:0] through;
    reg [8:0] blocks;
    reg [3:0] levels;
    reg [27:0] hit;
    wire req;
    wire [2:0] op;
    wire [27:0] vid;
    wire [15:0] idx;
    reg ack=0,last,empty;
    reg [27:0] resolved;
    reg [47:0] pos;
    reg [133:0] item;
    wire win,done,fault;
    wire [15:0] radius,pending;
    wire [47:0] key;
    wire [223:0] members;
    wire [31:0] owners;
    wire [55:0] masks;
    walk_pair_grid_boxes dut(.*);

    reg [47:0] points [0:65535];
    reg [27:0] dest [0:524287], first_id [0:255];
    reg [21:0] labels [0:524287];
    integer base [0:255], count [0:255];
    integer degree [0:65535], pointer [0:65535];
    integer edges,vertices,nhits,step=0,i,j,k,b,v,row,slot;
    reg [46:0] held=0;

    task tick;
        begin #1; clk=1; #1; clk=0; #1; step=step+1; end
    endtask
    initial begin
        tick(); rst=0;
        if ($fscanf('h80000000,"%d %d %d %d %d",blocks,period,levels,through,nhits)!=5)
            $fatal(1,"bad header");
        edges=0;
        vertices=0;
        for (b=0;b<blocks;b=b+1) begin
            if ($fscanf('h80000000,"%h %d",first_id[b],count[b])!=2) $fatal(1,"bad block");
            base[b]=vertices;
            for (v=0;v<count[b];v=v+1) begin
                if ($fscanf('h80000000,"%h %d",points[vertices],degree[vertices])!=2)
                    $fatal(1,"bad point");
                pointer[vertices]=edges;
                for (k=0;k<degree[vertices];k=k+1) begin
                    if ($fscanf('h80000000,"%h %h",dest[edges],labels[edges])!=2)
                        $fatal(1,"bad edge");
                    edges=edges+1;
                end
                vertices=vertices+1;
            end
        end
        for (i=0;i<nhits;i=i+1) begin
            if ($fscanf('h80000000,"%h",hit)!=1) $fatal(1,"bad hit");
            push=1; tick();
        end
        push=0; start=1; tick(); start=0;
        while (!done) begin
            if (step>2000000) $fatal(1,"timeout");
            if (win) $display("W %d %h %h %h %h",radius,key,members,owners,masks);
            item=0; ack=0; pos=0; empty=0; last=1;
            if (held && (!req || held!={op,vid,idx})) $fatal(1,"changed request");
            held=0;
            if (req && step%7==2) held={op,vid,idx};
            else if (req) begin
                ack=1;
                b=vid[27:20];
                if (b>=blocks) $fatal(1,"bad block id");
                if (op==5) begin
                    // Loose interval bounds. The hierarchy still needs
                    // its own coordinate test including the time cutoff.
                    empty=count[b]==0;
                    item[27:0]=first_id[b];
                    item[55:28]=first_id[b]+count[b]-1;
                end else begin
                    if (vid<first_id[b] || vid>=first_id[b]+count[b]) $fatal(1,"bad lookup");
                    row=base[b]+vid-first_id[b];
                    pos=points[row];
                    resolved=vid;
                    if (op==4) begin
                        slot=pointer[row]+idx;
                        last=idx+1>=degree[row];
                        empty=idx>=degree[row];
                        if (!empty) begin
                            item[27:0]=dest[slot];
                            item[133:112]=labels[slot];
                        end
                    end else if (op!=0) $fatal(1,"unexpected op");
                end
            end
            tick();
        end
        $display("D %d %d %d",fault,pending,step);
        $finish(0);
    end
endmodule
