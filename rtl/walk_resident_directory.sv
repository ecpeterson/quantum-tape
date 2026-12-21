// Three installed descriptors. Install the next template as soon as
// dispatch resolves, before a box in the current tail asks for its join.
// ID ranges are job-global. Compact pin offsets are modulo 2^PIN.
module walk_resident_directory #(parameter integer BANKS=4, ID=20, PIN=18, SIZE=15, LEVELS=3,
    parameter integer PORTS=LEVELS*BANKS)(
    input wire clk, rst, install,
    input wire [5:0] template_code,
    input wire [ID*(PORTS+1)-1:0] ids,
    input wire [PORTS:0] request,
    output wire [PIN*(PORTS+1)-1:0] pins,
    output wire [2*(PORTS+1)-1:0] lanes,
    output wire fault
);
    logic [5:0] prev;
    wire allowed;
    wire [SIZE-1:0] size, incoming, head, tail;
    wire [PIN-1:0] physical_first,physical_main,box_first,box_main;
    walk_resident_constants table_rom(.*);
    logic bad;
    logic [2:0] live;
    logic [ID-1:0] base [0:2], limit [0:2], incoming_end [0:2],
                 head_end [0:2], tail_start [0:2];
    logic [PIN-1:0] ph [0:2], pm [0:2], bh [0:2], bm [0:2];
    logic [1:0] lane [0:2];
    wire [ID-1:0] next_base=limit[0];
    wire [PORTS:0] miss;
    wire invalid=(install && (!allowed || next_base>{ID{1'b1}}-size)) || |miss;
    assign fault=bad || invalid;
    always_ff @(posedge clk) begin
        if (rst) begin
            prev<=63;
            live<=0;
            limit[0]<=0;
            lane[0]<=2;
            bad<=0;
        end else begin
            if (invalid) bad<=1;
            if (install && allowed) begin
                prev<=template_code;
                live<={live[1:0],1'b1};
                for (integer i=2;i>0;i=i-1) begin
                    base[i]<=base[i-1];
                    limit[i]<=limit[i-1];
                    incoming_end[i]<=incoming_end[i-1];
                    head_end[i]<=head_end[i-1];
                    tail_start[i]<=tail_start[i-1];
                    lane[i]<=lane[i-1];
                    ph[i]<=ph[i-1];
                    pm[i]<=pm[i-1];
                    bh[i]<=bh[i-1];
                    bm[i]<=bm[i-1];
                end
                base[0]<=next_base;
                limit[0]<=next_base+size;
                incoming_end[0]<=next_base+incoming;
                head_end[0]<=next_base+head;
                tail_start[0]<=next_base+tail;
                lane[0]<=lane[0]==2 ? 0 : lane[0]+1'b1;
                ph[0]<=physical_first-next_base[PIN-1:0];
                pm[0]<=physical_main-next_base[PIN-1:0];
                bh[0]<=box_first-next_base[PIN-1:0];
                bm[0]<=box_main-next_base[PIN-1:0];
            end
        end
    end
    for (genvar p=0;p<=PORTS;p=p+1) begin : lookup
        localparam integer BOX=p>BANKS;
        wire [ID-1:0] id=ids[p*ID+:ID];
        wire [2:0] match;
        wire [PIN+1:0] choice [0:2];
        for (genvar j=0;j<3;j=j+1) begin : decode
            wire [PIN-1:0] following;
            if (j>0) assign following=bh[j-1];
            else assign following=0;
            wire [PIN-1:0] offset=BOX ? (id<head_end[j] ? bh[j] :
                id<tail_start[j] ? bm[j] : following) :
                (id<incoming_end[j] ? ph[j] : pm[j]);
            assign match[j]=live[j] && id>=base[j] && id<limit[j] &&
                            (!BOX || j!=0 || id<tail_start[j]);
            assign choice[j]=match[j] ? {lane[j],offset} : 0;
        end
        wire [PIN+1:0] address=choice[0]|choice[1]|choice[2];
        assign lanes[p*2+:2]=address[PIN+1:PIN];
        assign pins[p*PIN+:PIN]=address[PIN-1:0]+id[PIN-1:0];
        assign miss[p]=request[p] && !(|match);
    end
endmodule
