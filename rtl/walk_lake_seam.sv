// Independent, tape-clocked control of moving ZZ and XX surgery.
// One replica takes one layer issue from its copy of the sequencer.
// The only traffic on pitch changes is two bits per endpoint to its
// east neighbor. Neither decoder busy nor decoder time is an input.
module walk_lake_seam_track #(
    parameter integer D=7, SLOT=328,
    localparam integer PITCH=2*D+2, G=$clog2(PITCH), H=$clog2(2*SLOT+1)
) (
    input wire clk,rst,step,
`ifdef WALK_LAKE_SEAM_SKIP
    // Simulation only. The bench can abbreviate empty comparisons in
    // one pitch. No abbreviation crosses an event or a movement edge.
    input wire [G:0] span,
`endif
    input wire [102:0] layer,
    output reg [G-1:0] phase,
    output reg [2:0] bank,
    output reg [H-1:0] left,
    output reg [27:0] zz,xx,
    output reg invalid,short_guard
);
    wire issue=layer[102];
    wire [1:0] kind=layer[101:100];
    wire [3:0] count=layer[99:96];
    wire [95:0] ops=layer[95:0];
`ifdef WALK_LAKE_SEAM_SKIP
    wire [G:0] delta=span;
`else
    wire [G:0] delta=1;
`endif
`ifdef WALK_LAKE_FAST
    wire compact;
    walk_lake_timing timing(.kind(kind),.count(count),.ops(ops),.compact(compact));
`else
    wire compact=0;
`endif
    wire [H-1:0] after_split=short_guard ? SLOT/2 : SLOT;
`ifdef WALK_LAKE_FLYBY
    wire port_pair=count==1 && ops[11:0]==12'h66c;
    wire [H-1:0] full=(compact ? SLOT/2 : SLOT)+(port_pair ? PITCH : SLOT);
`else
    wire [H-1:0] full=2*SLOT;
`endif
    wire [G:0] next_phase={1'b0,phase}+delta;
    function automatic [27:0] east(input [27:0] m);
        integer r;
        for(r=0;r<28;r=r+7) east[r+:7]={m[r+:6],m[r+6]};
    endfunction

    // Decode the endpoints only at instruction issue. Use the location
    // of the first patch on this tape edge. Its second endpoint is
    // implicit in the chosen nearest-neighbor side.
    integer i,a,b,k;
    reg [27:0] z_mask,x_mask,used;
    reg malformed;
    always @* begin
        z_mask=0; x_mask=0; used=0;
        a=0; b=0; k=0;
        malformed=count==0 || count>8;
        if(issue && kind==1) for(i=0;i<8;i=i+1) if(i<count) begin
            a=ops[12*i+:5]; b=ops[12*i+5+:5];
            if(a>=28 || b>=28 || ops[12*i+11] || used[a] || used[b] ||
               b!=(ops[12*i+10] ? a+7 : (a%7==6 ? a-6 : a+1))) malformed=1;
            else begin
                used[a]=1; used[b]=1;
                k=a/7*7+(a%7+bank)%7;
                if(ops[12*i+10]) x_mask[k]=1;
                else z_mask[k]=1;
            end
        end
    end
    always @(posedge clk) begin
        if(rst) begin
            phase<=0; bank<=0; left<=0; zz<=0; xx<=0; invalid<=0; short_guard<=0;
        end else if(issue) begin
            if(step || left!=0 || kind==3 || (kind==1 && malformed))
                invalid<=1;
            else if(kind==1) begin
                left<=full; zz<=z_mask; xx<=x_mask; short_guard<=compact;
            end
        end else if(step) begin
            if(next_phase==PITCH) begin
                bank<=bank==6 ? 0 : bank+1'b1;
                phase<=0;
                zz<=east(zz); xx<=east(xx);
            end else phase<=next_phase[G-1:0];
            if(left!=0) left<=left-delta;
            // Clear both sets of markers immediately after the last
            // joined extraction, including a cut on a transfer edge.
            if(left==after_split+1) begin zz<=0; xx<=0; end
`ifdef WALK_LAKE_SEAM_SKIP
            if(delta==0 || next_phase>PITCH || (left!=0 && delta>left) ||
               (left>after_split+1 && left-delta<after_split+1) ||
`ifdef WALK_LAKE_FLYBY
               (left==SLOT+PITCH && |xx[13:7] && delta!=1) ||
`endif
               ((left==after_split+SLOT || left==after_split+1) && delta!=1))
                $fatal(1,"skipped a physical seam control edge");
`endif
        end
    end
endmodule

// A control rail is {layer_start,kind,count,ops}. All three come from the
// resident controllers. excluded and inhibit are the controller endpoint's
// sticky exclusion mask and its loss-of-quorum/error interlock.
// step is one physical walking comparison, including during FIFO fill.
// Hold it low for stalls, clocks between rounds and the stationary probe.
module walk_lake_seam #(
    parameter integer D=7, SLOT=328,
    localparam integer PITCH=2*D+2,G=$clog2(PITCH),H=$clog2(2*SLOT+1),
    localparam integer W=2+G+3+H+56
) (
    input wire clk,rst,step,
`ifdef WALK_LAKE_SEAM_SKIP
    input wire [G:0] span,
