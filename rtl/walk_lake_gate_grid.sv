// Six physical gate layers per accepted walking comparison.
// gates[5*((layer*28+panel)*N + y*(D+1) + x/2) +: 5] addresses
// doubled coordinates 0<=x,y<2*D+2 with x%2==y%2 in a fixed panel.
// 0 absent, 1 occupied idle, 2 R, 3 RX, 4 M, 5 MX.
// 6..9 CX control, 10..13 CX target. The low offset within each
// group of four points to the partner in order NW, NE, SW, SE.
// Both ends carry the direction, including across a physical wrap.
module walk_lake_gate_grid #(
    parameter integer D=7, PORT_D4=0,
    localparam integer P=D+1,A=2*P,G=$clog2(A),N=A*P,B=5*N,F=6*B
) (
    input wire [G-1:0] phase,
    input wire [27:0] live,zz,xx,init_x,init_z,read_x,read_z,
    input wire opening,split,
    output wire [28*F-1:0] gates,
    output wire conflict
);
    // Work in incoming coordinates of the entire CSS rectangle.
    // Single=0, left/right halves of ZZ=1,2 and top/bottom of XX=3,4.
    // D is odd, so A is a multiple of four. Each incoming patch and
    // its outgoing lattice fit one panel before the common translation.
    function automatic integer old_check(
        input integer x,y,w,h
    );
        integer is_x;
        begin
            is_x=((x+y)&2)!=0;
            old_check=x>=0 && y>=0 && x<=w && y<=h && !(x&1) && !(y&1) &&
                      ((x!=0 && x!=w) || is_x) && ((y!=0 && y!=h) || !is_x);
        end
    endfunction
    function automatic integer data_site(input integer x,y,w,h);
        data_site=x>0 && y>0 && x<w && y<h && (x&1) && (y&1);
    endfunction
    function automatic integer available(input integer x,y,w,h,s,late);
        available=data_site(x,y,w,h) || old_check(x,y,w,h) ||
                  (late && data_site(x-1,y-s,w,h));
    endfunction

    // Compile constant templates from the two alternating extraction
    // stencils. There is no runtime gate-list memory or host template.
    function automatic [F-1:0] panel_template(input integer mode,odd);
        integer x,y,w,h,i,j,k,s,q,b,op,dx,dy,ox,oy,center,is_x;
        integer old,incoming,outgoing,nx,ny;
        begin
            panel_template=0;
            w=2*D+((mode==1 || mode==2) ? A : 0);
            h=2*D+((mode==3 || mode==4) ? A : 0);
            s=1-2*odd;
            for(j=0;j<A;j=j+1) for(i=0;i<P;i=i+1) begin
                x=2*i+(j&1)+(mode==2 ? A : 0);
                y=j+(mode==4 ? A : 0);
                q=5*(j*P+i);
                old=old_check(x,y,w,h);
                incoming=data_site(x,y,w,h);
                outgoing=data_site(x-1,y-s,w,h);
                if(old || incoming || outgoing) begin
                    // Departing old checks retain their basis. Departing
                    // data are measured on the translated checkerboard.
                    b=((x+y)&2)!=0;
                    if(!old) b=x==w && y!=0;
                    panel_template[q+:5]=incoming ? 1 : 2+b;
                    b=incoming ? (((x-1+y-s)&2)!=0) : (((x+y)&2)!=0);
                    panel_template[5*B+q+:5]=outgoing ? 1 : 4+b;
                    for(k=1;k<=4;k=k+1) begin
                        // Layers 1,2 use input centers. Layers 3,4
                        // use translated centers. The X orientation
                        // reverses the two middle directions.
                        ox=k>=3; oy=ox*s;
                        center=((x-ox)&1)==0;
                        dx=k==2 ? -1 : 1;
                        dy=k==3 ? -s : s;
                        is_x=((x-ox+y-oy-(center ? 0 : dx+dy))&2)!=0;
                        if((!center) ^ (is_x && (k==2 || k==3))) begin
                            dx=-dx; dy=-dy;
                        end
                        nx=x+dx; ny=y+dy;
                        op=1;
                        if((k>=3 || incoming || old) && available(nx,ny,w,h,s,k>=3))
                            op=(center==is_x ? 6 : 10)+(dx>0)+2*(dy>0);
                        panel_template[k*B+q+:5]=op;
                    end
                end
            end
        end
    endfunction

    // Replace an occupied idle at the opening/closing edge. Split acts
    // on outgoing data, which may already be in the other half.
    function automatic [B-1:0] edge_delta(input integer mode,odd,measure,basis);
        integer x,y,i,j,w,h;
        begin
            edge_delta=0;
            w=2*D+((mode==1 || mode==2) ? A : 0);
            h=2*D+((mode==3 || mode==4) ? A : 0);
            for(j=0;j<A;j=j+1) for(i=0;i<P;i=i+1) begin
                x=2*i+(j&1)+(mode==2 ? A : 0)-measure;
                y=j+(mode==4 ? A : 0)-measure*(1-2*odd);
                if(data_site(x,y,w,h) && (mode==0 ||
                    ((mode==1 || mode==2) && x==2*D+1) ||
                    ((mode==3 || mode==4) && y==2*D+1)))
                    edge_delta[5*(j*P+i)+:5]=(2+2*measure+basis)^1;
            end
        end
    endfunction

    wire [27:0] second_z,second_x;
    wire [F-1:0] tile[0:27];
    wire [F-1:0] base[0:4];
    wire [B-1:0] edge_init[1:4],edge_read[1:4];
    localparam [B-1:0] PREP_X=edge_delta(0,0,0,1),PREP_Z=edge_delta(0,0,0,0);
    localparam [B-1:0] END_X0=edge_delta(0,0,1,1),END_X1=edge_delta(0,1,1,1);
    localparam [B-1:0] END_Z0=edge_delta(0,0,1,0),END_Z1=edge_delta(0,1,1,0);
    generate
        for(genvar m=0;m<5;m=m+1) begin: templates
            localparam [F-1:0] SE=panel_template(m,0),NE=panel_template(m,1);
            assign base[m]=phase[0] ? NE : SE;
            if(m!=0) begin: bridge
                localparam [B-1:0] R=edge_delta(m,0,0,m<=2);
                localparam [B-1:0] M0=edge_delta(m,0,1,m<=2),M1=edge_delta(m,1,1,m<=2);
                assign edge_init[m]=opening ? R : 0;
                assign edge_read[m]=split ? (phase[0] ? M1 : M0) : 0;
            end
        end
        for(genvar i=0;i<28;i=i+1) begin: panels
            localparam integer WEST=i/7*7+(i+6)%7;
            assign second_z[i]=zz[WEST];
            // In the experimental W5/D4 grid, D[j] sees W[j+1].
            // This is a fixed wiring permutation before physical placement.
            if(i<7) assign second_x[i]=0;
            else if(PORT_D4 && i>=14 && i<21) assign second_x[i]=xx[7+(i+1)%7];
            else assign second_x[i]=xx[i-7];
            wire [B-1:0] reset_bits=init_x[i] ? PREP_X : init_z[i] ? PREP_Z : 0;
            wire [B-1:0] read_bits=read_x[i] ? (phase[0] ? END_X1 : END_X0) :
                                   read_z[i] ? (phase[0] ? END_Z1 : END_Z0) : 0;
            wire [F-1:0] single=base[0] ^ {read_bits,{(4*B){1'b0}},reset_bits};
            wire [F-1:0] merged[1:4];
            for(genvar k=1;k<5;k=k+1) begin: selection
                assign merged[k]=base[k] ^ {edge_read[k],{(4*B){1'b0}},edge_init[k]};
            end
            assign tile[i]=!live[i] ? 0 : zz[i] ? merged[1] : second_z[i] ? merged[2] :
                             xx[i] ? merged[3] : second_x[i] ? merged[4] : single;
        end
    endgenerate
    wire [27:0] joined=zz|xx|second_z|second_x;
    wire [27:0] edges=init_x|init_z|read_x|read_z;
    assign conflict=phase>=A || |xx[27:21] || |((edges|joined)&~live) ||
        |(edges&joined) || |(init_x&init_z) || |(read_x&read_z) ||
        |(zz&second_z) || |(xx&second_x) || |((zz|second_z)&(xx|second_x)) ||
        ((opening || split) && !(|joined));

    // Translate all panels together, one vector shift per packed row.
    // Modulo wrap along each seven-panel ring. On an odd phase a site at
    // the bottom edge of a vertical bridge moves into the next panel row.
    localparam integer R=5*P;
    wire [G:0] half_x={1'b0,phase}>>1;
    wire [G:0] half_y=({1'b0,phase}+1'b1)>>1;
    // Collect seven panels per ring before driving the full lab bus.
    // Wiring each panel directly to a slice of gates forces event-driven
    // simulators to propagate the whole 107,520-bit vector on each change.
    wire [28*B-1:0] layer_bus[0:5];
    assign gates={layer_bus[5],layer_bus[4],layer_bus[3],
                  layer_bus[2],layer_bus[1],layer_bus[0]};
    generate for(genvar l=0;l<6;l=l+1) begin: layers
        wire [7*B-1:0] ring[0:3];
        wire [B-1:0] selected[0:27];
        assign layer_bus[l]={ring[3],ring[2],ring[1],ring[0]};
        wire [B-1:0] aligned[0:27];
        for(genvar r=0;r<28;r=r+7) begin: lanes
            assign ring[r/7]={selected[r+6],selected[r+5],selected[r+4],
                              selected[r+3],selected[r+2],selected[r+1],selected[r]};
            for(genvar j=0;j<A;j=j+1) begin: stripe
                wire [7*R-1:0] line,moved;
                for(genvar i=0;i<7;i=i+1) begin: panel
                    assign line[i*R+:R]=tile[r+i][l*B+j*R+:R];
                    assign aligned[r+i][j*R+:R]=moved[i*R+:R];
                end
                wire [G+3:0] shift=(j%2 ? half_y : half_x)*5;
                assign moved=(line<<shift) | (line>>(7*R-shift));
            end
        end
        for(genvar i=0;i<28;i=i+1) begin: placement
            wire [R-1:0] north;
            if(i<7) assign north=0;
            else if(PORT_D4 && i>=14 && i<21) assign north=aligned[7+(i+1)%7][B-R+:R];
            else assign north=aligned[i-7][B-R+:R];
            assign selected[i]=phase[0] ? {aligned[i][0+:B-R],north} : aligned[i];
        end
    end endgenerate
endmodule
