// Fold the full-resolution Lake planes over one pair of slots at a time.
// A row is simultaneous across the tape. During a contact, both endpoints
// are ALWAYS one work item, even if just one endpoint had any activity.
// No references to physical slot numbers survive a guarded retirement.
//
// Input protocol (all strobes one clock, only while !busy):
//   enter at a layer boundary (after the launch runway for a source)
//   tick at each comparison, hits indexed by (2*slot+sector)*N+(u-1)*H+v
//   leave after the last comparison; settle consumes the indicated signs
// An empty interval can be elided by advancing time only when !active.
// Geometry remains stable from enter through leave. Hops never cross an
// unconnected edge. Calendar.scaled(d) with three upper planes, d=7..17.
module walk_lake_decoder #(
    parameter integer D=7, PHASE=0,
    localparam integer H=(D+1)/2, N=D*H, SLOT=328, U=32*N
) (
    input wire clk,rst,enter,leave,settle,tick,
    input wire [31:0] now,
    input wire [1:0] kind,
    input wire [3:0] count,
    input wire [95:0] ops,
    input wire [83:0] source_word,clear_mask,
    input wire [56*N-1:0] hits,
    output wire busy,active,
    output reg rejected,
    output reg [83:0] signs,
    output reg [7:0] recharted,
    output reg [3:0] reached,
    output reg received
);
    reg [3*N-1:0] fine [0:55];
    reg [U-1:0] upper [1:3][0:55];
    reg [55:0] occupied, pending, open_end;
    reg [56*N-1:0] row;
    reg [31:0] epoch;
    reg [27:0] paired,second,orientation,temporal;
    reg [4:0] partner [0:27];
    reg preparing,reading;
    reg [6:0] renew;
    reg [31:0] birth;
    wire [56*N-1:0] routed;
    wire drift = ((now+PHASE)%3)==1;
    wire [55:0] injected;
    genvar g;
    generate for(g=0;g<56;g=g+1) begin: ingress
        wire redirect=now>=birth && renew[(g/2)%7];
        if(g>=42) assign routed[g*N+:N]=redirect ? hits[(g-14)*N+:N] : hits[g*N+:N];
        else if(g>=28) assign routed[g*N+:N]=redirect ? {N{1'b0}} : hits[g*N+:N];
        else assign routed[g*N+:N]=hits[g*N+:N];
        assign injected[g] = |routed[g*N+:N];
    end endgenerate
    assign busy = |pending;
    assign active = |occupied;

    // Priority encoder for the time-shared port. A local implementation
    // can instantiate this datapath once per disjoint contact instead.
    function automatic [55:0] index_mask(input integer b);
        integer k;
        for(k=0;k<56;k=k+1) index_mask[k]=(k>>b)&1;
    endfunction
    wire [55:0] hot = pending & -pending;
    wire [5:0] first;
    generate for(g=0;g<6;g=g+1) begin: encoder
        assign first[g] = |(hot & index_mask(g));
    end endgenerate
    wire [4:0] p = first[5:1];
    wire sector = first[0];
    wire joint = paired[p];
    wire [4:0] a = joint && second[p] ? partner[p] : p;
    wire [4:0] b = joint && !second[p] ? partner[p] : p;
    wire [5:0] ia = {a,sector}, ib = {b,sector};
    wire [6:0] xa = 3*a+sector, xb = 3*b+sector, meter = 3*a+2;
    wire axis = joint && orientation[p]==sector;
    wire fresh = p>=21 && renew[p-21];
    wire [31:0] elapsed=now-(fresh ? birth : epoch);
    wire opposite = fresh ? sector : temporal[p] && orientation[p]!=sector;
    wire [55:0] consumed = (56'd1 << ia) | (56'd1 << ib);

    // All switches are functions of this one physical layer and a clock.
    // Birth and seam opening run at 2*delay. A transverse attachment has
    // delay at entry and delay+grace at exit. Reads use the split clock.
    wire [4:0] wall,seam,link,prior;
    generate for(g=0;g<5;g=g+1) begin: geometry
        localparam integer DELAY = g==0 ? 0 : g==1 ? 7 : g==2 ? 19 : g==3 ? 55 : 163;
        localparam integer GRACE = g==0 ? 7 : g==1 ? 12 : g==2 ? 36 : g==3 ? 108 : 0;
        assign prior[g] = elapsed < SLOT+DELAY;
        assign wall[g] = opposite && (((preparing || fresh) && elapsed < 2*DELAY) ||
                                      (reading && !fresh && !prior[g]));
        assign seam[g] = axis && elapsed >= 2*DELAY && prior[g];
        assign link[g] = joint && !axis && elapsed >= DELAY && elapsed < SLOT+DELAY+GRACE;
    end endgenerate

    localparam [2:0] START=0, FINE=1, L1=2, L2=3, L3=4, WRITE=5;
    reg [2:0] state;
    wire [2*N-1:0] incoming = {joint ? row[ib*N+:N] : {N{1'b0}}, row[ia*N+:N]};
    wire [6*N-1:0] old_f = {joint ? fine[ib] : {3*N{1'b0}}, fine[ia]};
    wire [6*N-1:0] new_f;
    wire [2*N-1:0] up [0:3];
    wire [3:0] complete;
    wire high_a;
    walk_lake_fine #(.D(D)) bottom(
        .clk(clk),.rst(rst),.start(busy && state==START),
        .seam(seam[0]),.link(link[0]),.block_a(wall[0]),.block_b(1'b0),
        .state_in(old_f),.arrivals(incoming),.state_out(new_f),
        .promotions(up[0]),.done(complete[0]),.high_a(high_a)
    );

    wire [2*U-1:0] before_u [1:3], after_u [1:3];
    wire [3:0] lips [1:3];
    wire [3:1] run_u, upper_live;
    reg [3:1] ran;
    wire [2*N-1:0] feed [1:3];
    assign feed[1]=up[0];
    assign feed[2]=ran[1] ? up[1] : 0;
    assign feed[3]=ran[2] ? up[2] : 0;
    generate for(g=1;g<=3;g=g+1) begin: stack
        localparam integer LIMIT = g==1 ? 12 : g==2 ? 36 : 108;
        assign before_u[g] = {joint ? upper[g][ib] : {U{1'b0}}, upper[g][ia]};
        assign run_u[g] = state==g && complete[g-1] && (upper_live[g] || |feed[g]);
        walk_lake_upper #(.D(D),.T(LIMIT)) plane(
            .clk(clk),.start(run_u[g]),.drift(drift),.seam(seam[g]),.link(link[g]),
            .block_a(wall[g]),.block_b(1'b0),.state_in(before_u[g]),
            .arrivals(feed[g]),.done(complete[g]),.state_out(after_u[g]),
            .promotions(up[g]),.lips(lips[g])
        );
    end endgenerate

    // An empty intermediate plane cannot hide old state higher up.
    // Pass a zero arrival through such a plane when a later one is busy.
    assign upper_live[3]=|before_u[3];
    assign upper_live[2]=|before_u[2] || upper_live[3];
    assign upper_live[1]=|before_u[1] || upper_live[2];

    function automatic odd_f(input [3*N-1:0] f);
        odd_f=^(f[0+:N]|f[N+:N]|f[2*N+:N]);
    endfunction
    function automatic odd_u(input [U-1:0] u);
        integer k;
        begin
            odd_u=0;
            for(k=0;k<N;k=k+1) odd_u=odd_u ^ (|u[32*k+:8]);
        end
    endfunction
    localparam [N-1:0] TOP = { {H{1'b1}}, {(N-H){1'b0}} };
    wire [2*N-1:0] receiver = ran[3] ? up[3] : 0;
    wire [N-1:0] closed = (wall[4] ? ~TOP : {N{1'b0}}) |
                          (seam[4] ? {N{1'b0}} : TOP);
    wire timeout = |(receiver & ~{ {N{1'b0}}, closed });
    // An open receiver times out without contributing an absorbing sign.
    wire rx_lip = !seam[4] && ^(receiver[0+:N] & TOP);

    integer l,j;
    reg [4:0] left,right;
    reg [1:0] basis;
    reg [3:0] e;
    reg oa,ob,va,vb,flip_a,flip_b,flip_m,facing,par;
    always @(posedge clk) begin
        if(rst) begin
            pending<=0; occupied<=0; open_end<=0; epoch<=0; state<=START;
            signs<=0; rejected<=0; reached<=0; received<=0; recharted<=0;
            paired<=0; second<=0; orientation<=0; temporal<=0; renew<=0; birth<=0;
            preparing<=0; reading<=0; ran<=0;
            for(j=0;j<56;j=j+1) begin
                fine[j]<=0;
                for(l=1;l<=3;l=l+1) upper[l][j]<=0;
            end
        end else if(enter || leave) begin
            if(enter) begin
                renew<=0;
                birth<=now+SLOT+((ops[11:10]==3 || (count>1 && ops[23:22]==3)) ? 2*D+2 : 0);
            end
            recharted<=0;
            epoch<=now; preparing<=enter && kind==0; reading<=enter && kind==2;
            paired<=0; temporal<=0;
            for(j=0;j<8;j=j+1) if(j<count) begin
                left=ops[12*j+:5]; right=ops[12*j+5+:5]; basis=ops[12*j+10+:2];
                if(kind==1) begin
                    if(enter) begin
                        paired[left]<=1; paired[right]<=1;
                        second[left]<=0; second[right]<=1;
                        orientation[left]<=basis[0]; orientation[right]<=basis[0];
                        partner[left]<=right; partner[right]<=left;
                    end
                    // Re-reference unresolved A strings on both chart changes.
                    par=open_end[{left,basis[0]}];
                    recharted[j]<=par;
                    if(enter) signs[3*left+2]<=signs[3*left+basis[0]] ^
                        signs[3*right+basis[0]] ^ par;
                    if(par) signs[3*right+basis[0]]<=~signs[3*right+basis[0]];
                end else if(enter) begin
                    temporal[left]<=!basis[1];
                    orientation[left]<=basis[0];
                    if(kind==2 && ops[12*j+5]) begin
                        renew[left-14]<=1;
                        signs[3*(left+7)+:3]<=0;
                        if(|occupied[2*(left+7)+:2]) rejected<=1;
                    end
                    if(kind==0) signs[3*left+:3]<=source_word[3*left+:3];
                end
            end
        end else if(settle) begin
            signs<=signs & ~clear_mask;
            renew<=0;
            for(j=0;j<7;j=j+1) if(renew[j]) begin
                if(|occupied[28+2*j+:2]) rejected<=1;
                signs[42+3*j+:3]<=signs[63+3*j+:3]; signs[63+3*j+:3]<=0;
                occupied[28+2*j+:2]<=occupied[42+2*j+:2];
                open_end[28+2*j+:2]<=open_end[42+2*j+:2];
                occupied[42+2*j+:2]<=0; open_end[42+2*j+:2]<=0;
            end
            for(j=28;j<42;j=j+1) if(renew[(j-28)/2]) begin
                fine[j]<=fine[j+14]; fine[j+14]<=0;
                for(l=1;l<=3;l=l+1) begin
                    upper[l][j]<=upper[l][j+14]; upper[l][j+14]<=0;
                end
            end
        end else if(tick) begin
            row<=routed;
            pending<=occupied | injected;
            state<=START;
            if(|injected) reached[0]<=1;
        end else if(busy) begin
            case(state)
                START: begin state<=FINE; ran<=0; end
                FINE,L1,L2: if(complete[state-1]) begin
                    // Always clock through a quiet lower layer on the way
                    // to a live higher layer (including leftover messages).
                    if(upper_live[state] || |feed[state]) begin
                        ran[state]<=1;
                        state<=state+1'b1;
                        if(|feed[state]) reached[state]<=1;
                    end else state<=WRITE;
                end
                L3: if(complete[3]) state<=WRITE;
                WRITE: begin
                    fine[ia]<=new_f[0+:3*N];
                    if(joint) fine[ib]<=new_f[3*N+:3*N];
                    oa=odd_f(new_f[0+:3*N]); ob=odd_f(new_f[3*N+:3*N]);
                    va=|new_f[0+:3*N]; vb=|new_f[3*N+:3*N];
                    flip_a=0; flip_b=axis && ^incoming[0+:N]; flip_m=0;
                    for(l=0;l<=4;l=l+1) begin
                        e=0;
                        if(l==0) e[1]=high_a;
                        else if(l==4) e[1]=rx_lip;
                        else if(ran[l]) begin
                            upper[l][ia]<=after_u[l][0+:U];
                            if(joint) upper[l][ib]<=after_u[l][U+:U];
                            e=lips[l];
                            va=va | (|after_u[l][0+:U]);
                            vb=vb | (|after_u[l][U+:U]);
                            oa=oa ^ odd_u(after_u[l][0+:U]);
                            ob=ob ^ odd_u(after_u[l][U+:U]);
                        end
                        // LocalGeometry.lip. Both inner faces use B plus
                        // the meter *only* before this plane's delayed split.
                        if(axis) begin
                            facing=e[1]^e[2];
                            flip_a=flip_a^e[0];
                            flip_b=flip_b^e[0]^facing;
                            flip_m=flip_m^(facing & prior[l]);
                        end else flip_a=flip_a^e[0]^e[2];
                    end
                    if(|receiver) received<=1;
                    if(timeout) rejected<=1;
                    if(flip_a) signs[xa]<=~signs[xa];
                    if(flip_b) signs[xb]<=~signs[xb];
                    if(flip_m) signs[meter]<=~signs[meter];
                    occupied[ia]<=va; open_end[ia]<=oa;
                    if(joint) begin occupied[ib]<=vb; open_end[ib]<=ob; end
                    pending<=pending & ~consumed;
                    state<=START;
                end
                default: state<=START;
            endcase
        end
    end
endmodule
