// One physical bank per patch position. Local detector coordinates start
// at the west edge of each patch. The bank changes on each full pitch.
// Waiting rows retain their virtual comparison addresses until dispatch.
// Only the decoder state walks. No historical input is copied on a hop.
module walk_lake_spatial #(
    parameter integer D=7, PHASE=0, DEPTH=2, NF=8, ND=9, DATA_PHASE=0,
`ifdef WALK_LAKE_FLYBY
    localparam integer PORT=1, SWITCHED=0,
`elsif WALK_LAKE_TURNOUT
    localparam integer PORT=1, SWITCHED=1,
`else
    localparam integer PORT=0, SWITCHED=0,
`endif
    localparam integer F=PORT ? NF : 7, C=PORT ? ND : 7,
    localparam integer LOOP=2*F, DATA=LOOP+2*SWITCHED, SPARE=DATA+C,
    localparam integer B=SPARE+C,L=2*B,I=$clog2(L),
    localparam integer H=(D+1)/2, N=D*H, W=99*N, BUS=99*H, PITCH=2*D+2, SLOT=328
) (
    input wire clk,rst,enter,leave,settle,accept,probe,
    input wire [31:0] now,
    input wire [9:0] row_count,
    input wire [1:0] kind,
    input wire [3:0] count,
    input wire [95:0] ops,
    input wire [83:0] source_word,clear_mask,
    input wire [56*N-1:0] hits,
`ifdef WALK_LAKE_PIPELINE
    // B cuts can open a temporal wall independently of a disjoint
    // contact. The contact epoch still times the delayed split.
    input wire [31:0] wall_epoch,
    input wire [27:0] wall_px,wall_pz,wall_mx,wall_mz,create,
    input wire my_face,
`endif
    output wire busy,active,can_push,
    output reg rejected,geometry_fault,
    output wire [83:0] signs,
    output reg [7:0] recharted,
    output reg [3:0] reached,
    output reg received
);
`ifdef WALK_LAKE_PIPELINE
    localparam [4:0] RECEIVER=18; // D4
`else
    localparam [4:0] RECEIVER=19; // D5
`endif
    // Each waiting row has a timestamp and a stripe of N detector bits
    // at each station. The FIFO does not cross a change of geometry.
    localparam integer PTR=DEPTH<2 ? 1 : $clog2(DEPTH);
    reg [PTR-1:0] rd,wr;
    reg [$clog2(DEPTH+1)-1:0] fill;
    reg [31:0] stamps[0:DEPTH-1];
    reg [56*N-1:0] fifo[0:DEPTH-1];
    reg [L-1:0] pending;
    // A quiet span of 1022 rows starting at offset 2 crosses 64
    // pitches at distance seven (the long unequal-ring alignment).
    reg [6:0] hops;
    reg [4:0] beat;
    wire servicing=|pending || |hops;
    wire queued=fill!=0;
    assign busy=servicing || queued;
    wire pop=queued && !servicing;
    assign can_push=fill<DEPTH || pop;
    wire push=accept && busy;
    wire dispatch=pop || (accept && !busy);
    wire [31:0] stamp=queued ? stamps[rd] : now;
    wire [56*N-1:0] virtual_hits=queued ? fifo[rd] : hits;
    wire [L*N-1:0] head;
    wire [9:0] span=queued ? 10'd1 : row_count;
    always @(posedge clk) begin
        if(rst) begin fill<=0; rd<=0; wr<=0; end
        else begin
            if(push) begin
                fifo[wr]<=hits;
                stamps[wr]<=now;
                wr<=wr==DEPTH-1 ? 0 : wr+1'b1;
            end
            if(pop) rd<=rd==DEPTH-1 ? 0 : rd+1'b1;
            if(push!=pop) fill<=push ? fill+1'b1 : fill-1'b1;
        end
    end

    // A clocked pitch transfer shifts one D-th of the state on each
    // east link, simultaneously on every row. Open contacts follow it.
    reg [W-1:0] bank[0:L-1];
    reg [L-1:0] occupied,open_end;
    reg [B-1:0] first,second,vertical,temporal;
    // D3/D4 and the standalone MX/MY slots may restart before their
    // former signs are settled. The vacant V bank below each slot runs
    // the new history until FOLD. Both banks continue walking.
    reg [C-1:0] renew;
    reg [31:0] birth;
    reg [B-1:0] sx,sz,sm;
    reg [2:0] offset;
    reg [31:0] epoch,work_time;
    reg preparing,reading,launch;
    reg [L*N-1:0] work_row;
    assign active=|occupied;
    wire shifting=!(|pending) && |hops;
    wire hop=shifting && (!active || beat==D-1);
    // The input FIFO and comparison stage keep their compact 7-column
    // interface. The automata and their registers live at physical panels.
    // Advance the decoder's local copies of the two positions only when
    // a pitch transfer commits. Neither FIFO can pull them into the future.
    reg [$clog2(F)-1:0] fcol;
    reg [$clog2(C)-1:0] dcol;
    reg [1:0] loops;
    reg [31:0] next_pitch,release_at;
    reg paired;
    reg [1:0] births;
    integer k;
    always @* begin
        births=0;
        if(enter && kind==0)
            for(k=0;k<8;k=k+1) if(k<count && ops[12*k+10+:2]==0) begin
                if(ops[12*k+:5]==12) births[0]=1;
                if(ops[12*k+:5]==19) births[1]=1;
            end
    end
`ifdef WALK_LAKE_FLYBY
    wire start_pair=enter && kind==1 && count==1 && ops[11:0]=={2'd1,RECEIVER,5'd12};
