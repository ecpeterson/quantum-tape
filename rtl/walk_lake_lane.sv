// One comparison of a single sector, on a singleton A or contact (A,B).
// Pulse start once and hold inputs through done. The low W bits belong to A.
// Each tile packs Fine, L1, L2, L3 in increasing bit order. Supply zeros for
// an absent B. No charge, message or sign carries over between transactions.
// Counting the start edge, done rises within 29+min(5,(D-1)/2) clocks.
// Fine takes at most 16+R, the three upper planes take four clocks each,
// and one final edge registers the sign, occupancy and receiver results.
module walk_lake_lane #(
    parameter integer D=7, PHASE=0,
    localparam integer N=D*((D+1)/2), W=99*N
) (
    input wire clk,rst,start,joint,axis,opposite,preparing,reading,
`ifdef WALK_LAKE_FLYBY
    input wire flyby,
`endif
    input wire [31:0] now,elapsed,
    input wire [2*N-1:0] incoming,
    input wire [2*W-1:0] state_in,
    output reg done,
    output wire [2*W-1:0] state_out,
    output reg [1:0] open_end,occupied,
    output reg flip_a,flip_b,flip_m,rejected,received,
    output reg [3:0] reached
);
    localparam integer H=(D+1)/2, U=32*N, SLOT=328;
    // Level zero is Fine, levels 1..3 are timed and 4 is the receiver.
    // A temporal wall pays no sign. A transverse link has an extra grace
    // interval beyond the split at each plane.
    reg [2:0] state; // idle=0, otherwise waiting for complete[state-1]
    wire enabled = start || state!=0;
    wire [31:0] t = enabled ? elapsed : 0;
    wire drift = (((enabled ? now : 0)+PHASE)%3)==1;
`ifdef WALK_LAKE_FLYBY
    localparam integer PITCH=2*D+2;
    wire [9:0] hold_ticks=flyby ? PITCH : SLOT;
`else
    localparam integer hold_ticks=SLOT;
