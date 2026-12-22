// Combinational extraction for four physical strips. Control masks use seven
// logical slots per row. Position is a displacement in doubled x coordinates,
// F in the low X bits. A parked row still extracts all its checks.
// Banks are bit masks of physical panel numbers on each adjacent pair of rows.
// Every XX must sit on an installed bank for the entire joined interval.
//
// Output uses the gate_grid 5-bit site codes and the station_gates extension.
// At layer k, physical panel a (all F, then W, D, V), local (x,y), read at
// bit 5*((k*(NF+NW+ND+NV)+a)*2*(D+1)^2+y*(D+1)+x/2). Invalid requests
// suppress all issue. The sequential caller qualifies issue with step.
module walk_lake_strip_grid #(
    parameter integer D=7, NF=8, NW=7, ND=9, NV=10,
    parameter integer FW=2, WD=40, DV=7,
    parameter ROM="build/walk_lake_station.hex",
    parameter integer X=16,
    localparam integer P=D+1,A=2*P,G=$clog2(A),R=5*P,B=A*R,F=6*B,
    localparam integer TOTAL=NF+NW+ND+NV
)(
    input wire [4*X-1:0] position,
    input wire [3:0] walk,
    input wire [27:0] live,zz,xx,init_x,init_z,read_x,read_z,
    input wire opening,split,
    input wire st_valid,
    input wire [1:0] st_kind,st_row,
    input wire [X-1:0] st_x,
    input wire [G-1:0] st_tick,
    output wire [TOTAL*F-1:0] gates,
    output wire conflict
);
    // Compile-time templates, in coordinates of the whole rectangle.
    // mode 0 single, 1/2 west/east halves of ZZ, 3/4 north/south of XX.
    // gait 0 SE, 1 NE, 2 parked. Shapes and stencils follow walk_circuit.
    function automatic integer check_site(input integer x,y,w,h);
        integer is_x;
        begin
            is_x=((x+y)&2)!=0;
            check_site=x>=0 && y>=0 && x<=w && y<=h && !(x&1) && !(y&1) &&
                      ((x!=0 && x!=w) || is_x) && ((y!=0 && y!=h) || !is_x);
        end
    endfunction
    function automatic integer data_site(input integer x,y,w,h);
        data_site=x>0 && y>0 && x<w && y<h && (x&1) && (y&1);
    endfunction
    function automatic [F-1:0] rectangle(input integer mode,gait);
        integer x,y,w,h,i,j,k,s,q,b,op,dx,dy,ox,oy,center,is_x;
        integer old,incoming,outgoing,nx,ny,move;
        begin
            rectangle=0;
            w=2*D+((mode==1 || mode==2) ? A : 0);
            h=2*D+(mode>=3 ? A : 0);
            move=gait!=2;
            s=gait==1 ? -1 : 1;
            for(j=0;j<A;j=j+1) for(i=0;i<P;i=i+1) begin
                x=2*i+(j&1)+(mode==2 ? A : 0);
                y=j+(mode==4 ? A : 0);
                q=5*(j*P+i);
                old=check_site(x,y,w,h);
                incoming=data_site(x,y,w,h);
                outgoing=data_site(x-move,y-move*s,w,h);
                if(old || incoming || outgoing) begin
                    b=old ? (((x+y)&2)!=0) : (x==w && y!=0);
                    rectangle[q+:5]=incoming ? 1 : 2+b;
                    b=((x+y-(incoming ? move*(1+s) : 0))&2)!=0;
                    rectangle[5*B+q+:5]=outgoing ? 1 : 4+b;
                    for(k=1;k<=4;k=k+1) begin
                        // A parked round always uses the old centers and
                        // its fourth layer points back to the northwest.
                        ox=move && k>=3; oy=ox*s;
                        center=((x-ox)&1)==0;
                        dx=(k==2 || (k==4 && !move)) ? -1 : 1;
                        dy=(k==3 || (k==4 && !move)) ? -s : s;
                        is_x=((x-ox+y-oy-(center ? 0 : dx+dy))&2)!=0;
                        if((!center) ^ (is_x && (k==2 || k==3))) begin
                            dx=-dx; dy=-dy;
                        end
                        nx=x+dx; ny=y+dy;
                        op=1;
                        if((k>=3 || incoming || old) &&
                           (data_site(nx,ny,w,h) || check_site(nx,ny,w,h) ||
                            (k>=3 && data_site(nx-move,ny-move*s,w,h))))
                            op=(center==is_x ? 6 : 10)+(dx>0)+2*(dy>0);
                        rectangle[k*B+q+:5]=op;
                    end
                end
            end
        end
    endfunction

    // On the opening and closing edges replace a reserved data idle
    // with a preparation or read. The closing edge follows the outgoing
    // lattice even when a bridge has crossed into its second half.
    function automatic [B-1:0] delta(input integer mode,gait,measure,basis);
        integer x,y,i,j,w,h,advance;
        begin
            delta=0;
            w=2*D+((mode==1 || mode==2) ? A : 0);
            h=2*D+(mode>=3 ? A : 0);
            advance=measure && gait!=2;
            for(j=0;j<A;j=j+1) for(i=0;i<P;i=i+1) begin
                x=2*i+(j&1)+(mode==2 ? A : 0)-advance;
                y=j+(mode==4 ? A : 0)-advance*(gait==1 ? -1 : 1);
                if(data_site(x,y,w,h) && (mode==0 ||
                    ((mode==1 || mode==2) && x==2*D+1) ||
                    (mode>=3 && y==2*D+1)))
                    delta[5*(j*P+i)+:5]=(2+2*measure+basis)^1;
            end
        end
    endfunction
    function automatic [B-1:0] occupied(input [B-1:0] words);
        occupied=(words|(words>>1)|(words>>2)|(words>>3)|(words>>4))
                 & {(B/5){5'b00001}};
    endfunction

    // One stationary instrument at a time, addressed in laboratory
    // coordinates. Split it once across the two possible destination panels.
    wire [F-1:0] raw,left,right;
    wire bad_time;
    walk_lake_station_gates #(.D(D),.ROM(ROM)) instrument(
        .valid(st_valid),.kind(st_kind),.tick(st_tick),.gates(raw),.fault(bad_time)
    );
    wire [$clog2(R)-1:0] station_shift=5*((st_x%A)>>1);
    wire [X-1:0] origin=st_x/A;
    for(genvar y=0;y<6*A;y=y+1) begin: instrument_line
        assign {right[y*R+:R],left[y*R+:R]}={{R{1'b0}},raw[y*R+:R]} << station_shift;
    end

    wire [27:0] second_z;
    wire [27:0] second_x={xx[20:0],7'b0};
    wire [27:0] joined=zz|xx|second_z|second_x;
    wire [27:0] edges=init_x|init_z|read_x|read_z;
    wire [3:0] row_bad;
    wire [20:0] bridge_bad;
    wire [6*TOTAL-1:0] collision;
    wire [TOTAL*F-1:0] placed;
    localparam [B-1:0] PREP_X=delta(0,0,0,1),PREP_Z=delta(0,0,0,0);
    localparam [B-1:0] MX0=delta(0,0,1,1),MX1=delta(0,1,1,1),MX2=delta(0,2,1,1);
    localparam [B-1:0] MZ0=delta(0,0,1,0),MZ1=delta(0,1,1,0),MZ2=delta(0,2,1,0);
    wire [F-1:0] se[0:4],ne[0:4],park[0:4];
    for(genvar m=0;m<5;m=m+1) begin: templates
        localparam [F-1:0] STATIC=rectangle(m,2);
        localparam [B-1:0] PREP=delta(m,2,0,m<=2),END2=delta(m,2,1,m<=2);
        wire [B-1:0] reset_bits=(m!=0 && opening) ? PREP : 0;
        assign park[m]=STATIC ^ {(m!=0 && split) ? END2 : {B{1'b0}},{(4*B){1'b0}},reset_bits};
        if(m<3) begin: moving
            localparam [F-1:0] SE=rectangle(m,0),NE=rectangle(m,1);
            localparam [B-1:0] END0=delta(m,0,1,m<=2),END1=delta(m,1,1,m<=2);
            assign se[m]=SE ^ {(m!=0 && split) ? END0 : {B{1'b0}},{(4*B){1'b0}},reset_bits};
            assign ne[m]=NE ^ {(m!=0 && split) ? END1 : {B{1'b0}},{(4*B){1'b0}},reset_bits};
        end
    end

    for(genvar r=0;r<4;r=r+1) begin: strip
        localparam integer N=r==0 ? NF : r==1 ? NW : r==2 ? ND : NV;
        localparam integer START=r==0 ? 0 : r==1 ? NF : r==2 ? NF+NW : NF+NW+ND;
        wire [X-1:0] x=position[r*X+:X];
        wire odd=x[0];
        wire station_here=st_valid && st_row==r;
        // Only W uses the 6 -> 0 adjacency. Give W0 offset 7 mod NW,
        // keeping the vacancy between W0 and W1 when NW exceeds seven.
        localparam integer GAP_HEAD=7*r+(r==1 ? 0 : 6);
        assign row_bad[r]=N<7 || x>=N*A || (!walk[r] && odd)
                        || (station_here && (st_x>=N*A || st_x[0]))
                        || (N!=7 && zz[GAP_HEAD]);
        wire [F-1:0] tile[0:6],shape[0:2];
        for(genvar m=0;m<3;m=m+1) begin: select_shape
            assign shape[m]=!walk[r] ? park[m] : odd ? ne[m] : se[m];
        end
        for(genvar j=0;j<7;j=j+1) begin: slot
            localparam integer I=7*r+j;
            assign second_z[I]=zz[7*r+(j+6)%7];
            wire [B-1:0] prep=init_x[I] ? PREP_X : init_z[I] ? PREP_Z : 0;
            wire [B-1:0] read_bits=read_x[I] ? (!walk[r] ? MX2 : odd ? MX1 : MX0) :
                                   read_z[I] ? (!walk[r] ? MZ2 : odd ? MZ1 : MZ0) : 0;
            wire [F-1:0] single=shape[0] ^ {read_bits,{(4*B){1'b0}},prep};
            assign tile[j]=!live[I] ? 0 : zz[I] ? shape[1] : second_z[I] ? shape[2] :
                           xx[I] ? park[3] : second_x[I] ? park[4] : single;
            if(r<3) begin: bridge
                localparam integer SOUTH=r==0 ? NW : r==1 ? ND : NV;
                localparam integer BANKS=r==0 ? FW : r==1 ? WD : DV;
                localparam integer TOP_COL=(r==1 && j==0) ? 7 : j;
                localparam integer BOTTOM_COL=(r==0 && j==0) ? 7 : j;
                wire [X:0] a=x+TOP_COL*A;
                wire [X:0] b=position[(r+1)*X+:X]+BOTTOM_COL*A;
                wire [X:0] upper=a>=N*A ? a-N*A : a;
                wire [X:0] lower=b>=SOUTH*A ? b-SOUTH*A : b;
                assign bridge_bad[I]=xx[I] && (walk[r] || walk[r+1] ||
                    upper!=lower || upper%A!=0 || !((BANKS>>(upper/A))&1));
            end
        end

        // An odd walking step places local y at y+1. Only a vertical
        // rectangle would need to carry y=A-1 to the next row, and all
        // vertical rectangles are parked. Extra physical panels are vacant
        // in tape coordinates, then undergo the same laboratory rotation.
        for(genvar k=0;k<6;k=k+1) begin: layer
            wire [B-1:0] aligned[0:N-1];
            for(genvar y=0;y<A;y=y+1) begin: stripe
                wire [N*R-1:0] line,moved;
                wire [$clog2(N*R)-1:0] shift=5*((x+(y%2))>>1);
                assign moved=(line<<shift)|(line>>(N*R-shift));
                for(genvar j=0;j<N;j=j+1) begin: panel
                    if(r==1 && j==7) assign line[j*R+:R]=tile[0][k*B+y*R+:R];
                    else if(j<7 && !(r==1 && N>7 && j==0))
                        assign line[j*R+:R]=tile[j][k*B+y*R+:R];
                    else assign line[j*R+:R]=0;
                    assign aligned[j][y*R+:R]=moved[j*R+:R];
                end
            end
            wire [N*B-1:0] row_commands;
            for(genvar j=0;j<N;j=j+1) begin: physical
                wire [B-1:0] css=odd ? {aligned[j][0+:B-R],{R{1'b0}}} : aligned[j];
                wire [B-1:0] local_gates=station_here && origin==j ? left[k*B+:B] :
                    station_here && origin==(j+N-1)%N ? right[k*B+:B] : 0;
                assign collision[k*TOTAL+START+j]=|(occupied(css)&occupied(local_gates));
                assign row_commands[j*B+:B]=css|local_gates;
            end
            assign placed[(k*TOTAL+START)*B+:N*B]=row_commands;
        end
    end
    assign conflict=bad_time || |collision || |row_bad || |bridge_bad || |xx[27:21] ||
        |((edges|joined)&~live) || |(edges&joined) || |(init_x&init_z) || |(read_x&read_z) ||
        |(zz&second_z) || |(xx&second_x) || |((zz|second_z)&(xx|second_x)) ||
        ((opening || split) && !(|joined));
    assign gates=conflict ? 0 : placed;
endmodule