`else
    wire start_pair=PORT && &births;
`endif
    wire [1:0] here=loops | {2{SWITCHED && start_pair}};
    // The last detector row on the loop is serviced *before* the move.
    // Even a compressed run advances one pitch at a time.
    wire [1:0] divert=(SWITCHED && paired && next_pitch>=release_at) ?
        loops & {dcol==C-5,fcol==2} : 0;
    always @(posedge clk) begin
        if(rst) begin
            fcol<=0; dcol<=DATA_PHASE; loops<=0; next_pitch<=PITCH;
            paired<=0; release_at<=0;
        end else begin
`ifdef WALK_LAKE_FLYBY
            if(start_pair) begin
`else
            if(start_pair) loops<=3;
            if(enter && kind==1 && loops==3) begin
`endif
                paired<=1;
                release_at<=now+SLOT+PITCH;
            end
            if(leave && kind==1) paired<=0;
            if(hop) begin
                next_pitch<=next_pitch+PITCH;
                fcol<=fcol==F-1 ? 0 : fcol+1'b1;
                dcol<=dcol==C-1 ? 0 : dcol+1'b1;
                loops<=loops & ~divert;
            end
        end
    end
    function automatic integer physical(input integer slot,f,d,input [1:0] short_lane);
        integer j;
        begin
            j=slot%7;
            case(slot/7)
                0: physical=(j+f)%F;
                1: physical=j==5 && short_lane[0] ? LOOP :
                            F+(j+f+(j>=5 ? F-7 : 0))%F;
                2: physical=j==5 && short_lane[1] ? LOOP+1 : DATA+(j+d)%C;
                default: physical=SPARE+(j+d)%C;
            endcase
        end
    endfunction

    // Inverse for routing detectors. 28 denotes an empty physical bank.
    function automatic integer logical_slot(input integer a,f,d,input [1:0] short_lane);
        integer j;
        begin
            logical_slot=28;
            if(a<F) begin
                j=(a+F-f)%F;
                if(j<7) logical_slot=j;
            end else if(a<LOOP) begin
                j=(a-f)%F;
                if(j>=F-2) j=j-(F-7);
                else if(j>=5) j=7;
                if(j<7 && !(j==5 && short_lane[0])) logical_slot=7+j;
            end else if(a<DATA) begin
                if(short_lane[a-LOOP]) logical_slot=a==LOOP ? 12 : 19;
            end else begin
                j=(a-DATA+C-d)%C;
                if(j<7 && !(a<SPARE && j==5 && short_lane[1]))
                    logical_slot=(a<SPARE ? 14 : 21)+j;
            end
        end
    endfunction
    function automatic integer neighbor(input integer a,step);
        integer base,n;
        begin
            base=a<F ? 0 : a<LOOP ? F : a<DATA ? a : a<SPARE ? DATA : SPARE;
            n=a<LOOP ? F : a<DATA ? 1 : C;
            neighbor=base+(a-base+n+step)%n;
        end
    endfunction
    wire [I-1:0] w5=physical(12,fcol,dcol,loops);
    wire [I-1:0] receiver=physical(RECEIVER,fcol,dcol,loops);
`ifndef WALK_LAKE_PIPELINE
    wire [I-1:0] d5=receiver; // A-profile observation point
