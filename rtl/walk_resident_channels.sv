// Physical fault dictionary. Input pin selects one of the
// interior or adjacent-template pages. At a shared port, lane is the
// *incoming* lap's packet slot. id is the anchor's global detector ID.
// One request per clock, valid four edges later counting the request edge.
// Padding is a successful read of a completely zero (absent) channel word.
module walk_resident_channels #(
    parameter integer PINS=220752, PAGES=9442, SLOTS=173497, WORDS=36081,
    parameter integer PIN=18, ID=20, BACK=10,
    parameter PIN_FILE="", DIRECTORY_FILE="", SLOT_FILE="", WORD_FILE="",
    localparam integer P=(PAGES>1 ? $clog2(PAGES) : 1),
    localparam integer S=(SLOTS>1 ? $clog2(SLOTS) : 1),
    localparam integer W=(WORDS>1 ? $clog2(WORDS) : 1)
) (
    input wire clk,en,
    input wire [PIN-1:0] pin,
    input wire [ID-1:0] id,
    input wire [5:0] offset,
    input wire [1:0] lane,
    output wire [50+4*ID:0] data,
    output wire valid
);
    reg [P-1:0] pin_rom [0:PINS-1];
    reg [S+5:0] directory_rom [0:PAGES-1];
    reg [W-1:0] slot_rom [0:SLOTS-1];
    reg [3*BACK+14:0] word_rom [0:WORDS-1];
    initial begin
        if (PIN_FILE!="") $readmemh(PIN_FILE,pin_rom);
        if (DIRECTORY_FILE!="") $readmemh(DIRECTORY_FILE,directory_rom);
        if (SLOT_FILE!="") $readmemh(SLOT_FILE,slot_rom);
        if (WORD_FILE!="") $readmemh(WORD_FILE,word_rom);
    end

    reg [3:0] active=0;
    reg [ID+7:0] request [0:3];
    reg [P-1:0] page;
    reg [S+5:0] directory;
    reg [W-1:0] slot;
    reg [3*BACK+14:0] word;
    reg present2,present3;
    wire [5:0] index=request[1][5:0];
    wire [S-1:0] address=directory[S+5:6]+index;
    wire inside_page=index<directory[5:0];

    always @(posedge clk) begin
        active<={active[2:0],en};
        request[0]<={lane,id,offset};
        request[1]<=request[0];
        request[2]<=request[1];
        request[3]<=request[2];
        if (en) page<=pin_rom[pin];
        if (active[0]) directory<=directory_rom[page];
        if (active[1] && inside_page) slot<=slot_rom[address];
        if (active[2] && present2) word<=word_rom[slot];
        present2<=inside_page;
        present3<=present2;
    end

    wire [5:0] index3=request[3][5:0];
    wire [ID-1:0] anchor=request[3][6+:ID];
    wire [1:0] current=request[3][ID+6+:2];
    wire [1:0] owner=word[3*BACK+14] ? (current==0 ? 2'd2 : current-1'b1) : current;
    wire [13:0] label=word[3*BACK+:14];
    wire [41:0] packet={owner==2 ? label : 14'b0,owner==1 ? label : 14'b0,
                       owner==0 ? label : 14'b0};
    // Relative IDs equal to zero pad short proposals with the anchor.
    wire [ID-1:0] a=anchor-word[0+:BACK];
    wire [ID-1:0] b=anchor-word[BACK+:BACK];
    wire [ID-1:0] c=anchor-word[2*BACK+:BACK];
    assign valid=active[3];
    assign data=(valid && present3) ? {1'b1,anchor,2'b0,index3,c,b,a,packet} : 0;
endmodule
