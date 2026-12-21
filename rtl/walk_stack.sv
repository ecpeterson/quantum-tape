// Four delayed CA levels for the Z sector of a moving surgery schedule.
// One spatial array is reused across levels and passes. The generated
// wrapper supplies fixed detector wiring, seam switches and output masks.
// State is a stack of one-hot age planes, shortest ages in the low bits.
// Commands and reductions are shared. Data motion uses nearest neighbours.
module walk_stack_core #(
    parameter integer D=5, PATCHES=3, S=6, NT=256,
    localparam integer W=D*PATCHES-1, H=D/2+1, N=W*H, A=16, F=N*A
) (
    input wire clk, rst, en, in_valid,
    input wire [N-1:0] arrivals,
    input wire [PATCHES-2:0] joined,
    input wire [(PATCHES+1)*S-1:0] exit_mask,
    output wire in_ready, occupied,
    output reg out_valid,
    output reg [S-1:0] delta,
    output reg [$clog2(NT)-1:0] tick,
    output reg [1:0] level
);
    reg busy;
    reg [1:0] substep;
    reg [3:0] phase;
    reg [N-1:0] incoming;
    wire extra = |substep;
    wire drift = !extra && phase==1;
    wire timed = level!=3;
    assign in_ready = !busy;

    function automatic [N-1:0] column(input integer x);
        reg [W-1:0] row;
        begin
            row = 0;
            row[x-1] = 1;
            column = {H{row}};
        end
    endfunction

    function automatic [N-1:0] direction(input integer k);
        integer x, u;
        begin
            direction = 0;
            for (x=1; x<=W; x=x+1) begin
                u=x%D;
                if ((k==0 && u!=0 && u<=D/2) ||
                    (k==1 && u>D/2) ||
                    (k==2 && (u==D/2 || u==D/2+1)))
                    direction = direction | column(x);
            end
        end
    endfunction

    localparam [N-1:0] WEST=direction(0), EAST=direction(1), COPY=direction(2);
    localparam [N-1:0] SEAMS=~(WEST|EAST), FIRST=column(1), LAST=column(W);
    localparam [N-1:0] ROW={{(N-W){1'b0}}, {W{1'b1}}};
    function automatic [N-1:0] barriers(input [PATCHES-2:0] openings);
        integer k;
        begin
            barriers = 0;
            for (k=1; k<PATCHES; k=k+1)
                if (!openings[k-1]) barriers = barriers | column(k*D);
        end
    endfunction
    wire [N-1:0] blocked=barriers(joined);

    function automatic [N-1:0] any_age(input [F-1:0] field);
        integer a;
        begin
            any_age = 0;
            for (a=0; a<A; a=a+1)
                any_age = any_age | field[a*N+:N];
        end
    endfunction
    function automatic [F-1:0] youngest(input [F-1:0] field);
        integer a;
        reg [N-1:0] seen;
        begin
            seen = 0;
            for (a=0; a<A; a=a+1) begin
                youngest[a*N+:N] = field[a*N+:N] & ~seen;
                seen = seen | field[a*N+:N];
            end
        end
    endfunction
    function automatic [F-1:0] xplus(input [F-1:0] field);
        xplus=(field & ~{A{LAST}})<<1;
    endfunction
    function automatic [F-1:0] xminus(input [F-1:0] field);
        xminus=(field & ~{A{FIRST}})>>1;
    endfunction
    function automatic [F-1:0] yplus(input [F-1:0] field);
        yplus=(field<<W) & ~{A{ROW}};
    endfunction
    function automatic [F-1:0] yminus(input [F-1:0] field);
        yminus=(field & ~{A{ROW}})>>W;
    endfunction

    // Each level retains four fields (charge then 00, 01, 10) with
    // timeouts 4, 8, 16 and infinity. The last uses only age zero.
    reg [4*4*N-1:0] bank0;
    reg [4*8*N-1:0] bank1;
    reg [4*16*N-1:0] bank2;
    reg [4*N-1:0] bank3;
    assign occupied=(|bank0[0+:4*N]) | (|bank1[0+:8*N]) |
                    (|bank2[0+:16*N]) | (|bank3[0+:N]);
    wire [F-1:0] old [0:3];
    wire [F-1:0] prior [0:3];
    wire [F-1:0] aged [0:3];
    wire [F-1:0] updated [0:3];
    wire [N-1:0] present [0:3];
    wire [N-1:0] charge=any_age(old[0]);
    wire [N-1:0] drift_parity=((charge & WEST & ~FIRST)>>1)
                              ^ ((charge & EAST & ~LAST)<<1)
                              ^ (charge & SEAMS & ~blocked);
    wire [F-1:0] oldest=(level==0) ? {{12*N{1'b0}},{N{1'b1}},{3*N{1'b0}}} :
                       (level==1) ? {{8*N{1'b0}},{N{1'b1}},{7*N{1'b0}}} :
                                    {{N{1'b1}},{15*N{1'b0}}};
    for (genvar j=0;j<4;j=j+1) begin: fields
        assign old[j] = level==0 ? {{12*N{1'b0}},bank0[4*N*j+:4*N]} :
                        level==1 ? {{8*N{1'b0}},bank1[8*N*j+:8*N]} :
                        level==2 ? bank2[F*j+:F] :
                                   {{15*N{1'b0}},bank3[N*j+:N]};
        always @(posedge clk) begin
            if (rst) begin
                bank0[4*N*j+:4*N] <= 0;
                bank1[8*N*j+:8*N] <= 0;
                bank2[F*j+:F] <= 0;
                bank3[N*j+:N] <= 0;
            end else if (en && busy) begin
                case (level)
                    0: bank0[4*N*j+:4*N] <= updated[j][0+:4*N];
                    1: bank1[8*N*j+:8*N] <= updated[j][0+:8*N];
                    2: bank2[F*j+:F] <= updated[j];
                    3: bank3[N*j+:N] <= updated[j][0+:N];
                endcase
            end
        end
        // A split destroys its seam messages before the outward drift.
        // Messages fan out at the middle cuts. Charges always move once.
        wire [N-1:0] keep=j==0 ? SEAMS : (SEAMS|COPY);
        wire [F-1:0] shifted=xminus(old[j] & {A{WEST}}) |
                             xplus(old[j] & {A{EAST}}) | (old[j] & {A{keep}});
        wire [N-1:0] allowed=(j==0 ? drift_parity : {N{1'b1}}) & ~blocked;
        assign prior[j]=drift ? (youngest(shifted) & {A{allowed}}) :
                                (old[j] & ~{A{blocked}});
        assign present[j]=any_age(prior[j]);
        // In extra moves, timed charges hold their age, but the oldest
        // messages expire without reproducing.
        wire [F-1:0] alive=prior[j] & ~oldest;
        assign aged[j]=!timed ? prior[j] :
                       extra ? (j==0 ? prior[j] : alive) : (alive<<N);
    end

    // Select attraction by age, breaking ties toward decreasing x. Untimed
    // levels use the same tie rule since all their ages equal zero.
    wire [F-1:0] pulls_left=xplus(prior[1]|prior[2]);
    wire [F-1:0] pulls_down=yplus(prior[1]|prior[3]);
    wire [N-1:0] left=any_age(youngest(pulls_left|pulls_down) & pulls_left);
    wire [N-1:0] down=any_age(pulls_down) & ~left;
    wire [F-1:0] from_right=xminus(aged[0] & {A{left}});
    wire [F-1:0] from_above=yminus(aged[0] & {A{down}});
    wire [F-1:0] stay=aged[0] & ~{A{left|down}};
    wire [N-1:0] enter=extra ? 0 : incoming & ~blocked;
    wire [N-1:0] odd=any_age(from_right)^any_age(from_above)^any_age(stay)^enter;
    wire [F-1:0] choices=from_right|from_above|stay|{{15*N{1'b0}},enter};
    assign updated[0]=youngest(choices) & {A{odd & ~blocked}};
    wire [N-1:0] up=any_age(prior[0]&oldest);

    // The oriented message votes use the pre-age occupancy. Channel 00
    // can also sustain the other two channels.
    wire [F-1:0] sources=extra ? updated[0] : (aged[0]|updated[0]);
    wire [N-1:0] coupling;
    for (genvar c=1;c<=3;c=c+1) begin: messages
        wire [N-1:0] h=c==3 ? ((present[c]>>1)&~LAST) : ((present[c]<<1)&~FIRST);
        wire [N-1:0] v=c==2 ? present[c]>>W : present[c]<<W;
        if (c==1) assign coupling=present[1] & (h|v);
        wire [F-1:0] send=(c==3 ? xminus(aged[c]) : xplus(aged[c])) |
                          (c==2 ? yminus(aged[c]) : yplus(aged[c]));
        wire [F-1:0] retain=aged[c] & {A{h|v|coupling}};
        assign updated[c]=youngest(sources | retain | (extra ? {F{1'b0}} : send))
                          & ~{A{blocked}};
    end

    // Old seam charges, arriving promotions and charges drifting to the
    // same sink cancel in pairs. The two external lips never join.
    wire [N-1:0] absorb=blocked & (charge ^ odd ^ (extra ? 0 : incoming)
                                       ^ (drift ? drift_parity : 0));
    wire [PATCHES:0] exits;
    assign exits[0]=drift && (^(charge & FIRST));
    assign exits[PATCHES]=drift && (^(charge & LAST));
    for (genvar k=1;k<PATCHES;k=k+1)
        assign exits[k]=^(absorb & column(k*D));
    wire [S-1:0] change;
    for (genvar b=0;b<S;b=b+1) begin: signs
        wire [PATCHES:0] terms;
        for (genvar k=0;k<=PATCHES;k=k+1)
            assign terms[k]=exits[k] & exit_mask[k*S+b];
        assign change[b]=^terms;
    end

    // Only the normal pass ages and promotes. Its promotion waits while
    // the two extra passes run, then feeds the next level at this same t.
    always @(posedge clk) begin
        if (rst) begin
            tick<=0; phase<=0; level<=0; substep<=0;
            busy<=0; out_valid<=0; delta<=0; incoming<=0;
        end else if (en) begin
            out_valid<=0;
            if (!busy) begin
                if (in_valid) begin
                    incoming<=arrivals;
                    delta<=0;
                    busy<=1;
                end
            end else begin
                delta<=delta ^ change;
                if (substep==0) incoming<=up;
                if (substep==2) begin
                    substep<=0;
                    level<=level+1'b1;
                    if (level==3) begin
                        busy<=0;
                        out_valid<=1;
                        if (tick<NT-1) tick<=tick+1'b1;
                        phase<=phase==9 ? 0 : phase+1'b1;
                    end
                end else substep<=substep+1'b1;
            end
        end
    end
endmodule
