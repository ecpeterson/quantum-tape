// Physical acquisition for two moving lane pairs and their Bell loops.
// Low to high panel order is F[NF], W[NF], W', D', D[ND], V[ND].
// The comparator retains seven virtual addresses per row. Reassemble each
// half-row here before FIFO admission, so a turnout never moves a backlog.
module walk_lake_turnout_pins #(
    parameter integer D=7, NF=8, ND=9,
    localparam integer P=D+1, B=P*P, G=$clog2(2*P),
    localparam integer M=(2*NF+2+2*ND)*B, V=28*B, K=7*B
)(
    input wire clk,rst,source_ready,source_valid,
    input wire [31:0] position,
    input wire [1:0] on_loop,exiting,
    input wire [2:0] bank,
    input wire [G-1:0] phase,
    input wire [2*M-1:0] physical,
    input wire [M-1:0] late,
    output wire [2*V-1:0] mapped,
    output wire [V-1:0] face
);
    // Keep the acquisition cut for an instrument's late T/Y or MY face.
    // New rounds, including switch transitions, may arrive while waiting.
    localparam integer CW=32+2+2+3+G;
    wire [CW-1:0] cut={position,on_loop,exiting,bank,phase};
    reg [CW-1:0] saved;
    reg waiting;
    always @(posedge clk) begin
        if(rst) waiting<=0;
        else if(source_ready) begin
            if(!waiting && !source_valid) saved<=cut;
            waiting<=!source_valid;
        end
    end
    wire [31:0] cut_position;
    wire [1:0] cut_loop,cut_exit;
    wire [2:0] cut_bank;
    wire [G-1:0] cut_phase;
    assign {cut_position,cut_loop,cut_exit,cut_bank,cut_phase}=waiting ? saved : cut;

    for(genvar r=0;r<4;r=r+1) begin: lane
        localparam integer SIDE=r/2;
        localparam integer BASE=(r==0 ? 0 : r==1 ? NF : 2*NF+2+(r==3 ? ND : 0))*B;
        localparam integer L=(SIDE==0 ? NF : ND)*B;
        localparam integer LOOP=(2*NF+SIDE)*B;
        // W5,W6 precede W0 on the physical ring. This puts the empty
        // stretch between W4 and W5, outside a single contiguous window.
        localparam integer PREFIX=r==1 ? 2*B : 0;
        localparam integer PORT=r==1 ? 0 : 5*B;

        function automatic [K-1:0] project(
            input [L-1:0] data, input [B-1:0] port_data,
            input integer displacement, input using_loop, divert,
            input integer panel, offset, half
        );
            reg [2*L-1:0] ring;
            reg [K-1:0] window;
            reg [2*B-1:0] through;
            reg [2*K-1:0] decoder;
            integer first,advance,start;
            begin
                // Contraction uses t and expansion uses t+1. Each
                // column carries P bits at doubled lattice spacing.
                ring={data,data};
                first=((displacement+half)>>1)*P-PREFIX;
                if(first<0) first=first+L;
                window=ring[first+:K];
                advance=((offset+half)>>1)*P;
                if((r==1 || r==2) && using_loop) begin
                    // Cut the loop at its wrap and splice in main panel
                    // 1. At the last outgoing cut advance==B, so the
                    // entire expansion is already on the main strip.
                    through={divert ? data[B+:B] : port_data,port_data};
                    window[PORT+:B]=through[advance+:B];
                end
                decoder={window,window};
                start=K+PREFIX-panel*B-advance;
                if(start>=K) start=start-K;
                project=decoder[start+:K];
            end
        endfunction

        wire [L-1:0] old=physical[BASE+:L],newer=physical[M+BASE+:L];
        wire [B-1:0] old_port=physical[LOOP+:B],new_port=physical[M+LOOP+:B];
        wire [15:0] pos=position[16*SIDE+:16];
        reg [K-1:0] a,b,c;
        always @* begin
            if({old,old_port}==0) a=0;
            else a=project(old,old_port,pos,on_loop[SIDE],exiting[SIDE],bank,phase,0);
            if({newer,new_port}==0) b=0;
            else b=project(newer,new_port,pos,on_loop[SIDE],exiting[SIDE],bank,phase,1);
            if(source_ready && source_valid)
                c=project(late[BASE+:L],late[LOOP+:B],cut_position[16*SIDE+:16],
                          cut_loop[SIDE],cut_exit[SIDE],cut_bank,cut_phase,0);
            else c=0;
        end
        assign mapped[r*K+:K]=a;
        assign mapped[V+r*K+:K]=b;
        assign face[r*K+:K]=c;
    end
endmodule