`endif
    wire [B-1:0] next_first,next_second,next_vertical,next_temporal,next_sx,next_sz,next_sm;
    wire [L-1:0] next_open,next_occupied;
    wire [L*N-1:0] physical_hits;
    genvar g;
    generate for(g=0;g<28;g=g+1) begin: outputs
        wire [I-1:0] pos=physical(g,fcol,dcol,loops);
        assign signs[3*g+:3]={sm[pos],sz[pos],sx[pos]};
    end endgenerate
    for(genvar p=0;p<B;p=p+1) begin: panel
        localparam integer WEST=neighbor(p,-1);
        // Swap the destinations of the loop and its vacant main panel.
        // Its vacated loop receives zero from panel 0, never a copy.
        wire [I-1:0] upstream=SWITCHED && divert[0] && p==F+1 ? LOOP :
            SWITCHED && divert[1] && p==DATA+1 ? LOOP+1 :
            SWITCHED && divert[0] && p==LOOP ? F :
            SWITCHED && divert[1] && p==LOOP+1 ? DATA : WEST;
        assign next_occupied[2*p+:2]=occupied[2*upstream+:2];
        assign next_open[2*p+:2]=open_end[2*upstream+:2];
        assign next_first[p]=first[upstream];
        assign next_second[p]=second[upstream];
        assign next_vertical[p]=vertical[upstream];
        assign next_temporal[p]=temporal[upstream];
        assign next_sx[p]=sx[upstream];
        assign next_sz[p]=sz[upstream];
        assign next_sm[p]=sm[upstream];
        if(PORT) begin: route
            wire [4:0] slot=logical_slot(p,fcol,dcol,loops);
            wire [4:0] addr=slot/7*7+(slot%7+offset)%7;
            assign physical_hits[2*p*N+:2*N]=slot==28 ? 0 : virtual_hits[2*addr*N+:2*N];
        end else assign physical_hits[2*p*N+:2*N]=virtual_hits[2*p*N+:2*N];
    end

    wire [L-1:0] work,done,injected,flip_a,flip_b,flip_m,failed,rx;
    wire [1:0] result_odd[0:L-1],result_live[0:L-1];
    wire [3:0] reached_lane[0:L-1];
    wire [2*W-1:0] result[0:L-1];
    wire [L-1:0] update,new_live,new_odd,flip;
    wire [B-1:0] flip_meter;
    wire [L-1:0] enabled=occupied | injected;
    wire [L-1:0] commit=done & pending;
    wire [L-1:0] enables=pending;
    generate for(g=0;g<L;g=g+1) begin: unit
        localparam integer A=g/2, S=g%2;
        localparam integer EAST=2*neighbor(A,1)+S;
        wire [I-1:0] WEST=2*panel[A].upstream+S;
        // F/W and D/V have fixed vertical neighbors. The W5 port engine
        // remains paired until the split guard ends, even after one or
        // both halves leave. Only this pair needs a variable peer link.
        wire [I-1:0] SOUTH=A<F ? g+2*F :
            A<DATA ? (PORT ? 2*receiver+S : g+14) : A<SPARE ? g+2*C : g;
        wire [I-1:0] NORTH=A<F ? g : A<LOOP ? g-2*F :
            A<SPARE ? (PORT ? 2*w5+S : g-14) : g-2*C;
        wire fresh=A>=SPARE && renew[(A+C-(DATA%C))%C];
        wire replace_d=A>=DATA && A<SPARE && renew[(A+C-(DATA%C))%C];
        wire redirect=stamp>=birth && renew[(A+C-(DATA%C))%C];
        if(A>=SPARE) assign head[g*N+:N]=redirect ?
            physical_hits[NORTH*N+:N] : physical_hits[g*N+:N];
        else if(A>=DATA) assign head[g*N+:N]=redirect ? {N{1'b0}} : physical_hits[g*N+:N];
        else assign head[g*N+:N]=physical_hits[g*N+:N];
        wire [I-1:0] other=vertical[A] ? SOUTH : EAST;
        wire joint=first[A];
        assign injected[g]=|head[g*N+:N];
        assign work[g]=!second[A] && (enabled[g] ||
                         (joint && (vertical[A] ? enabled[SOUTH] : enabled[EAST])));
        wire [W-1:0] other_state=vertical[A] ? bank[SOUTH] : bank[EAST];
        wire [N-1:0] other_hits=vertical[A] ? work_row[SOUTH*N+:N] : work_row[EAST*N+:N];
        wire [2*W-1:0] both={joint ? other_state : {W{1'b0}},bank[g]};
        wire [2*N-1:0] events={joint ? other_hits : {N{1'b0}},work_row[g*N+:N]};
        // Clock enable only for pending lanes. Simulate the enable with
        // a low-phase latch to avoid waking idle datapaths in Icarus.
`ifdef __ICARUS__
        reg gate;
        always @* if(!clk) gate=rst || enables[g];
        wire local_clk=clk && (gate || rst);
