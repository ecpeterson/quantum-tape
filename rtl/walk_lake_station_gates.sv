// Stationary circuits. One addressed row issues the six ordered substeps
// of one physical round. Commands are packed layer-major, y-major, then
// floor(x/2). Word 0 is absent. Word 1 reserves a live idle. Commands
// through 13 agree with the moving grid. 14 RT, 15 H, 16 C_XYZ, 17 C_ZYX,
// 18 SQRT_X, 19 SQRT_X_DAG, 20..23 CZ toward NW, NE, SW, SE.
module walk_lake_station_gates #(
    parameter integer D=7,
    parameter ROM="build/walk_lake_station.hex"
)(
    input wire valid,
    input wire [1:0] kind,  // 0 T, 1 Y, 2 MY
    input wire [$clog2(2*D+2)-1:0] tick,
    output wire [5*6*2*(D+1)*(D+1)-1:0] gates,
    output wire fault
);
    localparam integer W=5*6*2*(D+1)*(D+1);
    localparam integer A=$clog2(5*(D+1));
    reg [W-1:0] words[0:5*(D+1)-1];
    initial $readmemh(ROM,words);
    assign fault=valid && (kind==3 || tick >= (kind==0 ? D+1 : 2*D+2));
    wire [A-1:0] address=(kind==0 ? 0 : kind==1 ? D+1 : 3*(D+1)) + tick;
    assign gates=(valid && !fault) ? words[address] : {W{1'b0}};
endmodule

// The station remains at its *cut* location for the entire instruction.
// st_addr is the physical panel, st_phase the even x offset within it.
// Shift every row once, wrapping from panel 6 to 0 on the same tape.
// A conflict, including an occupied idle, invalidates this round.
module walk_lake_station_overlay #(
    parameter integer D=7,
    parameter ROM="build/walk_lake_station.hex"
)(
    input wire [5*6*28*2*(D+1)*(D+1)-1:0] walking_gates,
    input wire st_valid,
    input wire [1:0] st_kind,
    input wire [4:0] st_addr,
    input wire [$clog2(2*D+2)-1:0] st_phase,st_tick,
    output wire [5*6*28*2*(D+1)*(D+1)-1:0] gates,
    output wire fault,conflict
);
    localparam integer P=2*(D+1), ROW=5*(D+1), PANEL=ROW*P, GRID=28*PANEL;
    wire [6*PANEL-1:0] raw,left,right;
    wire bad_time;
    walk_lake_station_gates #(.D(D),.ROM(ROM)) decode(
        .valid(st_valid),.kind(st_kind),.tick(st_tick),.gates(raw),.fault(bad_time)
    );
    assign fault=bad_time || (st_valid && (st_addr>=28 || st_phase>=P || st_phase[0]));
    wire active=st_valid && !fault;
    wire [4:0] east=(st_addr==6 || st_addr==13 || st_addr==20 || st_addr==27)
                       ? st_addr-5'd6 : st_addr+5'd1;
    wire [$clog2(ROW)-1:0] shift=5*(st_phase>>1);
    for(genvar y=0;y<6*P;y=y+1) begin : shift_row
        assign {right[y*ROW+:ROW],left[y*ROW+:ROW]} =
            {{ROW{1'b0}},raw[y*ROW+:ROW]} << shift;
    end

    // Compare occupied wires, not coincident bits within the opcodes.
    function automatic [PANEL-1:0] occupied(input [PANEL-1:0] commands);
        occupied=(commands | (commands>>1) | (commands>>2) |
                  (commands>>3) | (commands>>4)) & {(PANEL/5){5'b00001}};
    endfunction
    // Decode the two destination panels locally. A variable index into
    // the entire grid would infer grid-wide barrel shifters.
    wire [6*GRID-1:0] placed;
    wire [6*28-1:0] overlap;
    for(genvar a=0;a<28;a=a+1) begin : panel
        wire near_enable=active && st_addr==a;
        wire far_enable=active && east==a;
        for(genvar k=0;k<6;k=k+1) begin : substep
            localparam integer BASE=k*GRID+a*PANEL;
            wire [PANEL-1:0] local_gates=near_enable ? left[k*PANEL+:PANEL]
                                       : far_enable ? right[k*PANEL+:PANEL] : 0;
            assign placed[BASE+:PANEL]=local_gates;
            reg clash;
            always @* begin
                clash=0;
                if(near_enable || far_enable)
                    clash=|(occupied(local_gates) & occupied(walking_gates[BASE+:PANEL]));
            end
            assign overlap[6*a+k]=clash;
        end
    end
    assign conflict=|overlap;
    assign gates=walking_gates | placed;
endmodule
