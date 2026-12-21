// One comoving pair of tiles of one CSS sector. The unclipped fine grid
// is a rectangle (two disjoint rectangles when both links are down).
// Flattening coordinates here implements the u-then-v stencil exactly.
// State is three N-bit planes per tile, little endian, age+1 (0 = empty).
// start is a one-cycle pulse. Hold geometry until done. No queue truncation.
module walk_lake_fine #(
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
    output reg high_a
);
    // Temporal walls pay zero. The closing seam pays the current high lip.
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
    wire [K-1:0] inject = keep | born;
    wire [K-1:0] aged0 = born | (keep & ~a);
    wire [K-1:0] aged1 = keep & (a^b);
    wire [K-1:0] aged2 = keep & ((a&b)^c);

    function automatic [K-1:0] index_mask(input integer bit_no);
        integer j;
        for(j=0;j<K;j=j+1) index_mask[j]=(j>>bit_no)&1;
    endfunction
    reg [K-1:0] sources, targets, occupied;
    wire [K-1:0] src_hot = sources & -sources;
    wire [K-1:0] dst_hot = targets & -targets;
    wire [B-1:0] i,j;
    genvar k;
    generate for(k=0;k<B;k=k+1) begin: enc
        assign i[k]=|(src_hot & index_mask(k));
        assign j[k]=|(dst_hot & index_mask(k));
    end endgenerate
    reg [K-1:0] q0,q1,q2, near_ok,mid_ok,far_ok;
    reg [K-1:0] m0,m1,m2,odd;
    assign state_out = {q2[N+:N],q1[N+:N],q0[N+:N],
                        q2[0+:N],q1[0+:N],q0[0+:N]};
    reg [1:0] pass;
    reg moving, scanning;
    reg [2:0] best;
    reg signed [5:0] best_x,best_y;
    reg [B-1:0] choice;

    // Every scan uses a frozen snapshot. Pass one measures eligibility
    // for *both* endpoints. Pass two resolves (radius,dx,dy) in that order.
    integer x,y,dx,dy,ax,ay,r,limit,tx,ty,dest;
    reg visible,eligible;
    reg [2:0] age, prior;
    reg [K-1:0] remaining,land,next0,next1,next2;
    always @(posedge clk) begin
        done<=0;
        if(rst) begin
            scanning<=0;
        end else if(start) begin
            high_a<=!seam && ^((old[0+:N]^arrivals[0+:N]) & TOP);
            promotions<=expire & live;
            q0<=aged0; q1<=aged1; q2<=aged2;
            occupied<=inject;
            // An isolated singleton cannot move on any of the three passes.
            if(!(inject & (inject-1'b1)) || !(aged1|aged2)) begin
                done<=1;
                scanning<=0;
            end else begin
                scanning<=1; moving<=0; pass<=0;
                sources<=inject; targets<=inject & (inject-1'b1);
                near_ok<=aged1|aged2;
                mid_ok<=aged2|(aged1&aged0);
                far_ok<=aged2|(aged1&aged0);
                odd<=0; m0<=0; m1<=0; m2<=0;
                best<=7;
            end
        end else if(scanning) begin
            if(|targets) begin
                targets<=targets ^ dst_hot;
                x=(i%N)/H+((seam && i>=N)?D:0);
                y=i%H+((link && i>=N)?H:0);
                dx=(j%N)/H+((seam && j>=N)?D:0)-x;
                dy=j%H+((link && j>=N)?H:0)-y;
                ax=dx<0 ? -dx : dx;
                ay=dy<0 ? -dy : dy;
                r=ax>ay ? ax : ay;
                limit=pass==0 ? R : pass==1 ? 2 : 1;
                visible=(seam || link || ((i>=N)==(j>=N))) && ax<=4 && r<=limit;
                if(visible && !moving) begin
                    if(r==1 && !(q1[j]|q2[j])) begin
                        near_ok[i]<=0;
                        mid_ok[i]<=0;
                    end
                    // age>=3 relaxes the distance-two veto, never the
                    // adjacent newborn veto. Far partners must be isolated.
                    if(r<=2) begin
                        if(!q2[i] && !q2[j] && !(q0[j]&q1[j])) mid_ok[i]<=0;
                        far_ok[i]<=0;
                    end
                end
                if(visible && moving) begin
                    eligible = r==1 ? (near_ok[i]&near_ok[j]) :
                               r==2 ? (mid_ok[i]&mid_ok[j]) : (far_ok[i]&far_ok[j]);
                    if(eligible && (r<best || (r==best &&
                      (dx<best_x || (dx==best_x && dy<best_y))))) begin
                        best<=r; best_x<=dx; best_y<=dy;
                        tx=x+(dx>0)-(dx<0); ty=y+(dy>0)-(dy<0);
                        if(r==1 && (dx>0 || (dx==0 && dy>0))) choice<=i;
                        else choice<=tx*H + (ty%H) +
                             ((link ? ty>=H : (!seam && i>=N)) ? N : 0);
                    end
                end
            end else begin
                if(moving) begin
                    dest=best==7 ? i : choice;
                    age={q2[i],q1[i],q0[i]};
                    prior={m2[dest],m1[dest],m0[dest]};
                    next0=m0; next1=m1; next2=m2; land=odd;
                    if(prior==0 || age<prior) begin
                        next0[dest]=age[0]; next1[dest]=age[1]; next2[dest]=age[2];
                    end
                    land[dest]=~land[dest];
                    m0<=next0; m1<=next1; m2<=next2; odd<=land;
                    best<=7;
                end
                remaining=sources ^ src_hot;
                if(|remaining) begin
                    sources<=remaining;
                    targets<=occupied ^ (remaining & -remaining);
                end else if(!moving) begin
                    moving<=1; sources<=occupied;
                    targets<=occupied & (occupied-1'b1);
                end else begin
                    q0<=next0&land; q1<=next1&land; q2<=next2&land;
                    if(pass==2 || !(land & (land-1'b1))) begin
                        scanning<=0; done<=1;
                    end else begin
                        pass<=pass+1'b1; moving<=0; occupied<=land;
                        sources<=land; targets<=land & (land-1'b1);
                        near_ok<=(next1|next2)&land;
                        mid_ok<=(next2|(next1&next0))&land;
                        far_ok<=0;
                        odd<=0; m0<=0; m1<=0; m2<=0;
                    end
                end
            end
        end
    end
endmodule