`else
        wire local_clk=clk;
`endif
`ifdef WALK_LAKE_PIPELINE
        // split-prep and read-after-join guards can coexist. A new
        // D3/D4 lifetime uses its spare bank and its own birth cut.
        wire [4:0] slot=panel[A].route.slot;
        wire px=slot<28 && wall_px[slot],pz=slot<28 && wall_pz[slot];
        wire mx=slot<28 && wall_mx[slot],mz=slot<28 && wall_mz[slot];
        wire opposite=fresh ? S==1 : S==1 ? (pz || mz) : (px || mx);
        wire is_prep=fresh || px || pz;
        wire is_read=!fresh && (mx || mz);
        wire [31:0] since=fresh ? birth : (px || pz || mx || mz) ? wall_epoch : epoch;
`else
        wire opposite=fresh ? S==1 : temporal[A] && vertical[A]!=S;
        wire is_prep=preparing || fresh,is_read=reading && !fresh;
        wire [31:0] since=fresh ? birth : epoch;
`endif
        walk_lake_lane #(.D(D),.PHASE(PHASE)) lane(
            .clk(local_clk),.rst(rst),.start(launch && pending[g]),
            .joint(joint),.axis(joint && vertical[A]==S),
`ifdef WALK_LAKE_FLYBY
            .flyby(paired && joint && A==w5),
