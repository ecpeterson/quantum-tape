// Build the two physical parity planes of walk_lake_pins from the
// departing and destructive measurements of one walking CSS round.
// The low reports plane has the old center parity in doubled coordinates.
// This includes translated data measured destructively. The high plane has
// the opposite parity and carries the old data departures. Tie all other
// inputs low. Each plane indexes floor(X/2),floor(Y/2) in fixed panels.
//
// C and E use the local masks in docs/walking-surgery-locality.md.
// The expansion for a retiring patch includes matching data reports.
// The caller supplies the input signs for any resource launch separately.
module walk_lake_readout #(
    parameter integer D=7, SLOT=328,
    localparam integer P=D+1, B=P*P, M=28*B
) (
    input wire [31:0] now,
    input wire walk,
    input wire [9:0] remaining,
    input wire [1:0] kind,
    input wire [3:0] count,
    input wire [95:0] ops,
    input wire [2*M-1:0] reports,
    output wire [2*M-1:0] pins
);
`ifdef WALK_LAKE_FAST
    wire compact;
    walk_lake_timing timing(.kind(kind),.count(count),.ops(ops),.compact(compact));
`else
    wire compact=0;
`endif
    wire [9:0] after_split=compact ? SLOT/2 : SLOT;
    wire joined=walk && kind==1 && remaining>after_split;
    wire split=joined && remaining==after_split+1;
    wire delayed=ops[5] && (ops[11:10]==3 || (count>1 && ops[23:22]==3));
    wire readout=walk && kind==2 && remaining==SLOT+1+(delayed ? 2*P : 0);
    wire [2:0] col=(now/(2*P))%7;
    wire [$clog2(P)-1:0] phase=(now>>1)%P;
    wire [$clog2(P):0] ahead={1'b0,phase}+now[0];

    function automatic integer physical(input integer slot, input [2:0] shift);
        physical=slot/7*7+(slot%7+shift)%7;
    endfunction
    // A side facing another tile *inside* a rectangle is not a boundary.
    reg [27:0] west,east,north,south,measure_x,measure_z;
    integer k,a,b;
    always @* begin
        west=0; east=0; north=0; south=0; measure_x=0; measure_z=0;
        a=0; b=0;
        for(k=0;k<8;k=k+1) if(k<count) begin
            a=physical(ops[12*k+:5],col);
            b=physical(ops[12*k+5+:5],col);
            if(joined) begin
                if(ops[12*k+10]) begin south[a]=1; north[b]=1; end
                else begin east[a]=1; west[b]=1; end
            end else if(readout) begin
                if(ops[12*k+10+:2]==0) measure_z[a]=1;
                if(ops[12*k+10+:2]==1) measure_x[a]=1;
            end
        end
    end

    function automatic [B-1:0] checkerboard();
        integer x,y;
        begin
            for(x=0;x<P;x=x+1) for(y=0;y<P;y=y+1)
                checkerboard[x*P+y]=(x+y)%2;
        end
    endfunction
    localparam [B-1:0] X=checkerboard(), Z=~X;
    localparam [B-1:0] LEFT={{(B-P){1'b0}},{P{1'b1}}}, RIGHT=LEFT<<(B-P);
    localparam [B-1:0] TOP={P{{(P-1){1'b0}},1'b1}}, BOTTOM=TOP<<(P-1);
    localparam [B-1:0] SEAM=((LEFT|RIGHT)&Z) | ((TOP|BOTTOM)&X);

    // The panel words run down each column. These shifts connect adjacent
    // rows without wrapping a y boundary onto the next x coordinate.
    function automatic [B-1:0] above(input [B-1:0] here,upper);
        above=((here<<1)&~TOP) | ((upper>>(P-1))&TOP);
    endfunction
    function automatic [B-1:0] below(input [B-1:0] here,lower);
        below=((here>>1)&~BOTTOM) | ((lower<<(P-1))&BOTTOM);
    endfunction
    function automatic [B-1:0] right(input [B-1:0] here,neighbor);
        right={neighbor[0+:P],here[P+:B-P]};
    endfunction

    wire [B-1:0] low[0:27],high[0:27],diagonal[0:27],up[0:27],down[0:27];
    wire [2*B-1:0] out_c[0:27],out_e[0:27];
    generate for(genvar g=0;g<28;g=g+1) begin: panel
        localparam integer E=(g/7)*7+(g+1)%7, W=(g/7)*7+(g+6)%7;
        localparam integer N=g>=7 ? g-7 : g, S=g<21 ? g+7 : g;
        wire [2*B-1:0] centers={reports[E*B+:B],reports[g*B+:B]};
        wire [2*B-1:0] data={reports[M+E*B+:B],reports[M+g*B+:B]};
        assign low[g]=centers[phase*P+:B];
        assign high[g]=data[phase*P+:B];

        // For v=(1,+/-1), q-v is one bin west and north on even steps,
        // one bin south on odd steps. q+v stays put or moves one bin east.
        assign diagonal[g]=now[0] ? below(high[g],high[S]) : above(high[g],high[N]);
        wire [B-1:0] before_q=now[0] ? diagonal[g] :
                                {diagonal[g][0+:B-P],diagonal[W][B-P+:P]};
        wire [B-1:0] after_q=now[0] ? right(high[g],high[E]) : high[g];
        wire [B-1:0] l=west[g]  ? 0 : LEFT;
        wire [B-1:0] r=east[g]  ? 0 : RIGHT;
        wire [B-1:0] u=north[g] ? 0 : TOP;
        wire [B-1:0] d=south[g] ? 0 : BOTTOM;
        wire [B-1:0] valid=~((Z&(l|r)) | (X&(u|d)));
        wire [B-1:0] trailing=(X&l) | (Z&(now[0] ? d : u));
        wire [B-1:0] leading=(X&r) | (Z&(now[0] ? u : d));
        wire [B-1:0] c=valid & ((trailing & low[g]) | (~trailing & before_q));
        wire [B-1:0] expansion=(trailing & low[g]) ^ (~leading & after_q);

        // The four possible translated data neighbors of q+v occupy two
        // adjacent columns. Clip the support to the retiring square.
        assign up[g]=now[0] ? above(low[g],low[N]) : low[g];
        assign down[g]=now[0] ? low[g] : below(low[g],low[S]);
        wire [B-1:0] up_r=right(up[g],up[E]), down_r=right(down[g],down[E]);
        wire [B-1:0] data_parity=
            (~LEFT & ((~TOP & up[g]) ^ (~BOTTOM & down[g]))) ^
            (~RIGHT & ((~TOP & up_r) ^ (~BOTTOM & down_r)));
        // At split only the two extra data factors just across a facing
        // square edge are measured, in X on a horizontal bridge, Z on
        // a vertical one. Additional joint checks disappear at this cut.
        wire [B-1:0] bridge=
            (X & ((west[g] ? LEFT & (up[g]^down[g]) : 0) |
                  (east[g] ? RIGHT & (up_r^down_r) : 0))) |
            (Z & ((north[g] ? TOP & (up[g]^up_r) : 0) |
                  (south[g] ? BOTTOM & (down[g]^down_r) : 0)));
        wire retiring=measure_x[g] || measure_z[g];
        wire [B-1:0] e=valid & (retiring ?
            ((measure_x[g] ? X : Z) & (expansion ^ data_parity)) :
            split ? (~SEAM & (expansion ^ bridge)) : expansion);

        // Return both planes to fixed physical panels. The expanded
        // centers can already be one panel ahead on the final odd gait.
        assign out_c[g]={{B{1'b0}},c} << (phase*P);
        assign out_e[g]={{B{1'b0}},e} << (ahead*P);
        assign pins[g*B+:B]=out_c[g][0+:B] | out_c[W][B+:B];
        assign pins[M+g*B+:B]=out_e[g][0+:B] | out_e[W][B+:B];
    end endgenerate
endmodule
