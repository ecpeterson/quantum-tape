// A one-block in-memory geometry service. All vertices and arcs remain
// present, including future rows. The DUT chooses its own working graph.
module walk_pair_window_boxes_tb;
    reg clk=0,rst=1,push=0,start=0,terminal;
    reg [27:0] hit;
    reg [47:0] hit_pos;
    reg [15:0] through;
    wire [8:0] blocks=1;
    wire req,done,fault,win;
    wire [2:0] op;
    wire [27:0] vid;
    wire [15:0] idx;
    reg ack=0,last,empty;
    reg [27:0] resolved;
    reg [47:0] pos;
    reg [133:0] item;
    wire [15:0] radius,pending,occupancy;
    wire [47:0] key;
    wire [223:0] members;
    wire [31:0] owners;
    wire [55:0] masks;
    walk_pair_window_boxes #(.CAP(16)) dut(.*);

    reg [47:0] point [0:1024];
    reg [27:0] dest [0:8191];
    reg [13:0] label [0:8191];
    integer degree [0:1024], base [0:1024];
    integer n,edges,cuts,i,j,step=0,g,hits,reads,previous=-10;
    task tick;
        begin
            #1; clk=1; #1; clk=0; #1;
            step=step+1;
            if(step>=2000000) $fatal(1,"timeout");
            if(fault) begin
                $display("F %d",g);
                $finish(0);
            end
        end
    endtask
    initial begin
        tick(); rst=0;
        if($fscanf('h80000000,"%d %d",n,cuts)!=2) $fatal(1,"bad header");
        edges=0;
        for(i=1;i<=n;i=i+1) begin
            if($fscanf('h80000000,"%h %d",point[i],degree[i])!=2) $fatal(1,"bad vertex");
            base[i]=edges;
            for(j=0;j<degree[i];j=j+1) begin
                if($fscanf('h80000000,"%d %d",dest[edges],label[edges])!=2) $fatal(1,"bad arc");
                edges=edges+1;
            end
        end
        for(g=0;g<cuts;g=g+1) begin
            if($fscanf('h80000000,"%d %d %d",through,terminal,hits)!=3) $fatal(1,"bad cut");
            reads=0;
            for(i=0;i<hits;i=i+1) begin
                if($fscanf('h80000000,"%d %h",hit,hit_pos)!=2) $fatal(1,"bad hit");
                push=1; tick();
            end
            push=0; start=1; tick(); start=0;
            while(!done) begin
                if(win) begin
                    if(step-previous<5) $fatal(1,"packet overrun");
                    previous=step;
                    if(owners!=0 || masks[55:14]!=0) $fatal(1,"wrong lane");
                    $display("W %d %d %h %h %h",g,radius,key,members,masks);
                end
                ack=req && step%4!=1;
                item=0; empty=0; last=1; pos=0; resolved=vid;
                if(ack) begin
                    reads=reads+1;
                    if(op==5) begin
                        item[27:0]=1;
                        item[55:28]=n;
                    end else begin
                        if(!vid || vid>n) $fatal(1,"bad id");
                        pos=point[vid];
                        if(op==4) begin
                            empty=idx>=degree[vid];
                            last=idx+1>=degree[vid];
                            if(!empty) begin
                                item[27:0]=dest[base[vid]+idx];
                                item[125:112]=label[base[vid]+idx];
                            end
                        end else if(op!=0) $fatal(1,"bad lookup");
                    end
                end
                tick();
            end
            $display("D %d %d %d %d",g,pending,occupancy,reads);
            ack=0; tick();
            if(done) $fatal(1,"done must pulse");
        end
        $finish(0);
    end
endmodule