`endif
            .opposite(opposite),.preparing(is_prep),.reading(is_read),
            .now(work_time),.elapsed(work_time-since),
            .incoming(events),.state_in(both),.done(done[g]),.state_out(result[g]),
            .open_end(result_odd[g]),.occupied(result_live[g]),.flip_a(flip_a[g]),
            .flip_b(flip_b[g]),.flip_m(flip_m[g]),.rejected(failed[g]),
            .received(rx[g]),.reached(reached_lane[g])
        );

        // Only the first endpoint runs the pair. The second endpoint
        // receives its half from the west or north on that same commit.
        wire from_n=second[A] && vertical[A];
        wire from_w=second[A] && !vertical[A];
        assign update[g]=from_n ? commit[NORTH] : from_w ? commit[WEST] : commit[g];
        assign flip[g]=from_n ? flip_b[NORTH] : from_w ? flip_b[WEST] : flip_a[g];
        assign new_live[g]=from_n ? result_live[NORTH][1] :
                           from_w ? result_live[WEST][1] : result_live[g][0];
        assign new_odd[g]=from_n ? result_odd[NORTH][1] :
                          from_w ? result_odd[WEST][1] : result_odd[g][0];
        if(S==0) assign flip_meter[A]=(commit[g] && flip_m[g]) ||
                                        (commit[g+1] && flip_m[g+1]);
        // Traffic on the east link is independent of the occupancy of
        // any input queue. After D beats this bank contains its west peer.
        always @(posedge clk) begin
            if(rst) bank[g]<=0;
            else if(settle && replace_d) bank[g]<=bank[SOUTH];
            else if(settle && fresh) bank[g]<=0;
            else if(shifting && (occupied[g] || occupied[WEST]))
                bank[g]<={bank[WEST][BUS-1:0],bank[g][W-1:BUS]};
            else if(update[g])
                bank[g]<=from_n ? result[NORTH][W+:W] :
                         from_w ? result[WEST][W+:W] : result[g][0+:W];
        end
    end endgenerate

    // The same slot orientation controls both sectors. At an opening
    // use the old signs and the parity of live charges on *all* levels.
    wire [B-1:0] dx,dz;
    wire [3:0] touched;
    generate
        for(g=0;g<B;g=g+1) begin: delta
            assign dx[g]=update[2*g] && flip[2*g];
            assign dz[g]=update[2*g+1] && flip[2*g+1];
        end
        for(g=0;g<4;g=g+1) begin: levels
            wire [L-1:0] seen;
            for(genvar i=0;i<L;i=i+1) begin: mask
                assign seen[i]=reached_lane[i][g];
            end
            assign touched[g]=|(seen & commit);
        end
    endgenerate
`ifdef WALK_LAKE_FAST
    wire compact;
    walk_lake_timing timing(.kind(kind),.count(count),.ops(ops),.compact(compact));
`else
    wire compact=0;
`endif
    integer j,a,b,x,y;
    reg [1:0] basis;
    reg par;
    always @(posedge clk) begin
        if(rst) begin
            sx<=0; sz<=0; sm<=0; offset<=0; pending<=0;
            first<=0; second<=0; temporal<=0; vertical<=0; renew<=0; birth<=0;
            epoch<=0; reading<=0; preparing<=0; launch<=0;
            hops<=0; beat<=0; open_end<=0; occupied<=0;
            rejected<=0; geometry_fault<=0; reached<=0; received<=0; recharted<=0;
        end else begin
            launch<=0;
`ifdef WALK_LAKE_FLYBY
            // The decoder advances its own bank positions on completed
            // transfers. Check the physical rendezvous at the input cut.
            if(start_pair && (now%PITCH!=0 || w5!=F || receiver!=DATA))
                geometry_fault<=1;
            if(leave && paired && now!=release_at) geometry_fault<=1;
`else
            if(leave && paired && |loops) geometry_fault<=1;
            if(shifting && ((divert[0] && |occupied[2*F+:2]) ||
                            (divert[1] && |occupied[2*DATA+:2]))) geometry_fault<=1;
`endif
`ifdef WALK_LAKE_PIPELINE
            // Independent station verdicts may arrive during a data
            // read. Only the newly vacated bank may be initialized.
            if(my_face) begin
                a=physical(18,fcol,dcol,loops);
                sx[a]<=sx[a]^source_word[3*18]; sz[a]<=sz[a]^source_word[3*18+1];
            end
            for(j=0;j<28;j=j+1) if(create[j]) begin
                a=physical(j,fcol,dcol,loops);
                if(|occupied[2*a+:2]) geometry_fault<=1;
                sx[a]<=source_word[3*j]; sz[a]<=source_word[3*j+1]; sm[a]<=0;
            end
`endif
            if(enter || leave) begin
                if(enter) begin
                    renew<=0;
                    birth<=now+SLOT+((ops[11:10]==3 || (count>1 && ops[23:22]==3)) ? PITCH : 0);
                end
                // A folded read enters after the first half of its
                // pre-read walk. Its temporal wall opens at the actual
                // measurement cut plus the ordinary per-plane delay.
                epoch<=enter && kind==2 && compact ? now-SLOT/2 : now;
                recharted<=0;
                preparing<=enter && kind==0; reading<=enter && kind==2;
                first<=0; second<=0; temporal<=0;
                for(j=0;j<8;j=j+1) if(j<count) begin
                    x=ops[12*j+:5]; y=ops[12*j+5+:5]; basis=ops[12*j+10+:2];
                    a=physical(x,fcol,dcol,here); b=physical(y,fcol,dcol,here);
                    if(kind==1) begin
`ifdef WALK_LAKE_FLYBY
                        if(enter && basis[0] && x>=7 && x<14 && !start_pair)
                            geometry_fault<=1;
