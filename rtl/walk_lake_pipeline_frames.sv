// Feedback for the direct D4 consumer and the three-leg D2 Hadamard.
// Raw CSS meters arrive on the final physical edge of their span. The
// inverse Y appliance returns its meter with its delayed face. The only
// estimated signs are the walking decoder's live signs, in slot order.
`ifdef WALK_LAKE_PIPELINE
`include "walk_lake_pipeline_stages.svh"
module walk_lake_pipeline_frames(
    input wire clk,rst,cut,leave,base,finish_t,finish_h,fold,my_result,
    input wire [5:0] stage,previous,
    input wire [1:0] old_leg,meters,
    input wire y_meter,inverse,read_y,
    input wire [83:0] signs,
    output wire basis,
    output reg [9:0] data,known,
    output reg [3:0] mid
);
    localparam integer F0=0,W0=21,W5=36,W6=39,D0=42,D1=45,D2=48,D3=51,D4=54,V2=69;
    localparam [9:0] KEEP=10'b0011100111;
    localparam [9:0] X2=4,Z2=128;
    wire [9:0] live={signs[D4+1],signs[D3+1],signs[D2+1],signs[D1+1],signs[D0+1],
                     signs[D4],signs[D3],signs[D2],signs[D1],signs[D0]};
    function automatic [9:0] had(input [9:0] a);
        had={2'b0,a[2],a[6:5],2'b0,a[7],a[1:0]};
    endfunction
    reg old_mz3,bell,mz3,zz23,zz34,mx3,m4,px,pz;
    // Signed LAND4 columns. Capture the W5-D4 joint before W5-W6 opens.
    wire port_x=signs[W6+2]^signs[W5+2]^signs[F0]^signs[W0];
    wire port_z=bell^signs[F0+2]^signs[W6+1]^signs[W5+1];
    assign basis=zz23^zz34^inverse^signs[D2+2]^signs[D3+2]^data[2]^known[2]^port_x;
    wire q=mx3^m4;
    wire shift=pz^(read_y & px)^signs[D3+1]^signs[D4+1]^(read_y & signs[D4]);

    reg h_joint,h_read;
    reg [9:0] h_raw,h_delta;
    wire [9:0] weight=old_leg==0 ? X2 : old_leg==1 ? (X2|Z2) : Z2;
    wire h_flip=signs[D2+2]^(old_leg==1 ? signs[V2] : signs[D3+1]);
    always @(posedge clk) begin
        if(rst) begin
            data<=0; known<=0; mid<=0;
            old_mz3<=0; bell<=0; mz3<=0; zz23<=0; zz34<=0;
            mx3<=0; m4<=0; px<=0; pz<=0;
            h_joint<=0; h_read<=0; h_raw<=0; h_delta<=0;
        end else begin
            if(cut) case(stage)
                `BP_PREP: mz3<=meters[0];
                `BP_D23: zz23<=meters[0];
                `BP_D34: zz34<=meters[0];
                `BP_READ: begin
                    mx3<=meters[0];
                    if(!read_y) m4<=meters[1];
                end
                `BP_H_CLEAR: begin h_raw<=X2|Z2; h_delta<=0; end
                `BP_H_JOIN: h_joint<=meters[0];
                `BP_H_READ: h_read<=meters[0];
                default: ;
            endcase
            if(my_result) m4<=y_meter;
            if(leave) case(previous)
                `BP_WZZ: old_mz3<=signs[D3];
                `BP_BELL_GUARD: bell<=signs[W5+2];
                `BP_H_DRAIN: begin
                    h_raw<=h_raw^((h_joint^h_read) ? weight : 0);
                    h_delta<=h_delta^(h_flip ? weight : 0);
                end
                default: ;
            endcase
            if(base) begin
                mid[2]<=mz3^old_mz3^data[3]^known[3];
                px<=port_x; pz<=port_z;
            end
            // Fresh D3/D4 use the spare banks until the suffix retires.
            // Folding after the bank transfer also implements the WAIT
            // packet of the zero-duration conditional Z instruction.
            if(finish_t) begin
                mid[1:0]<={q,read_y};
                data<=((data^live)&KEEP)^(shift ? Z2 : 0);
                known<=(known&KEEP)^(q ? Z2 : 0);
            end
            if(fold) data<=data^live;
            if(finish_h) begin
                data<=had(data)^live^h_delta;
                known<=had(known)^h_raw;
            end
        end
    end
endmodule
`endif
