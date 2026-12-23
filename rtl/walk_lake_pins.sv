// Local comparison front end. Every physical p x p panel has one bit per
// center per half-row. The low bus carries contraction parities at the old
// centers and the high bus carries expansion/data parities at the new ones.
// The current gait selects the even/even or odd/odd doubled sublattice.
// Accept and now are the acquisition clock, independent of FIFO retirement.
module walk_lake_pins #(
    parameter integer D=7, SLOT=328,
    localparam integer P=D+1, H=P/2, N=D*H, B=P*P, M=28*B
) (
    input wire clk,rst,accept,walk,
    input wire [31:0] now,
    input wire [9:0] remaining,
    input wire [1:0] kind,
    input wire [3:0] count,
    input wire [95:0] ops,
    input wire [2*M-1:0] pins,
`ifdef WALK_LAKE_PIPELINE
    // Unlike the serialized profile, a B cut can mix a preparation,
    // destructive readout and a change of seam on disjoint panels.
    input wire [27:0] pipe_px,pipe_pz,pipe_mx,pipe_mz,
    input wire pipe_open,pipe_split,
`endif
    output wire [56*N-1:0] hits,
    output wire pending
);
    // The next old centers coincide with the previous new centers.
    // There is no need to ship delayed syndrome words around the ring.
    reg [M-1:0] carry;
    wire [M-1:0] old=carry ^ pins[0+:M];
    wire [M-1:0] expansion=pins[M+:M];
    wire [M-1:0] discard;
    assign pending=|carry;
    always @(posedge clk) begin
        if(rst) carry<=0;
        else if(accept) carry<=expansion & ~discard;
    end

    wire [2:0] col=(now/(2*P))%7;
    wire [$clog2(P)-1:0] phase=(now>>1)%P;
    wire [$clog2(P):0] ahead={1'b0,phase}+now[0];
`ifdef WALK_LAKE_PIPELINE
    wire born=pipe_open,split=pipe_split;
`else
    // Control for the two temporal boundaries. T/Y launch signs already
    // include their own preparation. Derive cut positions from rows left
    // after each cut. A new joint has no old seam constraint.
    wire renewal=kind==2 && ops[5];
    wire delayed=renewal && (ops[11:10]==3 || (count>1 && ops[23:22]==3));
    wire prep=walk && (kind==0 || renewal) && remaining==SLOT;
`ifdef WALK_LAKE_FAST
    wire compact;
    walk_lake_timing timing(.kind(kind),.count(count),.ops(ops),.compact(compact));
`else
    wire compact=0;
`endif
    wire [9:0] after_split=compact ? SLOT/2 : SLOT;
`ifdef WALK_LAKE_FLYBY
    // The serialized W5-D5 XX contact has PITCH joined rounds, then
    // the full SLOT guard. The measurement cut stays at SLOT+1.
    wire port_pair=count==1 && ops[11:0]==12'h66c;
    wire born=walk && kind==1 && remaining==after_split+(port_pair ? 2*P : SLOT);
`else
    wire born=walk && kind==1 && remaining==2*SLOT;
`endif
    wire split=walk && kind==1 && remaining==after_split+1;
    wire readout=walk && kind==2 && remaining==SLOT+1+(delayed ? 2*P : 0);

    reg [27:0] measure_x,measure_z;
    integer k,a;
    always @* begin
        measure_x=0; measure_z=0; a=0;
        if(prep || readout) for(k=0;k<8;k=k+1) if(k<count) begin
            a=ops[12*k+:5];
            a=(a/7)*7+(a%7+col)%7;
            if(prep && renewal) measure_z[a]=ops[12*k+5];
            else begin
                if(ops[12*k+10+:2]==0) measure_z[a]=1;
                if(ops[12*k+10+:2]==1) measure_x[a]=1;
            end
        end
    end

`endif
    // Constant checkerboard masks. The only valid boundary checks at
    // x=0,d in the Z chart or y=0,d in the X chart are the extra seam
    // checks. All simultaneous joints share their start and split times.
    function automatic [B-1:0] mask(input integer what);
        integer x,y,s;
        begin
            for(x=0;x<P;x=x+1) for(y=0;y<P;y=y+1) begin
                s=(x+y)%2;
                mask[x*P+y]=what==2 ? (s ? (y==0 || y==D) : (x==0 || x==D)) : s==what;
            end
        end
    endfunction
    localparam [B-1:0] Z=mask(0), X=mask(1), SEAM=mask(2);
    wire [B-1:0] tile[0:27];
    wire [2*B-1:0] drop[0:27];
    generate for(genvar g=0;g<28;g=g+1) begin: panel
        localparam integer E=(g/7)*7+(g+1)%7, W=(g/7)*7+(g+6)%7;
`ifdef WALK_LAKE_PIPELINE
        // W5 and D4 meet at one physical column even though their
        // virtual addresses differ by one. F/W and D/V stay aligned.
        localparam integer S=g>=7 && g<14 ? 14+(g+6)%7 : g+7<28 ? g+7 : g;
        wire [4:0] slot=(g/7)*7+(g+7-col)%7;
        wire px=pipe_px[slot],pz=pipe_pz[slot],mx=pipe_mx[slot],mz=pipe_mz[slot];
`else
        localparam integer S=g+7<28 ? g+7 : g;
        wire px=prep && measure_x[g],pz=prep && measure_z[g];
        wire mx=readout && measure_x[g],mz=readout && measure_z[g];
`endif
        // Only this panel and the adjacent one can contain a patch.
        wire [2*B-1:0] in_pair={old[E*B+:B],old[g*B+:B]};
        wire [2*B-1:0] out_pair={expansion[E*B+:B],expansion[g*B+:B]};
        wire [B-1:0] incoming=in_pair[phase*P+:B];
        wire [B-1:0] outgoing=out_pair[ahead*P+:B];
        wire [B-1:0] keep=px ? X : pz ? Z : born ? ~SEAM : {B{1'b1}};
        // A retiring patch compares its last expansion to the data
        // reports on this edge. It contributes no later comparison.
        assign tile[g]=(incoming & keep) ^
                       (outgoing & (mx ? X : mz ? Z : {B{1'b0}}));
        wire [B-1:0] end_mask=(mx || mz) ? {B{1'b1}} : split ? SEAM : {B{1'b0}};
        assign drop[g]={{B{1'b0}},end_mask} << (ahead*P);
        assign discard[g*B+:B]=drop[g][0+:B] | drop[W][B+:B];

        // Each pair of seam checks addresses the same high-lip site.
        // Fold the low side of the east/south neighbor into A by XOR.
        for(genvar u=1;u<=D;u=u+1) begin: along
            for(genvar v=0;v<H;v=v+1) begin: across
                localparam integer J=(u-1)*H+v;
                localparam integer Y=2*v+(u%2), Q=2*v+1-(u%2);
                assign hits[(2*g)*N+J]=tile[g][u*P+Y] ^
                                         (u==D && tile[E][2*v]);
                assign hits[(2*g+1)*N+J]=tile[g][Q*P+u] ^
                                           (u==D && g<21 && tile[S][(2*v+1)*P]);
            end
        end
    end endgenerate
endmodule
