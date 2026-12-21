// One physical track array for a timed scale, or T=1 for the last scale.
// C is the circumference. Detector x increases against the direction of
// travel. The shared counter issues one launch per bottom plane. A stride
// S updates the fields every S launches but translates on every launch.
// Relays on long intra-level wires are *not* modeled by this small RTL.
module walk_hierarchy_level #(
    parameter integer D=9, W=8, H=5, S=1, T=4, C=2*D+2,
    localparam integer N=C*H, A=$clog2(T+1), B=4*A
) (
    input wire clk, rst, launch, fire, drift,
    input wire [2:0] phase,
    input wire [N-1:0] arrivals,
    output wire [N-1:0] departing,
    output wire delta, occupied,
    output wire [B*N-1:0] fields,
    output wire [N-1:0] inbox, younger, older
);
    // Column roles move even when the level sleeps. The cut labels the
    // two central columns. rim labels the logical rightmost column.
    function automatic [C-1:0] mask(input integer kind);
        integer i;
        begin
            mask=0;
            for (i=0; i<W; i=i+1)
                if (kind==0 || (kind==1 && i<W/2) ||
                    (kind==2 && (i==W/2 || i==W/2-1)) ||
                    (kind==3 && i==W-1))
                    mask[(C+D-(2*i+1-W)*S)%C]=1;
        end
    endfunction
    reg [C-1:0] live, low, center, rim;
    wire rotate=phase==4;
    wire ordinary=phase==1;
    always @(posedge clk) begin
        if (rst) begin
            live<=mask(0);
            low<=mask(1);
            center<=mask(2);
            rim<=mask(3);
        end else if (rotate) begin
            live<={live[C-2:0],live[C-1]};
            low<={low[C-2:0],low[C-1]};
            center<={center[C-2:0],center[C-1]};
            rim<={rim[C-2:0],rim[C-1]};
        end
    end
    wire [N-1:0] westward, southward, exits, present;
    assign delta=^exits;
    assign occupied=|present;
    for (genvar i=0; i<N; i=i+1) begin : cell_at
        localparam integer X=i%C, Y=i/C;
        localparam integer WEST=C*Y+(X+2*S)%C, EAST=C*Y+(X+C-2*S)%C;
        localparam integer SOUTH=(i+N-C)%N, NORTH=(i+C)%N;
        localparam integer PREV=C*Y+(X+C-1)%C;
        reg [B-1:0] bank;
        reg pending, p0, p1;
        assign fields[B*i+:B]=bank;
        assign inbox[i]=pending;
        assign younger[i]=p0;
        assign older[i]=p1;
        assign departing[i]=fire && p1;
        assign present[i]=(|bank[0+:A]) || pending || p0 || p1;
        assign exits[i]=drift && rim[X] && (|bank[0+:A]);
        wire [B-1:0] west=fields[B*WEST+:B], east=fields[B*EAST+:B];
        wire [B-1:0] south=Y==0 ? {B{1'b0}} : fields[B*SOUTH+:B];
        wire [B-1:0] north=Y==H-1 ? {B{1'b0}} : fields[B*NORTH+:B];
        wire [B-1:0] shifted=center[X] ? {bank[B-1:A],{A{1'b0}}} :
                                   (low[X] ? east : west);
        wire [B-1:0] updated;
        wire promote;
        walk_lake_cell #(.T(T)) ca(
            .here(bank), .west(west), .east(east), .north(north), .south(south),
            .ordinary(ordinary), .fresh(pending),
            .from_east(westward[EAST]), .from_north(Y!=H-1 && southward[NORTH]),
            .send_west(westward[i]), .send_south(southward[i]),
            .promote(promote), .result(updated));
        always @(posedge clk) begin
            if (rst) begin
                bank<=0;
                pending<=0;
                p0<=0;
                p1<=0;
            end else if (rotate) begin
                bank<=fields[B*PREV+:B];
                pending<=inbox[PREV];
                p0<=younger[PREV];
                p1<=older[PREV];
            end else if (live[X]) begin
                if (launch) begin
                    pending<=pending ^ arrivals[i];
                    if (drift) bank<=shifted;
                end else if (phase!=0 && fire) begin
                    bank<=updated;
                    if (ordinary) begin
                        pending<=0;
                        p0<=promote;
                        p1<=p0;
                    end
                end
            end
        end
    end
endmodule
