// Protocol and alias regression for the geometry front end. Deliberately
// permute page order and stall every other read. All coordinates are bins.
module walk_pair_grid_filter_tb;
    reg clk=0,rst,push,start;
    reg [1:0] policy;
    reg [27:0] hit;
    reg [47:0] hit_pos;
    reg [9:0] hit_raw_x;
    wire [9:0] width=56,period=56;
    wire req,done,fault,packet_valid;
    wire [2:0] op;
    wire [27:0] vid;
    wire [15:0] idx;
    wire [1:0] event_kind;
    wire [127:0] event_slots;
    wire [133:0] event_a,event_b;
    wire [7:0] packet;
    wire [13:0] delta;
    reg ack,empty,last;
    reg [133:0] item;
    walk_pair_grid_filter #(.CAP(8)) dut(.*);

    // A, B and the absent detector X collide in the active ID table.
    // H and J collide in the possible-endpoint table.
    localparam [27:0] A=1, B=1024, X=2051, C=3075, D=3076, H=2, J=259;
    integer job,ticks,claims,left;
    reg [13:0] charge;
    always @* begin
        empty=1; last=1; item=0;
        if (job==1 && op==1 && vid==D) begin
            empty=0;
            last=idx==3;
            // One miss, one competing proposal, and two equal supports
            // whose signs require stable physical ordering.
            case(idx)
                0: item={22'd9,D,C,B,X};
                1: item={22'd3,28'b0,D,C,B};
                2: item={22'd7,28'b0,D,C,A};
                3: item={22'd5,28'b0,D,C,A};
            endcase
        end else if (job==2 && op==3) begin
            // The common detector H is silent. Probe every colliding ID.
            empty=0;
            last=idx==(vid==B ? 2 : 1);
            item=idx==0 ? vid : idx==1 ? H : J;
        end else if (job==2 && op==2) begin
            // Skip an unavailable row and hold both inverse cursors.
            last=idx==1;
            empty=idx==0;
            item=vid==A ? {22'd9,56'b0,H,A} : {22'd4,56'b0,B,H};
        end
    end

    task tick;
        begin
            #1; clk=1; #1; clk=0; #1;
            ticks=ticks+1;
            if (ticks>1500) $fatal(1,"timeout");
            if (!rst && fault && job!=4) $fatal(1,"unexpected failure");
            if (event_kind==1 || event_kind==2) begin
                claims=claims+1;
                if (job==1 && (event_slots!=={64'b0,16'd4,16'd0,16'd3,16'd1}
                               || event_kind!=1)) $fatal(1,"bad remapped ordering");
                if (job==2 && (event_kind!=2 || event_a[27:0]!=A || event_b[27:0]!=H))
                    $fatal(1,"bad hidden cancellation");
            end
            if (event_kind==3) left=left+1;
            if (packet_valid) charge=charge^delta;
        end
    endtask
    task put(input [27:0] id,input [15:0] t,input [9:0] x);
        begin
            push=1; hit=id; hit_raw_x=x; hit_pos={t,6'b0,x,16'd1};
            tick();
            push=0;
        end
    endtask
    reg [46:0] held;
    initial begin
        for (job=0;job<5;job=job+1) begin
            ticks=0; charge=0; claims=0; left=0;
            rst=1; start=0; push=0; ack=0; policy=job==2;
            tick(); rst=0;
            case(job)
                1: begin put(A,8,0); put(B,3,0); put(C,4,0); put(D,6,0); end
                2: begin put(A,8,55); put(B,4,0); end
                3: begin put(A,3,0); put(B,7,0); put(C,8,0); put(D,2051,0); end
                4: begin put(A,0,1); put(A,1,1); end
            endcase
            if (job!=4) begin
                start=1; tick(); start=0;
                while (!done) begin
                    if (req) begin
                        held={op,vid,idx};
                        tick();
                        if (!req || {op,vid,idx}!==held) $fatal(1,"unstable request");
                        ack=1;
                    end
                    tick();
                    ack=0;
                end
            end
            case(job)
                0: if (claims || left || charge) $fatal(1,"empty input");
                1: if (claims!=1 || left!=1 || charge!=7 || dut.page_count!=3)
                       $fatal(1,"vote, missed hit or tie");
                2: if (claims!=1 || left || charge!=13 || dut.near_count!=1)
                       $fatal(1,"missing cancellation at wrap");
                3: if (claims || left!=4 || dut.near_count!=2)
                       $fatal(1,"time bucket collision");
                4: if (!fault) $fatal(1,"duplicate ID");
            endcase
        end
        $finish;
    end
endmodule
