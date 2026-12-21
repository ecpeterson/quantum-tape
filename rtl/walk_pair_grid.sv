// Geometry of the two-strip program. Each piece takes a single choice bit
// on install (S, release, consumer J, or the programmed computer CX).
// Both ROM ports are synchronous one-cycle reads. Addresses index 128-bit
// immutable words, shared by all runs and attempts of a given distance.
//
// IDs are {piece,local+1}, zero reserved for the free endpoint. Port order
// is by doubled physical center. The last data input concatenates the five
// register ports and the sixth patch from the cross-ring Bell transfer.
// Store affine runs of IDs, so even a shared check needs one canonical ID.
module walk_pair_grid #(
    parameter integer D=7, PERIOD=56, WIDTH=7*(D+1),
    parameter bit PROGRAMMED=0,
    localparam integer PITCH=2*D+2, LAP=7*PITCH
)(
    input wire clk, rst, install, choice,
    output wire installed,
    output reg [8:0] blocks,
    output reg [3:0] code,
    output reg fault,
    input wire [15:0] through,
    input wire req,
    input wire [2:0] op, // 0 coord, 1 anchor, 2 inverse, 3 possible, 4 arc, 5 time range
    input wire [27:0] vid,
    input wire [15:0] idx,
    output wire ack, last, empty,
    output wire [27:0] resolved,
    output wire [47:0] pos,
    output wire [9:0] raw_x,
    output reg [133:0] item,
    output reg [31:0] addr_a,addr_b,
    input wire [127:0] data_a,data_b
);
    localparam IDLE=0, INSTALL=1, POINT=2, RANGE=3, PRIMARY=4, SECOND=5,
               FETCH=6, ROW=7;
    reg [2:0] state;
    reg [15:0] origin [0:255], duration [0:255], inputs_n [0:255], split [0:255];
    reg [9:0] dy [0:255];
    reg [31:0] base [0:255];
    reg [27:0] time_base [0:255], prev0 [0:255], prev1 [0:255];
    reg [19:0] size [0:255], before_out [0:255];
    reg [27:0] next_base [0:255];
    reg [5:0] lap;
    reg [2:0] tail;
    reg [15:0] start_time;
    reg release_port;
    wire [7:0] b=blocks[7:0], id=vid[27:20];
    wire [19:0] loc=vid[19:0];
    wire terminal=tail==3;
    wire computing=terminal || (!tail && b[0]);
    wire [7:0] pred=terminal ? b-8'd3 : tail==2 ? b-8'd1 : b-8'd2;
    wire [7:0] bell=b-8'd4;
    wire [19:0] incoming=size[pred]-before_out[pred];
    wire [19:0] extra=size[bell]-before_out[bell];
    wire [15:0] absolute=tail==2 ? start_time+LAP : start_time;

    // Template indices follow walk_pair_grid_image.NAMES, starting at 1.
    always @* begin
        if(tail==1) code=7;
        else if(tail==2) code=8;
        else if(terminal) code=choice ? 6 : 5;
        else if(b[0]) code=(PROGRAMMED ? choice : b==69) ? 2 : 14;
        else case (lap)
            0: code=7;
            1: code=8;
            31: code=choice ? 11 : 3;
            32: code=1;
            33: code=15;
            34: code=choice ? 9 : 10;
            default: code=lap[0] ? (choice ? 12 : 4) : 13;
        endcase
    end
    assign installed=state==INSTALL;

    function automatic [27:0] canonical(input [7:0] owner,input [19:0] n);
        begin
            if(!n) canonical=0;
            else if(n>inputs_n[owner] || origin[owner]==0) canonical={owner,n};
            else if(n<=split[owner]) canonical=prev0[owner]+n;
            else canonical=prev1[owner]+n;
        end
    endfunction
    assign resolved=canonical(id,loc);
    assign raw_x=data_a[25:16];
    wire [15:0] x_scaled=(raw_x*PERIOD)/WIDTH;
    wire [15:0] y_scaled=data_a[35:26]+dy[id];
    wire [15:0] time_scaled=origin[id]+data_a[15:0];
    assign pos={time_scaled,x_scaled,y_scaled};

    wire [27:0] following=next_base[id]+(loc-before_out[id]);
    wire has_successor=loc>before_out[id] && next_base[id]!=0;
    wire [7:0] successor=following[27:20];
    wire [15:0] start_at=origin[id], finish_at=start_at+duration[id];
    wire [15:0] lo=vid[15:0],hi=idx;
    wire outside=hi<start_at || lo>finish_at || hi<lo;
    wire [19:0] first_local=(start_at!=0 && data_a[19:0]<=inputs_n[id]) ?
        inputs_n[id]+20'd1 : data_a[19:0];
    wire [19:0] end_local=data_b[19:0];

    // One cached page directory entry, including the successor's part of
    // a shared check. Keep both lists in physical order.
    reg [2:0] cached_op;
    reg [27:0] cached_id;
    reg [15:0] count0,count1;
    reg [31:0] page0,page1;
    wire [16:0] total={1'b0,count0}+count1;
    wire [1:0] select_page=op[1:0]-1'b1;
    wire second_page=idx>=count0;
    wire [7:0] owner=second_page ? successor : id;
    wire cached=op==cached_op && vid==cached_id;
    wire fetching=state==FETCH || (state==IDLE && req && cached && !install);
    wire clipped=op==2 && origin[owner]+data_a[109:94]>through;
    assign ack=state==ROW || state==RANGE || state==POINT;
    assign last=state!=ROW || {1'b0,idx}+1>=total;
    assign empty=state==RANGE ? (outside || first_local>=end_local) :
                 state==ROW ? (idx>=total || clipped) : 0;
    wire [31:0] first_ptr=base[id]+3*(loc-1);
    wire [31:0] second_ptr=base[successor]+3*(following[19:0]-1);
    always @* begin
        addr_a=0; addr_b=0;
        if(state==IDLE && install) addr_a=code;
        else if(fetching) begin
            if(idx<total) addr_a=second_page ? page1+idx-count0 : page0+idx;
        end else if(state==PRIMARY && has_successor) begin
            addr_a=second_ptr+1; addr_b=second_ptr+2;
        end else if(state==IDLE && req && id<blocks) begin
            if(op==5) begin
                if(!outside) begin
                    addr_a=time_base[id]+(lo>start_at ? lo-start_at : 0);
                    addr_b=time_base[id]+(hi>=finish_at ? duration[id] : hi-start_at)+1;
                end
            end else if(loc && loc<=size[id]) begin
                if(op==0) addr_a=first_ptr;
                else begin addr_a=first_ptr+1; addr_b=first_ptr+2; end
            end
        end
    end
    integer k;
    always @* begin
        k=0;
        item=0;
        if(state==RANGE) begin
            item[27:0]={id,first_local};
            item[55:28]={id,end_local-20'd1};
        end else if(state==ROW && !empty) begin
            if(op<=2) begin
                for(k=0;k<4;k=k+1) item[k*28+:28]=canonical(owner,data_a[k*20+:20]);
                item[133:112]={owner,data_a[93:80]};
            end else begin
                item[27:0]=canonical(owner,data_a[19:0]);
                if(op==4) item[133:112]={owner,data_a[33:20]};
            end
        end
    end

    always @(posedge clk) begin
        if(rst) begin
            state<=IDLE; blocks<=0; lap<=0; start_time<=0; fault<=0;
            tail<=0; release_port<=0; cached_op<=7; cached_id<=0;
        end else case(state)
            IDLE: if(install) begin
                if(blocks>=256 || tail==4 || req) fault<=1;
                state<=INSTALL;
            end else if(req) begin
                if(id>=blocks || op>5 || (op!=5 && (!loc || loc>size[id]))) fault<=1;
                if(op==0) state<=POINT;
                else if(op==5) state<=RANGE;
                else state<=cached ? ROW : PRIMARY;
            end
            INSTALL: begin
                cached_op<=7;
                origin[b]<=absolute;
                duration[b]<=data_a[67:52];
                base[b]<=data_a[31:0];
                size[b]<=data_a[51:32];
                inputs_n[b]<=data_a[83:68];
                time_base[b]<=data_a[127:100];
                before_out[b]<=data_a[51:32]-data_a[99:84];
                dy[b]<=computing ? PITCH : 0;
                next_base[b]<=0;
                if(!data_a[51:32] || data_a[67:52]!=(terminal ? 2*LAP : LAP)) fault<=1;
                if(absolute!=0 && data_a[83:68]!=0) begin
                    if(origin[pred]+duration[pred]!=absolute ||
                       incoming+(terminal ? extra : 0)!=data_a[83:68] ||
                       next_base[pred]!=0) fault<=1;
                    split[b]<=incoming[15:0];
                    prev0[b]<={pred,before_out[pred]};
                    next_base[pred]<={b,20'b0};
                    if(terminal) begin
                        if(origin[bell]+duration[bell]!=absolute || next_base[bell]!=0) fault<=1;
                        prev1[b]<={bell,before_out[bell]}-incoming;
                        next_base[bell]<={b,incoming};
                    end
                end
                if(tail) tail<=tail+1'b1;
                else if(b[0]) begin
                    start_time<=start_time+LAP;
                    if(lap==34) begin
                        if(release_port) tail<=1;
                        lap<=0;
                    end else lap<=lap+1'b1;
                end else if(lap==34) release_port<=choice;
                blocks<=blocks+1'b1;
                state<=IDLE;
            end
            PRIMARY,SECOND: begin
                cached_op<=op;
                cached_id<=vid;
                if(state==PRIMARY) begin
                    page0<=data_a[32*select_page+:32];
                    count0<=data_b[16*select_page+:16];
                    count1<=0;
                end else begin
                    page1<=data_a[32*select_page+:32];
                    count1<=data_b[16*select_page+:16];
                end
                state<=state==PRIMARY && has_successor ? SECOND : FETCH;
            end
            FETCH: state<=ROW;
            default: state<=IDLE;
        endcase
    end
endmodule
