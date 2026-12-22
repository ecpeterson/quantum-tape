// Place both check-center half-rows on the decoder's seven-panel ring
// before queueing. Each permutation spans only one strip. Extra physical
// panels are vacant. Virtual phase advances even during parked extraction.
module walk_lake_strip_pins #(
    parameter integer D=7, NF=8, NW=7, ND=9, NV=10,
    localparam integer P=D+1, B=P*P, G=$clog2(2*P),
    localparam integer M=(NF+NW+ND+NV)*B, V=28*B, K=7*B
)(
    input wire clk,rst,source_ready,source_valid,
    input wire [63:0] position,
    input wire [3:0] walk,
    input wire [2:0] bank,
    input wire [G-1:0] phase,
    input wire [2*M-1:0] physical,
    input wire [M-1:0] late,
    output wire [2*V-1:0] mapped,
    output wire [V-1:0] face
);
    // Capture the cut once. By the time the reader supplies the face
    // both the strips and the virtual clock can have advanced into FIFO.
    reg waiting;
    reg [63:0] saved_position;
    reg [2:0] saved_bank;
    reg [G-1:0] saved_phase;
    always @(posedge clk) begin
        if(rst) waiting<=0;
        else if(source_ready) begin
            waiting<=!source_valid;
            if(!waiting && !source_valid) begin
                saved_position<=position;
                saved_bank<=bank;
                saved_phase<=phase;
            end
        end
    end
    wire [63:0] cut_position=waiting ? saved_position : position;
    wire [2:0] cut_bank=waiting ? saved_bank : bank;
    wire [G-1:0] cut_phase=waiting ? saved_phase : phase;
    generate for(genvar r=0;r<4;r=r+1) begin: strip
        localparam integer BASE=(r==0 ? 0 : r==1 ? NF : r==2 ? NF+NW : NF+NW+ND)*B;
        localparam integer L=(r==0 ? NF : r==1 ? NW : r==2 ? ND : NV)*B;
        // W1...W6,W0 occupy panels 1...7 when W is extended. This
        // preserves W6-W0 adjacency. The same logical rotation must
        // accompany the window in the seven-panel decoder.
        localparam integer FIRST=(r==1 && NW>7) ? B : 0;

        // Read the occupied seven panels, wrapping at this strip's
        // circumference. Rotate that window to the decoder's origin.
        // At a wrap the outgoing index can be exactly one circumference.
        function automatic [K-1:0] project(
            input [L-1:0] data, input integer from_col, input integer to_col
        );
            reg [2*L-1:0] ring;
            reg [K-1:0] window;
            reg [2*K-1:0] virtual_ring;
            integer start;
            begin
                ring={data,data};
                window=ring[from_col*P+FIRST+:K];
                virtual_ring={window,window};
                start=K-to_col*P-FIRST;
                if(start<0) start=start+K;
                project=virtual_ring[start+:K];
            end
        endfunction

        // One column of P syndrome bits per two units of displacement.
        wire [L-1:0] contraction=physical[BASE+:L];
        wire [L-1:0] expansion=physical[M+BASE+:L];
        reg [K-1:0] a,b,c;
        always @* begin
            if(contraction==0) a=0;
            else a=project(contraction,position[16*r+:16]>>1,bank*P+(phase>>1));
            if(expansion==0) b=0;
            else b=project(expansion,(position[16*r+:16]+walk[r])>>1,
                           bank*P+((phase+1)>>1));
            if(source_ready && source_valid)
                c=project(late[BASE+:L],cut_position[16*r+:16]>>1,
                          cut_bank*P+(cut_phase>>1));
            else c=0;
        end
        assign mapped[r*K+:K]=a;
        assign mapped[V+r*K+:K]=b;
        assign face[r*K+:K]=c;
    end endgenerate
endmodule