`endif
    wire [4:0] wall,seam,link,prior;
    genvar g;
    generate for(g=0;g<5;g=g+1) begin: geometry
        localparam integer DELAY = g==0 ? 0 : g==1 ? 7 : g==2 ? 19 : g==3 ? 55 : 163;
        localparam integer GRACE = g==0 ? 7 : g==1 ? 12 : g==2 ? 36 : g==3 ? 108 : 0;
        assign prior[g] = t < hold_ticks+DELAY;
        assign wall[g] = opposite && ((preparing && t < 2*DELAY) ||
                                      (reading && !prior[g]));
        assign seam[g] = axis && t >= 2*DELAY && prior[g];
        assign link[g] = joint && !axis && t >= DELAY && t < hold_ticks+DELAY+GRACE;
    end endgenerate

    wire [6*N-1:0] old_f = start ? {state_in[W+:3*N],state_in[0+:3*N]} : 0;
    wire [6*N-1:0] new_f;
    wire [1:0] snapshot;
    wire [2*N-1:0] up [0:3];
    wire [3:0] complete;
    wire high_a;
    walk_lake_fine_parallel #(.D(D)) bottom(
        .clk(clk),.rst(rst),.start(start),.seam(seam[0]),.link(link[0]),
        .block_a(wall[0]),.block_b(1'b0),.state_in(old_f),
        .arrivals(start ? incoming : {2*N{1'b0}}),.state_out(new_f),
        .promotions(up[0]),.done(complete[0]),.high_a(high_a),.snapshot(snapshot)
    );
    assign state_out[0+:3*N] = new_f[0+:3*N];
    assign state_out[W+:3*N] = new_f[3*N+:3*N];

    wire [2*U-1:0] after_u [1:3];
    wire [3:1] run_u,low_a,high_inner,low_b;
    wire [4:1] upper_live;
    reg [3:1] ran;
    assign upper_live[4] = 0;
    generate for(g=1;g<=3;g=g+1) begin: stack
        localparam integer LIMIT = g==1 ? 12 : g==2 ? 36 : 108;
        localparam integer OFFSET = 3*N+(g-1)*U;
        // Isolate the wide per-site logic from unrelated bank transfers.
        reg [2*U-1:0] before_u;
        always @(posedge clk) if(start)
            before_u <= {state_in[W+OFFSET+:U],state_in[OFFSET+:U]};
        // Only skip a suffix with no old charges, messages or promotions.
        assign upper_live[g] = |before_u || upper_live[g+1];
        assign run_u[g] = state==g && complete[g-1] && (upper_live[g] || |up[g-1]);
        wire [3:0] lips;
        walk_lake_upper #(.D(D),.T(LIMIT)) plane(
            .clk(clk),.start(run_u[g]),.drift(drift),.seam(seam[g]),.link(link[g]),
            .block_a(wall[g]),.block_b(1'b0),.state_in(before_u),
            .arrivals(up[g-1]),.done(complete[g]),.state_out(after_u[g]),
            .promotions(up[g]),.lips(lips)
        );
        assign state_out[OFFSET+:U] = ran[g] ? after_u[g][0+:U] : 0;
        assign state_out[W+OFFSET+:U] = ran[g] ? after_u[g][U+:U] : 0;
        assign low_a[g] = ran[g] && lips[0];
        assign high_inner[g] = ran[g] && lips[1];
        assign low_b[g] = ran[g] && lips[2];
    end endgenerate

    function automatic odd_f(input [3*N-1:0] f);
        odd_f=^(f[0+:N]|f[N+:N]|f[2*N+:N]);
    endfunction
    // Each nonzero charge byte carries into bit 8. Messages count towards
    // occupied but never towards open_end, which is the charge parity.
    localparam [U-1:0] CHARGES={N{32'hff}}, CARRIES={N{32'h100}};
    function automatic odd_u(input [U-1:0] u);
        odd_u=^(((u & CHARGES)+CHARGES) & CARRIES);
    endfunction
    localparam [N-1:0] TOP = { {H{1'b1}}, {(N-H){1'b0}} };
    wire [2*N-1:0] receiver = ran[3] ? up[3] : 0;
    wire [N-1:0] closed = (wall[4] ? ~TOP : {N{1'b0}}) |
                          (seam[4] ? {N{1'b0}} : TOP);
    // A promotion onto an open seam times out. Only an absorbing seam
    // pays the lip (Decoder._receive and LocalGeometry.lip).
    wire rx_lip = !seam[4] && ^(receiver[0+:N] & TOP);
    wire [4:0] facing = {rx_lip, high_inner ^ low_b, high_a};

    // A charge present *before* L1 wall cleanup has stored byte age+1.
    // At the flying split, use the old label for residents whose L1
    // birth predates the end of its first walking gait. The old label
    // differs only by the XX meter bit. No links persist, and neither a
    // promotion arriving now nor a neighboring charge can qualify.
`ifdef WALK_LAKE_FLYBY
    wire [H-1:0] residents;
    for(genvar v=0;v<H;v=v+1) begin: settle_seam
        wire [7:0] stored=stack[1].before_u[32*(N-H+v)+:8];
        assign residents[v]=flyby && axis && elapsed==PITCH+7 &&
                            stored>=PITCH-8 && stored<=12;
    end
    wire resident_flip=^residents;
`else
    wire resident_flip=0;
`endif

    integer l;
    reg [1:0] valid,parity;
    always @(posedge clk) begin
        done<=0;
        if(rst) begin
            state<=0;
            ran<=0;
        end else if(start) begin
            state<=1;
            ran<=0;
            reached<={3'b0,|incoming};
        end else if(state!=0 && complete[state-1]) begin
            if(|run_u) begin
                ran<=ran | run_u;
                reached[state]<=|up[state-1];
                state<=state+1'b1;
            end else begin
                valid={|new_f[3*N+:3*N],|new_f[0+:3*N]};
                parity={odd_f(new_f[3*N+:3*N]),odd_f(new_f[0+:3*N])};
                for(l=1;l<=3;l=l+1) if(ran[l]) begin
                    valid=valid | {|after_u[l][U+:U],|after_u[l][0+:U]};
                    parity=parity ^ {odd_u(after_u[l][U+:U]),odd_u(after_u[l][0+:U])};
                end
                occupied<=valid;
                open_end<=parity;
                // Both inner faces pay B during an axial contact. Each
                // contributes to the meter only before its delayed split.
                flip_a<=(^low_a) ^ (!axis && ^low_b);
                flip_b<=axis && ((^incoming[0+:N]) ^ (^low_a) ^ (^facing));
                flip_m<=(axis && ^(prior & facing)) ^ resident_flip;
                received<=|receiver;
                rejected<=|(receiver & ~{ {N{1'b0}}, closed });
                done<=1;
                state<=0;
            end
        end
    end
endmodule