`endif
                        if(basis>1 || x>=28 || y>=28 ||
                           (basis[0] ? y!=(x==12 ? RECEIVER : x+7) : b!=neighbor(a,1))) geometry_fault<=1;
                        if(enter) begin
                            first[a]<=1; second[b]<=1;
                            vertical[a]<=basis[0]; vertical[b]<=basis[0];
                        end
                        par=open_end[2*a+basis[0]];
                        recharted[j]<=par;
                        if(enter) sm[a]<=par ^ (basis[0] ? sz[a]^sz[b] : sx[a]^sx[b]);
                        if(par) begin
                            if(basis[0]) sz[b]<=~sz[b];
                            else sx[b]<=~sx[b];
                        end
                    end else if(enter) begin
                        temporal[a]<=!basis[1]; vertical[a]<=basis[0];
                        if(kind==2 && ops[12*j+5]) begin
                            if(a<DATA || a>=SPARE || |occupied[2*(a+C)+:2]) geometry_fault<=1;
                            else begin
                                renew[a-DATA]<=1;
                                sx[a+C]<=0; sz[a+C]<=0; sm[a+C]<=0;
                            end
                        end
                        if(kind==0) begin
                            sx[a]<=source_word[3*x]; sz[a]<=source_word[3*x+1];
                            sm[a]<=0;
                        end
                    end
                end
            end else if(settle) begin
                for(j=0;j<28;j=j+1) begin
                    a=physical(j,fcol,dcol,loops);
                    if(clear_mask[3*j]) sx[a]<=0;
                    if(clear_mask[3*j+1]) sz[a]<=0;
                    if(clear_mask[3*j+2]) sm[a]<=0;
                end
                for(j=0;j<C;j=j+1) if(renew[j]) begin
                    if(|occupied[2*DATA+2*j+:2]) geometry_fault<=1;
                    occupied[2*DATA+2*j+:2]<=occupied[2*SPARE+2*j+:2];
                    open_end[2*DATA+2*j+:2]<=open_end[2*SPARE+2*j+:2];
                    occupied[2*SPARE+2*j+:2]<=0; open_end[2*SPARE+2*j+:2]<=0;
                    sx[DATA+j]<=sx[SPARE+j]; sz[DATA+j]<=sz[SPARE+j]; sm[DATA+j]<=0;
                    sx[SPARE+j]<=0; sz[SPARE+j]<=0; sm[SPARE+j]<=0;
                end
                renew<=0;
            end else if(dispatch) begin
                work_time<=stamp;
                work_row<=head;
                pending<=work;
                launch<=|work;
                // The terminal probe and its ideal drain do not walk.
                hops<=probe ? 0 : ((stamp%PITCH)+span)/PITCH;
            end else if(|commit) begin
                pending<=pending & ~commit;
                open_end<=(open_end & ~update) | (new_odd & update);
                occupied<=(occupied & ~update) | (new_live & update);
                sx<=sx^dx; sz<=sz^dz; sm<=sm^flip_meter;
                reached<=reached|touched;
                if(|(rx & commit)) received<=1;
                if(|(failed & commit)) rejected<=1;
            end else if(shifting) begin
                if(!hop) beat<=beat+1'b1;
                else begin
                    beat<=0; hops<=hops-1'b1;
                    offset<=offset==6 ? 0 : offset+1'b1;
                    open_end<=next_open; occupied<=next_occupied;
                    first<=next_first; second<=next_second;
                    renew<={renew[C-2:0],renew[C-1]};
                    vertical<=next_vertical; temporal<=next_temporal;
                    sx<=next_sx; sz<=next_sz; sm<=next_sm;
                end
            end
        end
    end
endmodule
