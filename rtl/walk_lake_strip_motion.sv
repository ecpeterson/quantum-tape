// Position of the four physical apertures. Each layer is already chosen
// by local feedback. A non-issuing kind 3 reserves the next XX layer.
// No table of future phases, lap numbers or target offsets is loaded.
module walk_lake_strip_track #(
    parameter integer D=7,NF=8,NW=7,ND=9,NV=10,SLOT=328,
    localparam integer P=2*D+2,G=$clog2(P),
    localparam integer LONGEST=(NF>NW ? NF : NW)>(ND>NV ? ND : NV) ?
        (NF>NW ? NF : NW) : (ND>NV ? ND : NV),
    localparam integer ALIGN_ROWS=LONGEST*P
)(
    input wire clk,rst,step,
    input wire [G:0] delta,
    input wire [102:0] layer,
    output wire [148:0] trajectory
);
    function automatic integer length(input integer r);
        case(r)
            0:length=NF*P; 1:length=NW*P; 2:length=ND*P; default:length=NV*P;
        endcase
    endfunction
    reg [63:0] position,travel;
    reg [15:0] left;
    reg [3:0] selected;
    reg invalid;
    assign trajectory={invalid,selected,left,travel,position};
    wire align_request=layer[102:100]==3'b011;
    wire issue=layer[102];
    wire [3:0] count=layer[99:96];
    wire [95:0] ops=layer[95:0];
    integer i,a,fw,wd,low,high,shift,j;
    reg bad;
    reg [3:0] enable;
    reg [63:0] distance;
    integer offset[0:3];
    // In the installed language F-W uses a single column. W-D uses W5.
    // The concurrent D-V contacts occupy one column or two neighbours.
    // If D3 or D4 coincides with W5, use bank 3 and shift D by -2.
    always @* begin
        bad=0; fw=-1; wd=-1; low=7; high=-1; a=0; enable=0; shift=0;
        for(i=0;i<4;i=i+1) offset[i]=0;
        if(align_request || layer[102:100]==3'b101)
            for(i=0;i<8;i=i+1) if(i<count && ops[12*i+10]) begin
                a=ops[12*i+:5];
                if(a>=21 || ops[12*i+5+:5]!=a+7) bad=1;
                else if(a<7) begin
                    if(fw!=-1) bad=1;
                    fw=a;
                end else if(a<14) begin
                    if(a!=12 || wd!=-1) bad=1;
                    wd=a%7;
                end else begin
                    if(a%7<low) low=a%7;
                    if(a%7>high) high=a%7;
                end
            end
        if(fw!=-1) begin
            enable[1:0]=3; offset[0]=1-fw; // W0 follows W6 so spare panels occupy the unused W0-W1 gap.
            offset[1]=fw==0 ? -6 : 1-fw;
        end
        if(wd!=-1) begin
            if(fw!=-1) bad=1;
            enable[2:1]=3;
            shift=high>2 ? -2 : 0;
            offset[1]=shift; offset[2]=shift;
        end else shift=-low;
        if(high!=-1) begin
            if(low+shift<0 || high+shift>2) bad=1;
            enable[3:2]=3;
            offset[2]=shift; offset[3]=shift;
        end
        for(j=0;j<4;j=j+1)
            distance[16*j+:16]=enable[j] ?
                (2*length(j)+P*offset[j]-position[16*j+:16])%length(j) : 0;
    end
    integer k;
    always @(posedge clk) begin
        if(rst) begin
            position<=0; left<=0; selected<=0; travel<=0;
            invalid<=NF<7 || NW<7 || ND<7 || NV<7 || ALIGN_ROWS>1023;
        end else if(align_request) begin
            if(step || left!=0 || bad || !enable || count>8) invalid<=1;
            else begin
                selected<=enable; left<=ALIGN_ROWS+SLOT; travel<=distance;
            end
        end else if(issue) begin
            // Fail closed on a missing reservation, wrong row or missed arrival.
            if(step || bad || selected!=enable || |distance ||
               (enable!=0 ? left!=SLOT : left!=0)) invalid<=1;
        end else if(step) begin
            if(left!=0) begin
                if(delta>left) invalid<=1;
                left<=left-delta;
                if(delta==left) selected<=0;
            end
            for(k=0;k<4;k=k+1) begin
                if(!selected[k] || travel[16*k+:16]!=0)
                    position[16*k+:16]<=(position[16*k+:16]+delta)%length(k);
                if(travel[16*k+:16]!=0) begin
                    if(delta>travel[16*k+:16]) invalid<=1;
                    travel[16*k+:16]<=travel[16*k+:16]-delta;
                end
            end
        end
    end
endmodule

module walk_lake_strip_motion #(
    parameter integer D=7,NF=8,NW=7,ND=9,NV=10,SLOT=328,
    localparam integer P=2*D+2,G=$clog2(P)
)(
    input wire clk,rst,step,
    input wire [G:0] delta,
    input wire [308:0] layers,
    input wire [2:0] excluded,
    output wire [63:0] position,
    output wire [3:0] walk,
    output wire fault,
    output reg [G:0] limit
);
    wire [148:0] copy[0:2],chosen;
    generate for(genvar g=0;g<3;g=g+1) begin: rail
        (* keep_hierarchy="yes", dont_touch="yes" *)
        walk_lake_strip_track #(.D(D),.NF(NF),.NW(NW),.ND(ND),.NV(NV),.SLOT(SLOT)) track(
            .layer(layers[103*g+:103]),.trajectory(copy[g]),.*
        );
    end endgenerate
    reg [2:0] bad;
    reg lost;
    wire [2:0] pairs;
    walk_lake_control_vote #(.WIDTH(149)) vote(
        .a(copy[0]),.b(copy[1]),.c(copy[2]),.bad(bad|excluded),.pairs(pairs),.word(chosen)
    );
    wire [3:0] selected;
    wire [15:0] left;
    wire [63:0] travel;
    wire invalid;
    assign {invalid,selected,left,travel,position}=chosen;
    assign fault=lost || !(|pairs) || invalid;
    always @(posedge clk) begin
        if(rst) begin bad<=0; lost<=0; end
        else begin
            bad<=~{pairs[1]||pairs[2],pairs[0]||pairs[2],pairs[0]||pairs[1]};
            lost<=fault;
        end
    end
    generate for(genvar i=0;i<4;i=i+1) begin: drive
        assign walk[i]=!selected[i] || travel[16*i+:16]!=0;
    end endgenerate
    integer r;
    always @* begin
        limit=P;
        if(left!=0 && left<limit) limit=left;
        for(r=0;r<4;r=r+1)
            if(travel[16*r+:16]!=0 && travel[16*r+:16]<limit) limit=travel[16*r+:16];
    end
endmodule
