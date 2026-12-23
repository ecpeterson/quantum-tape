`ifdef WALK_LAKE_PIPELINE
// Serial issue for the fixed-Y, direct-D4 profile of the B envelope.
// Input is MSB first, load high on consecutive bits, low once to commit.
// No supplied calendar, herald or conditional basis is part of the image.
`include "walk_lake_pipeline_stages.svh"

module walk_lake_pipeline_loader #(
    parameter integer DATA_PHASE=5
)(
    input wire clk,rst,load,din,
    output reg armed,fault,prefetch,
    output reg [3:0] data_phase,last_req,
    output reg [15:0] h_flags,inverse_flags,
    output reg [31:0] limits
);
    // All inner packets have a finite literal language. Comparing the
    // complete packet, including its CRC8, also checks the exact m-register
    // assignments and all route operands. The outer CRC32 binds their order.
    function automatic [31:0] crc32_byte(input [31:0] crc, input [7:0] b);
        reg [31:0] c;
        integer k;
        begin
            c=crc ^ {24'b0,b};
            for(k=0;k<8;k=k+1) c=(c>>1) ^ (c[0] ? 32'hedb88320 : 32'd0);
            crc32_byte=c;
        end
    endfunction
    localparam [2:0] HEADER=0, FLAGS=1, BODY=2, CHECK=3, COMMIT=4;
    reg [2:0] state,bit_no;
    reg [3:0] slot,byte_no;
    reg packet_h;
    reg [78:0] shift;
    reg [31:0] crc;
    wire [79:0] packet={shift,din};
    wire [7:0] octet=packet[7:0];
    wire [4:0] next_slot={1'b0,slot}+(packet_h ? 5'd1 : 5'd4);
    wire [4:0] total={1'b0,last_req}+1'b1;
    initial if(DATA_PHASE<0 || DATA_PHASE>=9) $fatal(1,"invalid D/V reset phase");

    always @(posedge clk) begin
        if(rst) begin
            armed<=0; fault<=0; prefetch<=0;
            data_phase<=DATA_PHASE; last_req<=0;
            h_flags<=0; inverse_flags<=0; limits<=0;
            state<=HEADER; bit_no<=0; byte_no<=0; slot<=0;
            packet_h<=0; shift<=0; crc<=32'hffffffff;
        end else if(!fault) begin
            if(armed) begin
                if(load) fault<=1;
            end else if(!load) begin
                if(state==COMMIT) armed<=1;
                else if(state!=HEADER || bit_no!=0) fault<=1;
            end else if(state==COMMIT) fault<=1;
            else begin
                shift<=packet[78:0];
                bit_no<=bit_no+1'b1;
                if(bit_no==7) begin
                    if(state!=CHECK) crc<=crc32_byte(crc,octet);
                    case(state)
                        HEADER: begin
                            if(octet[7:4]!=4'hb || octet[3:0]<3) fault<=1;
                            last_req<=octet[3:0];
                            state<=FLAGS;
                        end
                        FLAGS: begin
                            if(!octet[7] || octet[5:4]!=3 || octet[3:0]!=DATA_PHASE) fault<=1;
                            prefetch<=octet[6];
                            data_phase<=octet[3:0];
                            state<=BODY;
                        end
                        BODY: begin
                            if(byte_no==0) begin
                                // H2 borrows clean D3,D4 and leaves them
                                // clean. Only a complete direct T guarantees
                                // initial scratch, so H cannot come first.
                                if(octet==8'h63) begin
                                    if(slot==0) fault<=1;
                                    packet_h<=1;
                                end else begin
                                    if(octet<8'he4 || octet>8'he6) fault<=1;
                                    packet_h<=0;
                                end
                            end
                            if(byte_no==(packet_h ? 4 : 9)) begin
                                h_flags[slot]<=packet_h;
                                if(packet_h) begin
                                    // The checked SWAP24 H4 SWAP24 idiom.
                                    if(packet[39:0]!=40'h631d1f1d9b) fault<=1;
                                end else begin
                                    case(packet[79:64])
                                        16'he4b2: limits[2*slot+:2]<=1;
                                        16'he5b5: limits[2*slot+:2]<=2;
                                        16'he6bc: limits[2*slot+:2]<=3;
                                        default: fault<=1;
                                    endcase
                                    if(packet[63:40]!=24'hc33042 || packet[23:0]!=24'hda013f)
                                        fault<=1;
                                    case(packet[39:24])
                                        16'hf2d0: inverse_flags[slot]<=0;
                                        16'hf3d7: inverse_flags[slot]<=1;
                                        default: fault<=1;
                                    endcase
                                end
                                if(next_slot>total) fault<=1;
                                if(next_slot==total) state<=CHECK;
                                slot<=next_slot[3:0];
                                byte_no<=0;
                            end else byte_no<=byte_no+1'b1;
                        end
                        CHECK: begin
                            if(byte_no==3) begin
                                if(packet[31:0]!=~crc) fault<=1;
                                state<=COMMIT;
                            end else byte_no<=byte_no+1'b1;
                        end
                        default: fault<=1;
                    endcase
                end
            end
        end
    end
endmodule

// One controller rail. The wrapper votes commands, holds stages for
// decoder service, and advances only accepted rows. Neither a held word
// nor a station verdict advances quantum time. BASE and RETIRE require
// an explicit advance with zero rows.
module walk_lake_pipeline_control #(
    parameter integer DATA_PHASE=5
)(
    input wire clk,rst,load,din,abort_in,advance,basis,
    input wire [9:0] advance_rows,
    input wire station_valid,station_accepted,station_exhausted,
    output wire valid,fault,
    output reg done,aborted,exhausted,
    output reg [5:0] stage,
    output reg [3:0] req,
    output reg [31:0] now,
    output reg [1:0] leg,
    output reg first,read_y,
    output wire is_h,last,inverse,prefetch,
    output wire [3:0] data_phase,
    output wire [10:0] remaining,stage_left,
    output wire station_start,
    output reg station_active,buffered,
    output wire [1:0] limit,
    output wire [3:0] station_req
);
    localparam [10:0] SLOT=328, PITCH=16;
    // W5 at panel 6 of 8 must meet D4 at panel 4+s of 9.
    localparam integer BELL_TICK=((50+8*DATA_PHASE)%72)*16;
    // A Y launch ends at x=112, sixteen rows after its first tick.
    localparam integer D3_TICK=((21-DATA_PHASE)%9)*16;
    localparam integer V2_TICK=((22-DATA_PHASE)%9)*16;
    wire armed,load_error;
    wire [3:0] last_req;
    wire [15:0] h_flags,inverse_flags;
    wire [31:0] limits;
    walk_lake_pipeline_loader #(.DATA_PHASE(DATA_PHASE)) loader(
        .clk(clk),.rst(rst),.load(load),.din(din),.armed(armed),.fault(load_error),
        .prefetch(prefetch),.data_phase(data_phase),.last_req(last_req),
        .h_flags(h_flags),.inverse_flags(inverse_flags),.limits(limits)
    );

    assign is_h=h_flags[req];
    assign inverse=inverse_flags[req];
    wire [4:0] successor={1'b0,req}+(is_h ? 5'd1 : 5'd4);
    wire [3:0] following=successor[3:0];
    assign last=successor>{1'b0,last_req};

    reg io_error;
    reg [10:0] left;
    reg [3:0] owner;
    reg [1:0] tries_left;
    reg failed,awaiting;
    assign fault=load_error || io_error;
    wire live=armed && !load && !fault && !done && !rst && !abort_in && stage!=0;
    wire supply=stage==`BP_SUPPLY;
    wire early=prefetch && !last && !h_flags[following] &&
               (stage==`BP_READ || (stage==`BP_H_READ && leg==2));
    wire occupied=station_active || buffered || failed;
    wire schedule_launch=(supply || early) && !occupied;
    wire [10:0] lap_left=11'd128-{4'b0,now[6:0]};
    assign station_start=live && schedule_launch && now[6:0]==0;
    assign station_req=occupied ? owner : early ? following : req;
    assign limit=limits[2*station_req+:2];
    assign stage_left=supply ? lap_left : left;
    // The start edge and verdict edge are standalone classical cycles.
    // An attempt may start or end inside a much longer data read.
    assign valid=live && !station_start && !awaiting &&
                 !(supply && (buffered || failed));
    assign remaining=(station_active || schedule_launch) && lap_left<stage_left ?
                     lap_left : stage_left;
    wire [10:0] n={1'b0,advance_rows};
    wire bad_advance=advance && (!valid || n>remaining || (n==0)!=(stage_left==0));
    wire bad_verdict=station_valid && (!awaiting ||
        (station_accepted && station_exhausted) ||
        (station_exhausted != (!station_accepted && tries_left==1)));

    wire [31:0] after_row=now+{22'd0,advance_rows};
    wire [31:0] beat=after_row%1152;
    wire [31:0] bell_wait=(beat>BELL_TICK ? 1152+BELL_TICK : BELL_TICK)-beat;
    wire [31:0] pad=(112-after_row%112)%112;
    wire [31:0] h_target=(stage==`BP_H_DRAIN && leg==0) ? V2_TICK : D3_TICK;
    wire [31:0] pos=after_row%144;
    wire [31:0] h_wait=(pos>h_target ? 144+h_target : h_target)-pos;

    task automatic enter(input [5:0] s, input [10:0] duration);
        begin stage<=s; left<=duration; first<=1; end
    endtask

    always @(posedge clk) begin
        if(rst) begin
            stage<=0; left<=0; first<=0; req<=0; now<=0; leg<=0; read_y<=0;
            done<=0; aborted<=0; exhausted<=0; io_error<=0;
            owner<=0; tries_left<=0; station_active<=0; awaiting<=0;
            buffered<=0; failed<=0;
        end else if(!fault && !done) begin
            if(abort_in) begin
                done<=1; aborted<=1;
                station_active<=0; awaiting<=0; buffered<=0; failed<=0;
            end else if(bad_advance || bad_verdict) io_error<=1;
            else if(armed && !load) begin
                if(station_start) begin
                    station_active<=1; owner<=station_req; tries_left<=limit;
                end else if(station_valid) begin
                    awaiting<=0;
                    station_active<=!station_accepted && !station_exhausted;
                    buffered<=station_accepted;
                    failed<=station_exhausted;
                    tries_left<=tries_left-1'b1;
                end else if(advance && station_active && n==lap_left) awaiting<=1;

                if(stage==0) enter(`BP_SUPPLY,0);
                else if(supply && (buffered || failed)) begin
                    // Never speculate past an exhausted request. An early
                    // rejection leaves the prior instruction free to retire.
                    if(owner!=req) io_error<=1;
                    else if(failed) begin done<=1; exhausted<=1; end
                    else begin
                        buffered<=0;
                        enter(`BP_PREP,SLOT);
                    end
                end else if(advance) begin
                    now<=after_row;
                    if(supply) first<=n==lap_left;
                    else if(n<left) begin left<=left-n; first<=0; end
                    else case(stage)
                        `BP_PREP: enter(`BP_WZZ,SLOT);
                        `BP_WZZ: enter(`BP_BIRTH,SLOT);
                        `BP_BIRTH: begin
                            if(bell_wait!=0) enter(`BP_WAIT,bell_wait[10:0]);
                            else enter(`BP_BELL,PITCH);
                        end
                        `BP_WAIT: enter(`BP_BELL,PITCH);
                        `BP_BELL: enter(`BP_BELL_GUARD,SLOT);
                        `BP_BELL_GUARD: enter(`BP_D23,SLOT);
                        `BP_D23: enter(`BP_D23_GUARD,SLOT);
                        `BP_D23_GUARD: enter(`BP_D34,SLOT);
                        `BP_D34: enter(`BP_D34_GUARD,SLOT);
                        `BP_D34_GUARD: enter(`BP_BASE,0);
                        `BP_BASE: begin
                            read_y<=basis;
                            enter(`BP_READ,SLOT);
                        end
                        `BP_READ: begin
                            if(read_y) enter(`BP_MY,PITCH);
                            else enter(`BP_RESET,SLOT);
                        end
                        `BP_MY: enter(`BP_RESET,SLOT);
                        `BP_H_CLEAR: enter(`BP_H_CLEAR_GUARD,SLOT);
                        `BP_H_CLEAR_GUARD, `BP_H_DRAIN: begin
                            if(stage==`BP_H_DRAIN && leg==2) enter(`BP_H_RESET,SLOT);
                            else begin
                                if(stage==`BP_H_DRAIN) leg<=leg+1'b1;
                                if(h_wait!=0) enter(`BP_H_WAIT,h_wait[10:0]);
                                else enter(`BP_H_LAUNCH,PITCH);
                            end
                        end
                        `BP_H_WAIT: enter(`BP_H_LAUNCH,PITCH);
                        `BP_H_LAUNCH: enter(`BP_H_BIRTH,SLOT);
                        `BP_H_BIRTH: enter(`BP_H_JOIN,SLOT);
                        `BP_H_JOIN: enter(`BP_H_SPLIT,SLOT);
                        `BP_H_SPLIT: enter(`BP_H_READ,SLOT);
                        `BP_H_READ: enter(`BP_H_DRAIN,SLOT);
                        `BP_RESET, `BP_H_RESET: begin
                            if(pad!=0) enter(`BP_PAD,pad[10:0]);
                            else enter(`BP_RETIRE,0);
                        end
                        `BP_PAD: enter(`BP_RETIRE,0);
                        `BP_RETIRE: begin
                            if(last) done<=1;
                            else begin
                                req<=following; leg<=0; read_y<=0;
                                if(h_flags[following]) enter(`BP_H_CLEAR,SLOT);
                                else enter(`BP_SUPPLY,0);
                            end
                        end
                        default: io_error<=1;
                    endcase
                end
            end
        end
    end
endmodule
`endif
