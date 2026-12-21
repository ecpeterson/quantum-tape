// Sparse re-evaluation of one overlapping-box scale. No paths are loaded.
// A job consists of original surviving hits and the ordered induced adjacency
// list in their surrounding geometry. Vertex addresses preserve (piece,id)
// order. Zero is the free endpoint. Directed arcs of a vertex occupy [a,z).
//
// b is the half-radius (1,2,4,...). Replay all nested tentative reductions
// for each hit separately. A reduction is linear in the target bits, because
// the root and BFS order depend only on geometry. Keep the original slots
// live even when the reduced roots cancel. Every slot votes in the existing
// count arbiter. Only winning cores pay for a second BFS from the fixed root.
//
// Drive rst for one edge per job, then write tables and pulse start. Keep
// count, b and period stable. Sample wins and unresolved hit strobes until
// done. Center time and y are positively biased by b (x is wrapped).
module walk_pair_boxes #(
    parameter integer N=8, W=56, V=12, E=15, C=16,
    localparam integer I=$clog2(N+1), K=3*C
)(
    input wire clk, rst, start,
    input wire [1:0] wr, // 1 hit slot / 2 vertex / 3 directed arc
    input wire [E-1:0] addr, a, z,
    input wire [V-1:0] target,
    input wire [K-1:0] point,
    input wire [W-1:0] label,
    input wire [C-1:0] period, b,
    input wire [I-1:0] count,
    output wire done, win, pending, proposal, visit,
    output wire [K-1:0] key,
    output wire [W-1:0] delta,
    output wire [N-1:0] slots,
    output reg error
);
    localparam [4:0] IDLE=0,CELL=1,NEXT_CELL=2,ENUM=3,COVER=4,
        BEGIN_CC=5,POP=6,EDGE=7,FINISH=8,OFFER=9,ADVANCE=10,
        RETIRE=11,COMMIT=12,STOP=13;
    // Each hit lies in 64 cores, each costing at most one traversal per
    // live root. Winners consume two further traversals per hit at most.
    // Replaying the <=16 lower scales uses at most 32 epochs per hit.
    localparam integer STAMP=$clog2(256*N+1);
    reg [4:0] state;
    reg [K-1:0] pos [0:(1<<V)-1];
    reg [E-1:0] row_a [0:(1<<V)-1], row_z [0:(1<<V)-1];
    reg [V-1:0] dest [0:(1<<E)-1];
    reg [W-1:0] weight [0:(1<<E)-1];
    reg [STAMP-1:0] mark [0:(1<<V)-1], epoch;
    reg [V-1:0] queue [0:(1<<V)-1];
    reg [W-1:0] walks [0:(1<<V)-1];
    reg [V-1:0] head, tail;
    reg [E-1:0] arc;
    reg [V-1:0] original [0:N-1], root [0:N-1];
    reg [W-1:0] correction [0:N-1];

    reg [C-1:0] scale;
    reg [I-1:0] slot;
    reg [5:0] offset;
    reg [K-1:0] center;
    reg [N-1:0] group_mask, need, live;
    reg [W-1:0] value;
    reg cell_mode, closing, second, odd;
    reg [V-1:0] minimum, sink;
    reg [W-1:0] exit_label;
    // A cell core is [center,center+scale) in all axes. A proposal
    // center carries a positive bias of b on t and y, and its core has
    // side 4*scale. Use signed operands for origins outside the tape.
    function automatic inside_region(input [K-1:0] p, input [K-1:0] k,
                                     input [C-1:0] width, input single,
                                     input [C-1:0] pad, input [C-1:0] wrap);
        integer t,x,y,ct,cx,cy,span,dx,dy,dt;
        begin
            t=p[3*C-1:2*C]; x=p[2*C-1:C]; y=p[C-1:0];
            ct=k[3*C-1:2*C]; cx=k[2*C-1:C]; cy=k[C-1:0];
            span=(single ? width : 4*width)+2*pad;
            dt=t-ct+(single ? 0 : 3*width)+pad;
            dx=x-cx+(single ? 0 : 2*width)+pad;
            dy=y-cy+(single ? 0 : 3*width)+pad;
            if (dx<0) dx=dx+wrap;
            if (dx>=wrap) dx=dx-wrap;
            inside_region=dt>=0 && dt<span && dx>=0 && dx<span && dy>=0 && dy<span;
        end
    endfunction

    function automatic [K-1:0] origin(input [K-1:0] p,input [C-1:0] size);
        reg [C-1:0] mask;
        begin
            mask=~(size-1'b1);
            origin=p&{mask,mask,mask};
        end
    endfunction

    function automatic [K-1:0] candidate(input [K-1:0] p,input [C-1:0] size,
                                         input [5:0] off,input [C-1:0] wrap);
        integer t,x,y;
        begin
            t=p[3*C-1:2*C]; x=p[2*C-1:C]; y=p[C-1:0];
            t=t+off[5:4]*size;
            x=x+off[3:2]*size-size;
            y=y+off[1:0]*size;
            if (x<0) x=x+wrap;
            if (x>=wrap) x=x-wrap;
            candidate={t[C-1:0],x[C-1:0],y[C-1:0]};
        end
    endfunction

    function automatic [I-1:0] index_of(input [N-1:0] bits);
        integer i;
        begin
            index_of=0;
            for(i=N-1;i>=0;i=i-1)
                if(bits[i]) index_of=i;
        end
    endfunction

    function automatic [W-1:0] costs(input [N-1:0] bits);
        integer i;
        begin
            costs=0;
            for(i=0;i<N;i=i+1)
                if(bits[i]) costs=costs^correction[i];
        end
    endfunction

    wire [V-1:0] u=queue[head], v=dest[arc];
    wire [W-1:0] path=walks[head];
    wire [N-1:0] match, covered;
    for(genvar i=0;i<N;i=i+1) begin : hits
        assign match[i]=root[i]==u;
        assign covered[i]=live[i] && inside_region(pos[original[i]],center,b,1'b0,{C{1'b0}},period);
    end
    wire [N-1:0] anchor={{(N-1){1'b0}},1'b1}<<slot;
    wire [N-1:0] retire=state==RETIRE ? live & -live : 0;
    wire [N-1:0] erase, selected;
    wire [N*K-1:0] chosen;
    wire unpaid;
    assign proposal=state==OFFER;
    assign visit=state==POP && head!=tail;
    walk_stream_priority #(.N(N),.W(1),.K(K)) arb(
        .clk(clk),.rst(rst),.ce(1'b1),.valid(proposal),
        .mask(group_mask),.label(1'b0),.key(center),.retire(retire),
        .erase(erase),.delta(unpaid),.selected(selected),.win_keys(chosen)
    );
    assign done=state==STOP;
    assign win=state==COMMIT;
    assign pending=state==RETIRE && |retire && !(|erase);
    assign key=center;
    assign delta=value;
    assign slots=state==COMMIT ? group_mask : retire;

    always @(posedge clk) begin
        if (rst) begin
            state<=IDLE;
            epoch<=0;
            live<=0;
            error<=0;
        end else case(state)
            IDLE: begin
                case(wr)
                    1: begin
                        original[addr[I-1:0]]<=target;
                        root[addr[I-1:0]]<=target;
                        correction[addr[I-1:0]]<=0;
                        live[addr[I-1:0]]<=1;
                    end
                    2: begin
                        pos[addr[V-1:0]]<=point;
                        row_a[addr[V-1:0]]<=a;
                        row_z[addr[V-1:0]]<=z;
                        mark[addr[V-1:0]]<=0;
                    end
                    3: begin
                        dest[addr]<=target;
                        weight[addr]<=label;
                    end
                endcase
                if (start) begin
                    slot<=0;
                    scale<=1;
                    cell_mode<=1;
                    closing<=0;
                    state<=CELL;
                    if(count==0 || count>N || b==0 || (b&(b-1'b1))!=0 || 8*b>period) begin
                        error<=1;
                        state<=STOP;
                    end
                end
            end
            CELL: begin
                center<=origin(pos[original[slot]],scale);
                need<=anchor;
                group_mask<=anchor;
                value<=correction[slot];
                state<=BEGIN_CC;
            end
            NEXT_CELL: begin
                correction[slot]<=value;
                root[slot]<=minimum;
                if(slot+1'b1<count) begin
                    slot<=slot+1'b1;
                    state<=CELL;
                end else begin
                    slot<=0;
                    if(scale<b) begin
                        scale<=scale<<1;
                        state<=CELL;
                    end else begin
                        offset<=0;
                        cell_mode<=0;
                        state<=ENUM;
                    end
                end
            end
            ENUM: begin
                center<=candidate(origin(pos[original[slot]],b),b,offset,period);
                state<=COVER;
            end
            COVER: begin
                // Lowest slot in each core is its only enumerator.
                if (|(covered & (anchor-1'b1))) state<=ADVANCE;
                else begin
                    group_mask<=covered;
                    need<=covered;
                    state<=BEGIN_CC;
                end
            end
            BEGIN_CC: begin
                if (|need) begin
                    queue[0]<=root[index_of(need)];
                    walks[0]<=0;
                    mark[root[index_of(need)]]<=epoch+1'b1;
                    epoch<=epoch+1'b1;
                    head<=0;
                    tail<=1;
                    minimum<=root[index_of(need)];
                    sink<=0;
                    second<=0;
                    odd<=0;
                    state<=POP;
                end else if(cell_mode) state<=NEXT_CELL;
                else state<=closing ? COMMIT : OFFER;
            end
            POP: begin
                if (head==tail) state<=FINISH;
                else begin
                    if (!second) begin
                        need<=need&~match;
                        odd<=odd^(^(group_mask&match));
                        if(u<minimum && inside_region(pos[u],center,scale,cell_mode,0,period))
                            minimum<=u;
                    end else begin
                        // The joint path is the XOR of root-to-active paths
                        // plus the root-to-exit path for an odd open group.
                        if ((^(group_mask&match))^(odd && !cell_mode && u==sink))
                            value<=value^path;
                    end
                    arc<=row_a[u];
                    state<=EDGE;
                end
            end
            EDGE: begin
                if(arc==row_z[u]) begin
                    head<=head+1'b1;
                    state<=POP;
                end else begin
                    if(v==0) begin
                        // Adjacencies retain per-vertex ordered edge ids.
                        if (!second && (!sink || u<sink)) begin
                            sink<=u;
                            exit_label<=weight[arc];
                        end
                    end else if(mark[v]!=epoch &&
                                inside_region(pos[v],center,scale,cell_mode,scale>>2,period)) begin
                        mark[v]<=epoch;
                        queue[tail]<=v;
                        walks[tail]<=path^weight[arc];
                        tail<=tail+1'b1;
                    end
                    arc<=arc+1'b1;
                end
            end
            FINISH: begin
                if (!cell_mode && odd && sink==0) begin
                    if (closing) begin error<=1; state<=STOP; end
                    else state<=ADVANCE;
                end else if (!second && (cell_mode || closing)) begin
                    second<=1;
                    queue[0]<=minimum;
                    walks[0]<=0;
                    mark[minimum]<=epoch+1'b1;
                    epoch<=epoch+1'b1;
                    head<=0;
                    tail<=1;
                    if (!cell_mode && odd) value<=value^exit_label;
                    state<=POP;
                end else state<=BEGIN_CC;
            end
            OFFER: state<=ADVANCE;
            ADVANCE: begin
                offset<=offset+1'b1;
                if(offset!=63) state<=ENUM;
                else if(slot+1'b1<count) begin slot<=slot+1'b1; state<=ENUM; end
                else begin
                    closing<=1;
                    state<=RETIRE;
                end
            end
            RETIRE: begin
                live<=live&~(retire|erase);
                if (!(|live)) state<=STOP;
                else if(|erase) begin
                    center<=chosen[index_of(selected)*K+:K];
                    value<=costs(erase);
                    group_mask<=erase;
                    need<=erase;
                    state<=BEGIN_CC;
                end
            end
            COMMIT: state<=RETIRE;
            default: state<=STOP;
        endcase
    end
endmodule