`endif
    input wire [308:0] layers,
    input wire [2:0] excluded,
    input wire inhibit,
    output wire [2:0] isolated,
    output wire fault,ready,opening,split,guard,guard_last,
    output wire [G-1:0] phase,
    output wire [2:0] bank,
    output wire [27:0] zz,xx
);
    // Vote complete trajectory words, including timing, so a damaged
    // endpoint cannot be paired with a different copy's time counter.
    wire [W-1:0] trajectory[0:2];
    generate for(genvar i=0;i<3;i=i+1) begin: replica
        wire [G-1:0] ph;
        wire [2:0] col;
        wire [H-1:0] n;
        wire [27:0] z,x;
        wire error,short;
        (* keep_hierarchy="yes", dont_touch="yes" *)
        walk_lake_seam_track #(.D(D),.SLOT(SLOT)) track(
            .clk(clk),.rst(rst),.step(step),.layer(layers[103*i+:103]),
`ifdef WALK_LAKE_SEAM_SKIP
            .span(span),
`endif
            .phase(ph),.bank(col),.left(n),.zz(z),.xx(x),.invalid(error),.short_guard(short)
        );
        assign trajectory[i]={error,short,ph,col,n,z,x};
    end endgenerate
    reg [2:0] bad;
    reg lost;
    wire [2:0] pairs;
    wire [H-1:0] left;
    wire [27:0] z_starts,x_starts;
    wire invalid,short_guard;
    wire [H-1:0] after_split=short_guard ? SLOT/2 : SLOT;
    wire [W-1:0] chosen;
    walk_lake_control_vote #(.WIDTH(W)) endpoint(
        .a(trajectory[0]),.b(trajectory[1]),.c(trajectory[2]),
        .bad(bad|excluded),.pairs(pairs),.word(chosen)
    );
    assign {invalid,short_guard,phase,bank,left,z_starts,x_starts}=chosen;
    assign isolated=~{pairs[1]||pairs[2],pairs[0]||pairs[2],pairs[0]||pairs[1]};
    assign fault=lost || inhibit || !(|pairs) || invalid;
    always @(posedge clk) begin
        if(rst) begin bad<=0; lost<=0; end
        else begin bad<=isolated; lost<=fault; end
    end

    wire permit=!rst && !fault;
    assign ready=permit && left==0;
`ifdef WALK_LAKE_FLYBY
    // W5 can only use the W-D gap in the standalone aligned joint.
    // The moving X mask identifies its first tick even after issue.
    assign opening=permit && (left==after_split+SLOT || (left==SLOT+PITCH && |x_starts[13:7]));
`else
    assign opening=permit && left==2*SLOT;
`endif
    assign split=permit && left==after_split+1;
    assign guard=permit && left!=0 && left<=after_split;
    assign guard_last=permit && left==1;
    assign zz=permit ? z_starts : 28'd0;
    assign xx=permit ? x_starts : 28'd0;
endmodule

// Decode the two moving flags at fixed physical panels. The active word
// of each panel is a column mask. On opening it selects bridge resets,
// on split it selects bridge readout on the translated (outgoing) data.
// ZZ uses d X-basis data qubits down one column. XX uses one Z-basis
// row covering d columns, possibly shared by adjacent panels.
// A doubled column is 2*bin + !odd. The d horizontal-bridge y sites
// are 2*i+1+odd, 0<=i<d. The vertical bridge is at y=odd ? 0 : 2*d+1.
module walk_lake_seam_sites #(
    parameter integer D=7,
    localparam integer P=D+1, G=$clog2(2*P)
) (
    input wire [G-1:0] phase,
    input wire [27:0] zz,xx,
    input wire opening,split,
    output wire odd,
    output wire [28*P-1:0] x_sites,z_sites
);
    wire [G:0] at={1'b0,phase}+split;
    assign odd=at[0];
    wire [P-1:0] column={{D{1'b0}},1'b1} << (at==0 ? D : (at-1)>>1);
    wire [2*P-1:0] stripe={{(P+1){1'b0}},{D{1'b1}}} << ((at+1)>>1);
    wire [27:0] along=odd ? {xx[20:0],7'b0} : xx;
    generate for(genvar i=0;i<28;i=i+1) begin: panel
        localparam integer WEST=i/7*7+(i+6)%7;
        wire use_x=at==0 ? zz[i] : zz[WEST];
        assign x_sites[P*i+:P]=(opening||split) && use_x ? column : {P{1'b0}};
        assign z_sites[P*i+:P]=!(opening||split) ? {P{1'b0}} :
            ({P{along[i]}} & stripe[0+:P]) | ({P{along[WEST]}} & stripe[P+:P]);
    end endgenerate
endmodule
