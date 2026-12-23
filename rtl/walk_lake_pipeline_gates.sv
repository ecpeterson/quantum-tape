`ifdef WALK_LAKE_PIPELINE
// Derive one row of walking, seam and stationary Y commands from the
// B controller.  The independent cultivation appliance drives its own
// panels.  It transfers the accepted F0 face on the lap boundary.
`include "walk_lake_pipeline_stages.svh"
// The decoder needs a span's boundary masks before the last gate row.
// Share the same logical operands and lifetime transitions with the grid.
// The independent F0 buffer is added at the time of its herald.
module walk_lake_pipeline_geometry(
    input wire [5:0] stage,
    input wire read_y,
    input wire [1:0] leg,
    output reg [27:0] active,zjoin,xjoin,px,pz,mx,mz
);
    localparam [27:0] F0=28'd1,W0=28'd1<<7,W5=28'd1<<12,W6=28'd1<<13,
        DATA=28'd7<<14,D2=28'd1<<16,D3=28'd1<<17,D4=28'd1<<18,V2=28'd1<<23;
    wire work=leg==1;
    wire [27:0] helper=work ? V2 : D3;
    always @* begin
        active=DATA|D3|D4;
        zjoin=0; xjoin=0; px=0; pz=0; mx=0; mz=0;
        case(stage)
            `BP_PREP: begin
                active=DATA|D3|D4|F0|W0|W6;
                px=W0|W6;
                mz=D3|D4;
            end
            `BP_WZZ: begin
                active=DATA|F0|W0|W6;
                zjoin=W6;
            end
            `BP_BIRTH, `BP_WAIT, `BP_BELL, `BP_BELL_GUARD, `BP_D23, `BP_D23_GUARD, `BP_D34: begin
                active=DATA|D3|D4|F0|W0|W5|W6;
                if(stage==`BP_BIRTH) begin px=D3; pz=W5|D4; end
                if(stage==`BP_BELL) xjoin=W5;
                if(stage==`BP_D23) begin xjoin=F0; zjoin=W5|D2; end
                if(stage==`BP_D34) begin
                    zjoin=D3;
                    mx=W5|W6; mz=F0|W0;
                end
            end
            `BP_READ: mx=read_y ? D3 : D3|D4;
            `BP_RESET, `BP_H_RESET: pz=D3|D4;
            `BP_H_CLEAR: mz=D3|D4;
            `BP_MY, `BP_H_CLEAR_GUARD, `BP_H_WAIT, `BP_H_LAUNCH, `BP_H_DRAIN: active=DATA;
            `BP_H_BIRTH, `BP_H_JOIN, `BP_H_SPLIT, `BP_H_READ: begin
                active=DATA|helper;
                if(stage==`BP_H_JOIN) begin
                    if(work) xjoin=D2;
                    else zjoin=D2;
                end
                if(stage==`BP_H_READ) begin
                    if(work) mz=V2;
                    else mx=D3;
                end
            end
            default: ; // Supply, guards, retirement and terminal memory.
        endcase
    end
endmodule

module walk_lake_pipeline_gates #(
    parameter integer DATA_PHASE=5, EXPAND=1,
    parameter STATION_ROM="walk_lake_station.hex"
)(
    input wire [31:0] now,
    input wire [5:0] stage,
    input wire first,buffered,read_y,
    input wire [1:0] leg,
    input wire [10:0] stage_left,
    output wire [31:0] position,
    output wire [2:0] bank,
    output wire [3:0] phase,
    output wire [27:0] live,zz,xx,init_x,init_z,read_x,read_z,
    output wire opening,split,st_valid,
    output wire [1:0] st_kind,
    output wire [4:0] st_addr,
    output wire [3:0] st_phase,st_tick,
    output wire fault,
    output wire [130559:0] gates
);
    // Logical F,W,D,V masks use seven lanes per strip. The expansion
    // network takes seven-bank masks, then places them on 8/9-panel strips.
    localparam [27:0] F0=28'd1;
    function automatic [27:0] rotate(input [27:0] mask,input [2:0] shift);
        integer i;
        begin
            for(i=0;i<28;i=i+7)
                rotate[i+:7]=(mask[i+:7]<<shift) | (mask[i+:7]>>(7-shift));
        end
    endfunction
    wire [15:0] d_pos=(now+16*DATA_PHASE)%144;
    assign position={d_pos,9'b0,now[6:0]};
    assign bank=now[31:4]%7;
    assign phase=now[3:0];
    wire final_row=stage_left==1;
    wire work=leg==1;
    wire [27:0] active,zjoin,xjoin,px,pz,mx,mz;
    walk_lake_pipeline_geometry geometry(.*);
    assign live=rotate(active|(buffered ? F0 : 28'd0),bank);
    assign zz=rotate(zjoin,bank);
    assign xx=rotate(xjoin,bank);
    assign init_x=first ? rotate(px,bank) : 0;
    assign init_z=first ? rotate(pz,bank) : 0;
    assign read_x=final_row ? rotate(mx,bank) : 0;
    assign read_z=final_row ? rotate(mz,bank) : 0;
    assign opening=first && (|zjoin || |xjoin);
    assign split=final_row && (|zjoin || |xjoin);

    // The Y instrument is stationary. Its address and phase belong to
    // the cut, at the END of a launch or the START of a destructive MY.
    wire launch=stage==`BP_H_LAUNCH;
    wire [31:0] stop=now+{21'd0,stage_left};
    wire [31:0] cut=launch ? stop : stop-16;
    wire [2:0] cut_bank=cut[31:4]%7;
    wire [4:0] target=launch ? (work ? 23 : 17) : 18;
    wire [4:0] addr=target/7*7+(target%7+cut_bank)%7;
    assign st_valid=launch || stage==`BP_MY;
    assign st_kind=!st_valid ? 0 : launch ? 1 : 2;
    assign st_addr=st_valid ? addr : 0;
    assign st_phase=st_valid ? cut[3:0] : 0;
    assign st_tick=st_valid ? -stage_left[3:0] : 0;
    wire misplaced=st_valid && ((cut+16*(DATA_PHASE+target%7))%144!=112 ||
                                  stage_left==0 || stage_left>16);
    wire conflict;
    assign fault=misplaced || conflict;
    generate if(EXPAND) begin : expanded
        // Place the walking memory first. Only two physical panels on the
        // finished device have any connection to the Y ROM. No address
        // selector or within-panel shift is needed on the station output.
        wire [107519:0] walking;
        wire [130559:0] memory;
        wire [3839:0] instrument;
        wire bad_walk,bad_station;
        walk_lake_gate_grid #(.D(7),.PORT_D4(1)) css(
            .gates(walking),.conflict(bad_walk),.*);
        walk_lake_flyby_grid #(.D(7),.NF(8),.ND(9)) grid(
            .st_valid(1'b0),.st_kind(2'd0),.st_addr(5'd0),.st_tick(4'd0),
            .gates(memory),.*);
        walk_lake_station_gates #(.D(7),.ROM(STATION_ROM)) station(
            .valid(st_valid),.kind(st_kind),.tick(st_tick),
            .gates(instrument),.fault(bad_station));

        // Flattened lab panel numbers are F 0..7, W 8..15, D 16..24,
        // V 25..33. An occupied idle also counts as a collision.
        localparam integer B=640, D_SITE=16+7, V_SITE=25+7;
        wire [11:0] clash;
        function automatic [B-1:0] occupied(input [B-1:0] commands);
            occupied=(commands | (commands>>1) | (commands>>2) |
                      (commands>>3) | (commands>>4)) & {(B/5){5'b00001}};
        endfunction
        for(genvar k=0;k<6;k=k+1) begin: sublayer
            localparam integer D=(34*k+D_SITE)*B, V=(34*k+V_SITE)*B;
            wire [B-1:0] d_word=launch && work ? 0 : instrument[k*B+:B];
            wire [B-1:0] v_word=launch && work ? instrument[k*B+:B] : 0;
            assign clash[2*k]=|(occupied(d_word) & occupied(memory[D+:B]));
            assign clash[2*k+1]=|(occupied(v_word) & occupied(memory[V+:B]));
            assign gates[34*k*B+:34*B]=memory[34*k*B+:34*B] |
                {{(33-V_SITE)*B{1'b0}}, v_word, {(V_SITE-D_SITE-1)*B{1'b0}},
                 d_word, {D_SITE*B{1'b0}}};
        end
        assign conflict=bad_walk || bad_station || |clash;
    end else begin : descriptor_only
        assign conflict=0;
        assign gates=0;
    end endgenerate
endmodule
`endif
