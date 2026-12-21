// Geometry program for one rolling box level. A pin identifies a
// template interior or a legal cut between two templates. Lanes 0,1,2
// refer to the pin's own 14-bit packet in the rotating correction word.
// Use php.walk_resident_boxes.module for the concrete ROM instances.
//
// One enabled request per clock. The response is available after the
// third rising edge including the request. Allow three idle edges to
// flush the read pipeline when restarting a job.
module walk_resident_boxes #(
    parameter integer NPIN=1, NPAGE=1, NQUARTET=1, P=1, Q=1, PIN=18,
    parameter PIN_FILE="", PAGE_FILE="", QUARTET_FILE=""
)(
    input wire clk, en,
    input wire [PIN-1:0] pin,
    input wire [5:0] offset,
    input wire [1:0] lane,
    output wire [57:0] data,
    output wire valid
);
    reg [P-1:0] pins [0:NPIN-1];
    reg [Q-1:0] pages [0:NPAGE*16-1];
    reg [57:0] quartets [0:NQUARTET*4-1];
    initial begin
        // Skip initialization for an unparameterized library parse.
        if (PIN_FILE!="") $readmemh(PIN_FILE,pins);
        if (PAGE_FILE!="") $readmemh(PAGE_FILE,pages);
        if (QUARTET_FILE!="") $readmemh(QUARTET_FILE,quartets);
    end

    reg [2:0] ready=0;
    reg [P-1:0] page;
    reg [Q-1:0] quartet;
    reg [5:0] off1;
    reg [1:0] off2, lane1, lane2, lane3;
    reg [57:0] word;
    always @(posedge clk) begin
        ready <= {ready[1:0],en};
        if (en) begin
            page <= pins[pin];
            off1 <= offset;
            lane1 <= lane;
        end
        if (ready[0]) begin
            quartet <= pages[{page,off1[5:2]}];
            off2 <= off1[1:0];
            lane2 <= lane1;
        end
        if (ready[1]) begin
            word <= quartets[{quartet,off2}];
            lane3 <= lane2;
        end
    end

    assign valid = ready[2];
    assign data = {word[57:42], lane3==0 ? {word[13:0],word[41:14]} :
                                lane3==1 ? word[41:0] :
                                           {word[27:0],word[41:28]}};
endmodule
