// Place a virtual walk_lake_expand bus on the six continuously moving
// lanes F[NF], W[NF], W', D', D[ND], V[ND] in that order. The input has
// already taken the vertical gait, including XX edges crossing a row.
// Site words keep their compass directions. The two exiting bits select
// the physical CX links from loop column A-1 to main column A.
//
// The caller validates seam adjacency, loop ownership and switch timing.
// Each main displacement is in doubled coordinates, with F/W low.
// All rows (including the two loops) share the virtual pitch phase.
module walk_lake_turnout_grid #(
    parameter integer D=7,NF=8,ND=9,
    localparam integer P=D+1,A=2*P,G=$clog2(A),R=5*P,B=A*R,
    localparam integer TOTAL=2*NF+2*ND+2
)(
    input wire [31:0] position,
    input wire [2:0] bank,
    input wire [G-1:0] phase,
    input wire [1:0] on_loop,exiting,
    input wire st_valid,
    input wire [1:0] st_kind,
    input wire [4:0] st_addr,
    input wire [G-1:0] st_tick,
    input wire [6*28*B-1:0] walking,
    output wire [6*TOTAL*B-1:0] gates
);
    // A patch starting at x=phase occupies a suffix of its panel and
    // a prefix of the next. For odd phase, the first valid even x is
    // phase+1, whereas the first valid odd x is phase itself.
    wire [R-1:0] even_suffix={R{1'b1}} << (5*((phase+1)/2));
    wire [R-1:0] odd_suffix={R{1'b1}} << (5*(phase/2));
    wire [B-1:0] suffix={P{odd_suffix,even_suffix}};

    // The D0 MY appliance stays at its cut for one pitch. During this
    // interval D6 is reserved and empty (checked by walk_lake_motion).
    // Its portion of the stationary image belongs immediately west of
    // D0, over the spare panels. All other installed appliances span
    // adjacent physical slots. Recover the virtual bank at the MY cut.
    wire [2:0] cut_bank=phase>=st_tick ? bank : (bank==0 ? 6 : bank-1);
    wire read_d0=st_valid && st_kind==2 && st_addr==14+cut_bank;

    wire [TOTAL*B-1:0] frame[0:5];
    assign gates={frame[5],frame[4],frame[3],frame[2],frame[1],frame[0]};
    for(genvar l=0;l<6;l=l+1) begin: layer
        for(genvar r=0;r<4;r=r+1) begin: lane
            localparam integer N=r<2 ? NF : ND;
            localparam integer BASE=r<2 ? r*NF : 2*NF+2+(r-2)*ND;
            wire [7*B-1:0] ring=walking[(l*28+7*r)*B+:7*B];
            wire [14*B-1:0] doubled={ring,ring};
            wire [7*B-1:0] aligned=doubled[bank*B+:7*B];

            // Split at the moving slot boundaries. Only panel offsets
            // are permuted below. No site within a panel changes index.
            wire [B-1:0] rear[0:6],front[0:6];
            for(genvar j=0;j<7;j=j+1) begin: slot
                assign rear[j]=aligned[j*B+:B]&suffix;
                assign front[j]=aligned[((j+1)%7)*B+:B]&~suffix;
            end
            if(r==1 || r==2) begin: loop_panel
                assign frame[l][(2*NF+r-1)*B+:B]=!on_loop[r-1] ? 0 :
                    rear[5] | (exiting[r-1] ? {B{1'b0}} : front[5]);
            end

            wire [B-1:0] low[0:N-1],high[0:N-1];
            wire [N*B-1:0] main;
            for(genvar i=0;i<N;i=i+1) begin: panel
                // W5,W6 abut W0 across the wrap. The D6 exception
                // keeps a standalone MY at D0 stationary throughout.
                localparam integer J=(r==1 && i>=5) ?
                    (i>=N-2 ? i-(N-7) : -1) : i;
                if(r==2 && N>7 && (i==6 || i==N-1)) begin: reader
                    wire selected=(i==N-1)==read_d0;
                    assign low[i]=selected ? rear[6] : 0;
                    assign high[i]=selected ? front[6] : 0;
                end else if(J<0 || J>=7) begin: spare
                    assign low[i]=0;
                    assign high[i]=0;
                end else if((r==1 || r==2) && J==5) begin: exit_panel
                    assign low[i]=on_loop[r-1] ? 0 : rear[5];
                    assign high[i]=(!on_loop[r-1] || exiting[r-1]) ? front[5] : 0;
                end else begin: regular
                    assign low[i]=rear[J];
                    assign high[i]=front[J];
                end
                assign main[i*B+:B]=low[i] | high[(i+N-1)%N];
            end

            wire [15:0] displacement=position[(r/2)*16+:16];
            wire [2*N*B-1:0] extended={main,main};
            assign frame[l][BASE*B+:N*B]=extended[(N-displacement/A)*B+:N*B];
        end
    end
endmodule
