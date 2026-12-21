// Fine live stencil for two comoving tiles in one CSS sector. See
// walk_lake_fine for the bus encoding. Hold the geometry until done.
// Each bit of a plane is a site. All sites sense one ring per edge.
// A pass takes one guard edge, radius edges, then three landing edges.
// Including start, the three passes cost 1 + 3*4 + R + 2 + 1 <= 21 edges.
// A trivial input finishes on start with snapshot=0 (three identities).
module walk_lake_fine_parallel #(
    parameter integer D=7,
    localparam integer H=(D+1)/2, N=D*H, K=2*N, B=$clog2(K),
    localparam integer R=(D-1)/2 < 5 ? (D-1)/2 : 5
) (
    input wire clk,rst,start,seam,link,block_a,block_b,
    input wire [3*K-1:0] state_in,
    input wire [K-1:0] arrivals,
    output reg done,
    output wire [3*K-1:0] state_out,
    output reg [K-1:0] promotions,
    output reg high_a,
    output reg [1:0] snapshot
);
    localparam [N-1:0] TOP = { {H{1'b1}}, {(N-H){1'b0}} };
    wire [K-1:0] live = { {N{!block_b}} & ~TOP,
                          ({N{!block_a}} & ~TOP) | ({N{seam}} & TOP) };
    wire [K-1:0] a = {state_in[3*N+:N],state_in[0+:N]};
    wire [K-1:0] b = {state_in[4*N+:N],state_in[N+:N]};
    wire [K-1:0] c = {state_in[5*N+:N],state_in[2*N+:N]};
    wire [K-1:0] old = a|b|c;
    wire [K-1:0] expire = a&b&c;
    wire [K-1:0] keep = old & live & ~expire & ~arrivals;
    wire [K-1:0] born = arrivals & live & (~old | expire);
    reg [K-1:0] q0,q1,q2;
    assign state_out = {q2[N+:N],q1[N+:N],q0[N+:N],
                        q2[0+:N],q1[0+:N],q0[0+:N]};

    // Balanced reduction for the empty/singleton bypass.
    function automatic multiple(input [K-1:0] p);
        integer s;
        reg [K-1:0] pairs;
        begin
            pairs=0;
            for(s=1;s<K;s=s*2) begin
                pairs=pairs | (pairs>>s) | (p & (p>>s));
                p=p | (p>>s);
            end
            multiple=pairs[0];
        end
    endfunction

    // At every site read a fixed signed offset. Along u, concatenate
    // A and B only for a seam. Along v, replace row wrap by a link
    // between the high edge of A and low edge of B at the same u.
    function automatic [K-1:0] along_u(input [K-1:0] p, input integer du);
        begin
            if(du<0) begin
                along_u=p<<(-du*H);
                if(!seam) along_u[N+:N]=p[N+:N]<<(-du*H);
            end else begin
                along_u=p>>(du*H);
                if(!seam) along_u[0+:N]=p[0+:N]>>(du*H);
            end
        end
    endfunction
    function automatic [K-1:0] along_v(input [K-1:0] p, input integer dv);
        reg [K-1:0] inside_row;
        begin
            if(dv<0) begin
                inside_row={2*D{({H{1'b1}} << -dv)}};
                along_v=(p << -dv) & inside_row;
                if(link) along_v=along_v | ((p << (N-H-dv)) & ~inside_row);
            end else begin
                inside_row={2*D{({H{1'b1}} >> dv)}};
                along_v=(p >> dv) & inside_row;
                if(link) along_v=along_v | ((p >> (N-H+dv)) & ~inside_row);
            end
        end
    endfunction

    // OR of a square neighborhood excluding its center, factored by axis.
    function automatic [K-1:0] neighbors(input [K-1:0] p, input two);
        reg [K-1:0] sides, column;
        begin
            sides=along_v(p,-1) | along_v(p,1);
            if(two) sides=sides | along_v(p,-2) | along_v(p,2);
            column=sides | p;
            neighbors=sides | along_u(column,-1) | along_u(column,1);
            if(two) neighbors=neighbors | along_u(column,-2) | along_u(column,2);
        end
    endfunction

    // A partial landing carries parity and minimum nonempty age. Even
    // multiplicity retains its minimum until all nine inputs have landed.
    function automatic [4*K-1:0] merge(input [4*K-1:0] x,y);
        reg [K-1:0] px,x2,x1,x0,py,y2,y1,y0,select_y;
        begin
            {px,x2,x1,x0}=x;
            {py,y2,y1,y0}=y;
            select_y=~(x2|x1|x0) | ((y2|y1|y0) &
                ((x2 & ~y2) | (~(x2^y2) & ((x1 & ~y1) | (~(x1^y1) & x0 & ~y0)))));
            merge={px^py,(x2&~select_y)|(y2&select_y),
                         (x1&~select_y)|(y1&select_y),
                         (x0&~select_y)|(y0&select_y)};
        end
    endfunction
    function automatic [4*K-1:0] send_v(input [K-1:0] mask, input integer dv);
        send_v={along_v(mask,-dv),along_v(mask&q2,-dv),
                along_v(mask&q1,-dv),along_v(mask&q0,-dv)};
    endfunction

    localparam [2:0] IDLE=0, GUARD=1, CHOOSE=2, LEFT=3, CENTER=4, RIGHT=5;
    reg [2:0] phase, ring;
    reg [1:0] pass;
    reg [K-1:0] near_ok,mid_ok,far_ok,unclaimed;
    reg [K-1:0] west,east,south,north;
    reg [4*K-1:0] land;

    integer du,dv;
    reg [K-1:0] newborn,mature,ready;
    reg [K-1:0] lo,hi,lo_edge,hi_edge,lo_all,hi_all;
    reg [K-1:0] first,middle,last,hit,take,remaining;
    reg [K-1:0] w,e,s,n;
    reg [K-1:0] mask,odd,m2,m1,m0;
    reg [4*K-1:0] batch;
    always @(posedge clk) begin
        done<=0;
        snapshot<=0;
        if(rst) begin
            phase<=IDLE;
        end else if(start) begin
            high_a<=!seam && ^((old[0+:N]^arrivals[0+:N]) & TOP);
            promotions<=expire & live;
            q0<=born | (keep & ~a);
            q1<=keep & (a^b);
            q2<=keep & ((a&b)^c);
            pass<=1;
            if(!keep || !multiple(keep|born)) begin
                phase<=IDLE;
                done<=1;
            end else phase<=GUARD;
        end else case(phase)
            GUARD: begin
                // Frozen eligibility for both ends. At age three the
                // distance-two veto lifts, the adjacent veto remains.
                newborn=q0 & ~(q1|q2);
                mature=q2 | (q1&q0);
                ready=(q1|q2) & ~neighbors(newborn,0);
                near_ok<=ready;
                mid_ok<=ready & mature & (q2 | ~neighbors(newborn | (q1&~q0&~q2),1));
                far_ok<=mature & ~neighbors(q0|q1|q2,1);
                west<=0; east<=0; south<=0; north<=0;
                unclaimed<=ready;
                ring<=1;
                phase<=CHOOSE;
            end
            CHOOSE: begin
                ready=ring==1 ? near_ok : ring==2 ? mid_ok : far_ok;
                remaining=ready & unclaimed;
                if(|remaining) begin
                    // At |du|=ring the full column is visible. Interior
                    // columns see only the two tips. Group offsets with
                    // the same sign of dv since they take the same step.
                    lo_edge=0; hi_edge=0; lo_all=0; hi_all=0;
                    for(dv=1;dv<=R;dv=dv+1) begin
                        if(dv<=ring) begin
                            lo=along_v(ready,-dv);
                            hi=along_v(ready,dv);
                            lo_all=lo_all | lo;
                            hi_all=hi_all | hi;
                            if(dv==ring) begin lo_edge=lo; hi_edge=hi; end
                        end
                    end
                    w=west; e=east; s=south; n=north;
                    for(du=-4;du<=4;du=du+1) begin
                        if((du<0 ? -du : du)<=ring) begin
                            if((du<0 ? -du : du)==ring) begin
                                first=along_u(lo_all,du);
                                middle=along_u(ready,du);
                                last=along_u(hi_all,du);
                            end else begin
                                first=along_u(lo_edge,du);
                                middle=0;
                                last=along_u(hi_edge,du);
                            end
                            hit=first|middle|last;
                            take=remaining & hit;
                            remaining=remaining & ~hit;
                            // A positive adjacent port claims this site
                            // but only its lexicographically later peer moves.
                            if(du<0) w=w|take;
                            if(du>0 && ring>1) e=e|take;
                            if(du<=0 || ring>1) s=s|(take & first);
                            if(du<0 || ring>1) n=n|(take & ~(first|middle));
                        end
                    end
                    west<=w; east<=e; south<=s; north<=n;
                end
                unclaimed<=remaining;
                if(ring==(pass==1 ? R : pass==2 ? 2 : 1)) phase<=LEFT;
                else ring<=ring+1'b1;
            end
            LEFT,CENTER,RIGHT: begin
                // Reuse a three-way vertical reduction for each u step.
                mask=phase==LEFT ? west : phase==RIGHT ? east :
                     ((q0|q1|q2) & ~(west|east));
                batch=merge(merge(send_v(mask & south,-1),send_v(mask & north,1)),
                            send_v(mask & ~(south|north),0));
                for(du=0;du<4;du=du+1) begin
                    if(phase==LEFT) batch[du*K+:K]=along_u(batch[du*K+:K],1);
                    if(phase==RIGHT) batch[du*K+:K]=along_u(batch[du*K+:K],-1);
                end
                {odd,m2,m1,m0}=phase==LEFT ? batch : merge(land,batch);
                land<={odd,m2,m1,m0};
                if(phase==RIGHT) begin
                    q0<=m0 & odd; q1<=m1 & odd; q2<=m2 & odd;
                    snapshot<=pass;
                    if(pass==3) begin
                        phase<=IDLE;
                        done<=1;
                    end else begin
                        pass<=pass+1'b1;
                        phase<=GUARD;
                    end
                end else phase<=phase+1'b1;
            end
            default: phase<=IDLE;
        endcase
    end
endmodule
