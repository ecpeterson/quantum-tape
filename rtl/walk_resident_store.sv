// One synchronous coordinate lookup at ingress. Each bank has dedicated
// geometry access at its stage. Physical pages take four edges,
// box pages three. The resident memories are immutable during a job.
module walk_resident_store #(
    parameter integer BANKS=4, PINS=220752, ID=20, PIN=18, SIZE=15, C=6, Y=5, LEVELS=3,
    localparam integer ADDR=ID+6, CHANNEL=51+4*ID,
    parameter XY="xy.hex",
    parameter integer B1=BANKS, B2=BANKS, B3=BANKS,
    localparam integer L=BANKS+B1+B2+(LEVELS==4 ? B3 : 0)
)(
    input wire clk, rst, install,
    input wire [5:0] template_code,
    input wire [ID-1:0] xy_addr,
    output wire [2*C-1:0] xy_data,
    input wire [BANKS*ADDR-1:0] channel_addr,
    output wire [BANKS*CHANNEL-1:0] channel_data,
    input wire [L-1:0] rom_en,
    input wire [L*ADDR-1:0] rom_addr,
    output wire [L*58-1:0] rom_data,
    output wire fault
);
    // Port zero is ingress, followed by physical banks and then each box level.
    wire [L:0] request={rom_en,|xy_addr};
    wire [(L+1)*ID-1:0] ids;
    wire [(L+1)*PIN-1:0] pins;
    wire [(L+1)*2-1:0] lanes;
    assign ids[ID-1:0]=xy_addr;
    // Ingress uses address zero for idle and for real detector zero.
    // During ID zero's lifetime the INIT descriptor is resident.
    reg [C+Y-1:0] coordinates[0:PINS-1], xy;
    initial $readmemh(XY,coordinates);
    always @(posedge clk) xy<=coordinates[pins[PIN-1:0]];
    assign xy_data={xy[C+Y-1:Y],{(C-Y){1'b0}},xy[Y-1:0]};
    walk_resident_directory #(.BANKS(BANKS),.ID(ID),.PIN(PIN),.SIZE(SIZE),.LEVELS(LEVELS),.PORTS(L)) dir(.*);
    wire [L-1:0] valid;
    assign rom_data[0+:BANKS*58]=0;
    for (genvar i=0;i<L;i=i+1) begin : read
        wire en=rom_en[i];
        wire [ADDR-1:0] a;
        if (i<BANKS) assign a=channel_addr[ADDR*i+:ADDR];
        else assign a=rom_addr[ADDR*i+:ADDR];
        wire [PIN-1:0] pin=pins[PIN*(i+1)+:PIN];
        wire [1:0] lane=lanes[2*(i+1)+:2];
        wire [5:0] offset=a[5:0];
        assign ids[ID*(i+1)+:ID]=a[ADDR-1:6];
        if (i<BANKS) begin : ch
            walk_resident_physical #(.BANK(i)) stage(.valid(valid[i]),.id(a[ADDR-1:6]),
                .data(channel_data[CHANNEL*i+:CHANNEL]),.*);
        end else if (i<BANKS+B1) begin : small_box
            walk_resident_box1 #(.BANK(i-BANKS)) stage(.valid(valid[i]),.data(rom_data[58*i+:58]),.*);
        end else if (i<BANKS+B1+B2) begin : large_box
            walk_resident_box2 #(.BANK(i-BANKS-B1)) stage(.valid(valid[i]),.data(rom_data[58*i+:58]),.*);
        end else begin : outer_box
            walk_resident_box3 #(.BANK(i-BANKS-B1-B2)) stage(.valid(valid[i]),.data(rom_data[58*i+:58]),.*);
        end
    end
endmodule
