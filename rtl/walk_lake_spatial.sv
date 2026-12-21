// One physical bank per patch position. Local detector coordinates start
// at the west edge of each patch. The bank changes on each full pitch.
// Waiting rows are already addressed to the bank that will process them.
// Only the decoder state walks. No historical input is copied on a hop.
module walk_lake_spatial #(
    parameter integer D=7, PHASE=0, DEPTH=2,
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
    output wire busy,active,can_push,
    output reg rejected,geometry_fault,
    output wire [83:0] signs,
    output reg [7:0] recharted,
    output reg [3:0] reached,
    output reg received
);
    // Each waiting row has a timestamp and a stripe of N detector bits
    // at each station. The FIFO does not cross a change of geometry.
    localparam integer PTR=DEPTH<2 ? 1 : $clog2(DEPTH);
    reg [PTR-1:0] rd,wr;
    reg [$clog2(DEPTH+1)-1:0] fill;
    reg [31:0] stamps[0:DEPTH-1];
    reg [56*N-1:0] fifo[0:DEPTH-1];
    reg [55:0] pending;
    reg [5:0] hops;
    reg [4:0] beat;
    wire servicing=|pending || |hops;
    wire queued=fill!=0;
    assign busy=servicing || queued;
    wire pop=queued && !servicing;
    assign can_push=fill<DEPTH || pop;
    wire push=accept && busy;
    wire dispatch=pop || (accept && !busy);
    wire [31:0] stamp=queued ? stamps[rd] : now;
    wire [56*N-1:0] physical_hits=queued ? fifo[rd] : hits;
    wire [56*N-1:0] head;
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
    reg [W-1:0] bank[0:55];
    reg [55:0] occupied,open_end;
    reg [27:0] first,second,vertical,temporal;
    // D3/D4 and the standalone MX/MY slots may restart before their
    // former signs are settled. The vacant V bank below each slot runs
    // the new history until FOLD. Both banks continue walking.
    reg [6:0] renew;
    reg [31:0] birth;
    reg [27:0] sx,sz,sm;
    reg [2:0] offset;
    reg [31:0] epoch,work_time;
    reg preparing,reading,launch;
    reg [56*N-1:0] work_row;
    assign active=|occupied;
    wire shifting=!(|pending) && |hops;
    wire hop=shifting && (!active || beat==D-1);
    function automatic [27:0] east(input [27:0] m);
        integer r;
        for(r=0;r<28;r=r+7) east[r+:7]={m[r+:6],m[r+6]};
    endfunction
    function automatic [55:0] east2(input [55:0] m);
        integer r;
        for(r=0;r<56;r=r+14) east2[r+:14]={m[r+:12],m[r+12+:2]};
    endfunction
    function automatic integer physical(input integer slot, input [2:0] shift);
        physical=slot/7*7+(slot%7+shift)%7;
    endfunction
    // Only the narrow control and frame buses use the slot permutation.
    // Neither detector data nor the four moving grids use a barrel shifter.
    genvar g;
    generate for(g=0;g<28;g=g+1) begin: outputs
        wire [4:0] pos=physical(g,offset);
        assign signs[3*g+:3]={sm[pos],sz[pos],sx[pos]};
    end endgenerate

    wire [55:0] work,done,injected,flip_a,flip_b,flip_m,failed,rx;
    wire [1:0] result_odd[0:55],result_live[0:55];
    wire [3:0] reached_lane[0:55];
    wire [2*W-1:0] result[0:55];
    wire [55:0] update,new_live,new_odd,flip;
    wire [27:0] flip_meter;
    wire [55:0] enabled=occupied | injected;
    wire [55:0] commit=done & pending;
    wire [55:0] enables=pending;
    generate for(g=0;g<56;g=g+1) begin: unit
        localparam integer A=g/2, S=g%2;
        localparam integer EAST=14*(g/14)+(g+2)%14;
        localparam integer WEST=14*(g/14)+(g+12)%14;
        // At the outer edges there is no vertical connection.
        localparam integer SOUTH=g<42 ? g+14 : g;
        localparam integer NORTH=g>=14 ? g-14 : g;
        wire fresh=A>=21 && renew[A%7];
        wire replace_d=A>=14 && A<21 && renew[A%7];
        wire redirect=stamp>=birth && renew[A%7];
        if(A>=21) assign head[g*N+:N]=redirect ?
            physical_hits[NORTH*N+:N] : physical_hits[g*N+:N];
        else if(A>=14) assign head[g*N+:N]=redirect ? {N{1'b0}} : physical_hits[g*N+:N];
        else assign head[g*N+:N]=physical_hits[g*N+:N];
        wire [5:0] other=vertical[A] ? SOUTH : EAST;
        wire joint=first[A];
        assign injected[g]=|head[g*N+:N];
        assign work[g]=!second[A] && (enabled[g] ||
                         (joint && (vertical[A] ? enabled[SOUTH] : enabled[EAST])));
        // The only two inputs to a joint engine come from here and one
        // neighbor. In particular W5/D5 needs no special crossing network.
        wire [W-1:0] other_state=vertical[A] ? bank[SOUTH] : bank[EAST];
        wire [N-1:0] other_hits=vertical[A] ? work_row[SOUTH*N+:N] : work_row[EAST*N+:N];
        wire [2*W-1:0] both={joint ? other_state : {W{1'b0}},bank[g]};
        wire [2*N-1:0] events={joint ? other_hits : {N{1'b0}},work_row[g*N+:N]};
        // Clock enable only for pending lanes. Simulate the enable with
        // a low-phase latch to avoid waking 56 idle datapaths in Icarus.
`ifdef __ICARUS__
        reg gate;
        always @* if(!clk) gate=rst || enables[g];
        wire local_clk=clk && (gate || rst);
`else
        wire local_clk=clk;
`endif
        walk_lake_lane #(.D(D),.PHASE(PHASE)) lane(
            .clk(local_clk),.rst(rst),.start(launch && pending[g]),
            .joint(joint),.axis(joint && vertical[A]==S),
            .opposite(fresh ? S==1 : temporal[A] && vertical[A]!=S),
            .preparing(preparing || fresh),.reading(reading && !fresh),
            .now(work_time),.elapsed(work_time-(fresh ? birth : epoch)),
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
    wire [27:0] dx,dz;
    wire [3:0] touched;
    generate
        for(g=0;g<28;g=g+1) begin: delta
            assign dx[g]=update[2*g] && flip[2*g];
            assign dz[g]=update[2*g+1] && flip[2*g+1];
        end
        for(g=0;g<4;g=g+1) begin: levels
            wire [55:0] seen;
            for(genvar i=0;i<56;i=i+1) begin: mask
                assign seen[i]=reached_lane[i][g];
            end
            assign touched[g]=|(seen & commit);
        end
    endgenerate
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
            if(enter || leave) begin
                if(enter) begin
                    renew<=0;
                    birth<=now+SLOT+((ops[11:10]==3 || (count>1 && ops[23:22]==3)) ? PITCH : 0);
                end
                epoch<=now; recharted<=0;
                preparing<=enter && kind==0; reading<=enter && kind==2;
                first<=0; second<=0; temporal<=0;
                for(j=0;j<8;j=j+1) if(j<count) begin
                    x=ops[12*j+:5]; y=ops[12*j+5+:5]; basis=ops[12*j+10+:2];
                    a=physical(x,offset); b=physical(y,offset);
                    if(kind==1) begin
                        if(basis>1 || a>=28 || b>=28 ||
                           b!=(basis[0] ? a+7 : physical(a,1))) geometry_fault<=1;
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
                            if(a<14 || a>=21 || |occupied[2*(a+7)+:2]) geometry_fault<=1;
                            else begin
                                renew[a-14]<=1;
                                sx[a+7]<=0; sz[a+7]<=0; sm[a+7]<=0;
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
                    a=physical(j,offset);
                    if(clear_mask[3*j]) sx[a]<=0;
                    if(clear_mask[3*j+1]) sz[a]<=0;
                    if(clear_mask[3*j+2]) sm[a]<=0;
                end
                for(j=0;j<7;j=j+1) if(renew[j]) begin
                    if(|occupied[28+2*j+:2]) geometry_fault<=1;
                    occupied[28+2*j+:2]<=occupied[42+2*j+:2];
                    open_end[28+2*j+:2]<=open_end[42+2*j+:2];
                    occupied[42+2*j+:2]<=0; open_end[42+2*j+:2]<=0;
                    sx[14+j]<=sx[21+j]; sz[14+j]<=sz[21+j]; sm[14+j]<=0;
                    sx[21+j]<=0; sz[21+j]<=0; sm[21+j]<=0;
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
                    open_end<=east2(open_end); occupied<=east2(occupied);
                    first<=east(first); second<=east(second);
                    renew<={renew[5:0],renew[6]};
                    vertical<=east(vertical); temporal<=east(temporal);
                    sx<=east(sx); sz<=east(sz); sm<=east(sm);
                end
            end
        end
    end
endmodule
