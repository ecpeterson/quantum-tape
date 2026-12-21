// Exercise the rolling physical filter independently of the station clock.
// The geometry port supplies two tiny physical dictionaries with stalls.
module walk_pair_window_filter_tb;
    reg clk=0, rst=1, push=0, start=0, terminal=0;
    reg [27:0] hit;
    reg [47:0] hit_pos;
    reg [15:0] through;
    reg [1:0] policy;
    wire req,done,fault,report_valid;
    wire [2:0] op;
    wire [27:0] vid,report_id;
    wire [15:0] idx,occupancy;
    wire [1:0] event_kind;
    wire [223:0] members;
    wire [47:0] first_pos,report_pos;
    wire [133:0] event_a,event_b;
    reg ack=0,empty,last;
    reg [133:0] item;
    walk_pair_window_filter #(.CAP(8),.HOME(0)) dut(.*);

    localparam [27:0] A=1, B=2, H=3, C=4, D=5, E=6;
    integer mode;
    always @* begin
        last=1;
        empty=1;
        item=0;
        if (mode==1 && op==1 && vid==B) begin
            // Two-hit provisional vote, also valid in mode 2 below.
            empty=0;
            item={8'd2,14'h30,56'b0,B,A};
        end
        if (mode==2 && op==3) begin
            // A and B share a silent endpoint H across the periodic seam.
            empty=0;
            item=H;
        end
        if (mode==2 && op==2) begin
            empty=0;
            if (vid==A) item={8'd1,14'h4,56'b0,H,A};
            else if (vid==B || vid==H) item={8'd3,14'h20,56'b0,H,B};
            else empty=1;
        end
        if (mode==3 && op==1 && vid==B) begin
            empty=0;
            item={8'd2,14'h30,56'b0,B,A};
        end
        if (mode==3 && op==1 && vid==D) begin
            empty=0;
            item={8'd2,14'h15,28'b0,D,C,B};
        end
    end

    integer clocks=0,claims,forwarded,reports;
    reg [7:0] reported,remaining;
    reg [15:0] first_t,first_x;
    reg [1:0] last_kind;
    reg [223:0] last_group;
    reg [133:0] first_cover,second_cover;
    reg stalled=0, expect_fault=0;
    reg [46:0] request;
    task tick;
        begin
            #1;
            if (stalled && (!req || {op,vid,idx}!==request)) $fatal(1,"unstable request");
            stalled=req && !ack;
            request={op,vid,idx};
            clk=1; #1; clk=0; #1;
            ack=stalled;
            clocks=clocks+1;
            if (clocks>40000) $fatal(1,"timeout");
            if (fault!==1'b0 && !rst && !expect_fault)
                $fatal(1,"fault in mode %0d at t=%0d state=%0d",mode,through,dut.state);
            if (report_valid) begin
                if (reported[report_id]) $fatal(1,"report repeated");
                if (report_pos[31:16]>=14 || report_pos[47:32]>through)
                    $fatal(1,"halo or future report");
                reports=reports+1;
                reported[report_id]=1;
            end
            if (event_kind==1 || event_kind==2) begin
                claims=claims+1;
                first_t=first_pos[47:32];
                first_x=first_pos[31:16];
                last_kind=event_kind;
                last_group=members;
                first_cover=event_a;
                second_cover=event_b;
            end
            if (event_kind==3) begin
                if (remaining[members[27:0]] || |members[223:28] || |event_a || |event_b)
                    $fatal(1,"bad survivor");
                remaining[members[27:0]]=1;
                forwarded=forwarded+1;
            end
        end
    endtask
    task fresh(input integer m);
        begin
            mode=m; policy=m==2;
            rst=1; terminal=0; start=0; push=0; expect_fault=0;
            tick(); rst=0;
            reports=0; claims=0; forwarded=0;
            reported=0; remaining=0;
        end
    endtask
    task put(input [27:0] id,input [15:0] t,input [15:0] x);
        begin
            push=1; hit=id; hit_pos={t,x,16'd2};
            tick(); push=0;
        end
    endtask
    task sweep(input [15:0] upto,input final_row);
        begin
            through=upto; terminal=final_row;
            start=1; tick(); start=0;
            while (!done && !fault) tick();
            if (final_row && !fault && occupancy!==0) $fatal(1,"terminal history");
        end
    endtask

    integer i;
    initial begin
        // Send a halo pair across x=13/14, interleaved with even and odd
        // runs of an ID. A claim can commit before its last member matures.
        fresh(1);
        put(E,6,3); put(B,4,14); put(D,3,9); put(A,2,13);
        put(E,6,3); put(D,3,9); put(E,6,3);
        if (occupancy!=7) $fatal(1,"raw count");
        sweep(6,0);
        if (occupancy!=3 || reported!=2 || claims!=1 || forwarded ||
            first_t!=2 || first_x!=13 || first_cover[133:112]!={8'd2,14'h30} ||
            last_group!={112'd0,B,56'd0,A}) $fatal(1,"provisional vote");
        sweep(10,0);
        if (occupancy!=2 || claims!=1 || forwarded!=1 || remaining!=(1<<E))
            $fatal(1,"retained overlap or forwarding");
        sweep(14,0);
        if (occupancy!=0 || claims!=1 || reports!=2) $fatal(1,"failed compaction");
        put(C,15,10); sweep(15,1);
        if (forwarded!=2 || !remaining[C] || claims!=1) $fatal(1,"terminal survivor");

        // Both halves of a wrapped cancellation see the same hits, but
        // the earlier hit (tie by x) alone owns the sign.
        fresh(2);
        put(B,8,55); put(A,4,0);
        sweep(8,0); sweep(15,0);
        if (claims || reports || occupancy!=2) $fatal(1,"premature vote");
        sweep(16,0);
        if (reports!=1 || claims!=1 || last_kind!=2 || first_t!=4 ||
            first_cover!={8'd1,14'h4,56'b0,H,A} ||
            second_cover!={8'd3,14'h20,56'b0,H,B} ||
            last_group!={168'd0,B,A}) $fatal(1,"silent partner");
        sweep(20,0); sweep(20,1);
        if (forwarded || claims!=1 || reports!=1) $fatal(1,"double vote");
        fresh(2);
        put(A,8,55); put(B,9,0);
        sweep(21,1);
        if (claims || forwarded || reports!=1 || !reported[B]) $fatal(1,"halo owns");
        fresh(2);
        put(A,8,55); put(B,8,0);
        sweep(20,1);
        if (claims!=1 || forwarded || reports!=1 || first_x!=0)
            $fatal(1,"tie-breaking must use x before ID");

        // A rival exactly four rows later changes the result for A. The
        // next sweep must still see the old candidate while B matures.
        fresh(3);
        put(B,4,5); put(A,2,5); sweep(4,0);
        put(C,5,5); put(D,6,5); sweep(6,0);
        if (remaining!=(1<<A) || claims) $fatal(1,"missed competitor");
        sweep(8,0);
        if (claims!=1 || first_t!=4 || first_cover[125:112]!=14'h15)
            $fatal(1,"unsettled rival");
        sweep(12,1);
        if (claims!=1 || forwarded!=1 || reports!=4) $fatal(1,"repeated verdict");

        // A final row with the maximum timestamp cannot wrap to row zero.
        fresh(0);
        sweep(0,0); sweep(0,0);
        put(D,65535,3); sweep(65535,1);
        if (reports!=1 || forwarded!=1) $fatal(1,"terminal wrap");

        // Refuse aliasing, future arrivals at seal, late input, a backwards
        // watermark, a write after terminal, or an oversized local queue.
        fresh(0); expect_fault=1;
        put(A,2,0); put(A,2,1); sweep(2,1);
        if (!fault) $fatal(1,"inconsistent coordinates");
        fresh(0); expect_fault=1;
        put(C,3,4); sweep(2,0);
        if (!fault) $fatal(1,"unsealed report");
        fresh(0); sweep(6,0); expect_fault=1;
        put(A,6,4);
        if (!fault) $fatal(1,"late arrival");
        fresh(0); sweep(6,0); expect_fault=1;
        sweep(5,0);
        if (!fault) $fatal(1,"backwards");
        fresh(0); sweep(10,1); expect_fault=1;
        put(B,11,1);
        if (!fault) $fatal(1,"after terminal");
        fresh(0); expect_fault=1;
        for (i=0;i<9;i=i+1) put(A,i,0);
        if (!fault || occupancy!=8) $fatal(1,"overflow");
        tick();
        if (!fault) $fatal(1,"nonsticky fault");
        $finish;
    end
endmodule
