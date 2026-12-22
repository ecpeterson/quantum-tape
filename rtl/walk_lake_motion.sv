// One copy of the physical patch calendar. Coordinates are panel
// addresses at acquisition, independent of decoder service and FIFO drain.
// At a pitch edge the masks rotate one panel east. Station addresses are
// fixed at the launch output cut or the start of the stationary read.
module walk_lake_lifetimes #(
    parameter integer D=7, SLOT=328,
    parameter [27:0] INPUTS=28'h007c000, // live inputs D0 through D4
    localparam integer P=2*D+2,G=$clog2(P),H=$clog2(2*SLOT+P+1),
    localparam integer W=1+5*28+2+H+2+5+G
) (
    input wire clk,rst,step,
    input wire [G:0] delta,
    input wire [102:0] layer,
    input wire [2:0] bank,
    input wire [G-1:0] phase,
    output wire [W-1:0] state
);
    reg invalid;
    reg [27:0] present,members,x_basis,station,restart;
    reg [1:0] kind,st_kind;
    reg [H-1:0] left;
    reg [4:0] st_addr;
    reg [G-1:0] st_phase;
    assign state={invalid,present,members,x_basis,station,restart,kind,left,
                  st_kind,st_addr,st_phase};

    function automatic [27:0] east(input [27:0] m);
        integer r;
        for(r=0;r<28;r=r+7) east[r+:7]={m[r+:6],m[r+6]};
    endfunction
    function automatic integer place(input integer q,input integer off);
        place=q/7*7+(q%7+off)%7;
    endfunction
    wire issue=layer[102];
    wire [1:0] form=layer[101:100];
    wire [3:0] count=layer[99:96];
    wire [95:0] ops=layer[95:0];
`ifdef WALK_LAKE_FAST
    wire compact;
    walk_lake_timing timing(.kind(form),.count(count),.ops(ops),.compact(compact));
    // The launch circuit ends at the walking birth. A stationary Y
    // measurement still starts one whole slot after a read issue.
    wire [9:0] lead=form==0 ? P : SLOT;
`else
    wire compact=0;
    localparam integer lead=SLOT;
`endif

    integer i,a,b,u,x;
    reg [27:0] select_m,select_x,select_s,select_r,attach;
    reg [4:0] anchor;
    reg [1:0] instrument;
    reg malformed;
    always @* begin
        select_m=0; select_x=0; select_s=0; select_r=0; attach=0;
        anchor=0; instrument=0;
        a=0; b=0; u=0; x=0;
        malformed=count==0 || count>8 || form==3;
        if(issue) for(i=0;i<8;i=i+1) if(i<count) begin
            a=ops[12*i+:5]; b=ops[12*i+5+:5]; u=ops[12*i+10+:2];
            x=place(a,bank);
            if(a>=28 || select_m[x] || present[x]!=(form!=0)) malformed=1;
            else if(form==1) begin
                // The seam track separately validates adjacency and use.
                if(b>=28 || !present[place(b,bank)]) malformed=1;
            end else begin
                select_m[x]=1;
                if(u==1) select_x[x]=1;
                if(form==2 && b[0]) select_r[x]=1;
                if(form==0 && b!=0) begin
                    // Only the F0 marker is a pre-existing input at
                    // this cut. It never activates a launch appliance.
                    if(a!=0 || u!=2 || b!=1) malformed=1;
                    attach[x]=1;
                end else if(u>=2) begin
                    if(|select_s || (form==2 && u!=3)) malformed=1;
                    select_s[x]=1;
                    instrument=form==2 ? 2 : u-2;
                    anchor=place(x,(phase+lead)/P);
                    if((phase+lead)%2) malformed=1;
                end
            end
        end
        // No walking patch may traverse the fixed appliance footprint.
        if(form==0 && |(east(select_s) & present)) malformed=1;
        if(form==2 && |(east(present & ~select_m) & select_s)) malformed=1;
    end

    wire hop=phase+delta==P;
    wire extended=kind==2 && |station && |restart;
    wire retire=kind==2 && left==SLOT+1+(extended ? P : 0);
    wire [27:0] born=left==SLOT ? (kind==0 ? members : restart) : 28'd0;
    wire [27:0] survivors=(present | born) & ~(retire ? members : 28'd0);
    always @(posedge clk) begin
        if(rst) begin
            invalid<=0; present<=INPUTS; members<=0; x_basis<=0; station<=0; restart<=0;
            kind<=0; left<=0; st_kind<=0; st_addr<=0; st_phase<=0;
        end else if(issue) begin
            if(step || left!=0 || malformed) invalid<=1;
            else begin
                kind<=form;
                present<=present | attach;
                members<=select_m & ~attach;
                x_basis<=select_x; station<=select_s; restart<=select_r;
                st_kind<=instrument; st_addr<=anchor; st_phase<=(phase+lead)%P;
                if(form==0) left<=SLOT+(|select_s ? lead : 0);
                else if(compact) left<=SLOT+SLOT/2;
`ifdef WALK_LAKE_FLYBY
                else if(form==1 && count==1 && ops[11:0]==12'h66c) left<=P+SLOT;
`endif
                else left<=2*SLOT+((|select_s && |select_r) ? P : 0);
            end
        end else if(step) begin
            present<=hop ? east(survivors) : survivors;
            if(left!=0) left<=left-delta;
            if(hop) begin
                members<=east(members); x_basis<=east(x_basis);
                station<=east(station); restart<=east(restart);
            end
        end
    end
endmodule

// Physical descriptor for one walking comparison. It is stable while
// step is low, including during a stall at a read, reset, wrap or split.
// Unaddressed live patches continue their memory rounds. Diagnostic
// probes have step low and never consume physical gates.
module walk_lake_motion #(
    parameter integer D=7, SLOT=328,
    parameter [27:0] INPUTS=28'h007c000,
    localparam integer P=2*D+2,G=$clog2(P),H=$clog2(2*SLOT+P+1),
    localparam integer W=1+5*28+2+H+2+5+G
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
    output wire [27:0] live,zz,xx,init_x,init_z,read_x,read_z,
    output wire st_valid,
    output wire [1:0] st_kind,
    output wire [4:0] st_addr,
    output wire [G-1:0] st_phase,st_tick,
    output reg [G:0] max_span
);
    wire [2:0] excluded_by_seam;
    wire seam_fault,seam_ready,joining,cutting,apart,last;
    wire [27:0] z_mark,x_mark;
    walk_lake_seam #(.D(D),.SLOT(SLOT)) seams(
        .clk(clk),.rst(rst),.step(step),.layers(layers),
`ifdef WALK_LAKE_SEAM_SKIP
        .span(span),
`endif
        .excluded(excluded),.inhibit(inhibit),.isolated(excluded_by_seam),
        .fault(seam_fault),.ready(seam_ready),.opening(joining),.split(cutting),
        .guard(apart),.guard_last(last),.phase(phase),.bank(bank),.zz(z_mark),.xx(x_mark)
    );
`ifdef WALK_LAKE_SEAM_SKIP
    wire [G:0] delta=span;
`else
    wire [G:0] delta=1;
`endif
    wire [W-1:0] trajectory[0:2];
    generate for(genvar i=0;i<3;i=i+1) begin: replica
        (* keep_hierarchy="yes", dont_touch="yes" *)
        walk_lake_lifetimes #(.D(D),.SLOT(SLOT),.INPUTS(INPUTS)) track(
            .clk(clk),.rst(rst),.step(step),.delta(delta),.layer(layers[103*i+:103]),
            .bank(bank),.phase(phase),.state(trajectory[i])
        );
    end endgenerate
    wire invalid;
    wire [27:0] present,members,x_basis,station,restart;
    wire [1:0] kind;
    wire [H-1:0] left;
    wire [2:0] pairs;
    wire [W-1:0] chosen;
    reg [2:0] bad;
    reg lost;
    walk_lake_control_vote #(.WIDTH(W)) endpoint(
        .a(trajectory[0]),.b(trajectory[1]),.c(trajectory[2]),
        .bad(bad|excluded_by_seam),.pairs(pairs),.word(chosen)
    );
    assign {invalid,present,members,x_basis,station,restart,kind,left,
            st_kind,st_addr,st_phase}=chosen;
    assign isolated=~{pairs[1]||pairs[2],pairs[0]||pairs[2],pairs[0]||pairs[1]};
    assign fault=lost || seam_fault || !(|pairs) || invalid;
    always @(posedge clk) begin
        if(rst) begin bad<=0; lost<=0; end
        else begin bad<=isolated; lost<=fault; end
    end

    wire permit=!rst && !fault;
    assign ready=seam_ready && permit && left==0;
    assign opening=permit && joining;
    assign split=permit && cutting;
    assign guard=permit && apart;
    assign guard_last=permit && last;
    assign zz=permit ? z_mark : 28'd0;
    assign xx=permit ? x_mark : 28'd0;

    wire extended=kind==2 && |station && |restart;
    wire [H-1:0] boundary=SLOT+(extended ? P : 0);
    wire retire=kind==2 && left==boundary+1;
    wire [27:0] born=left==SLOT ? (kind==0 ? members : restart) : 28'd0;
    assign live=permit ? present | born : 28'd0;
    assign init_x=permit && kind==0 ? born & x_basis : 28'd0;
    assign init_z=permit ? born & ~(kind==0 ? x_basis|station : 28'd0) : 28'd0;
    assign read_x=permit && retire ? members & x_basis : 28'd0;
    assign read_z=permit && retire ? members & ~(x_basis|station) : 28'd0;

    wire [H-1:0] start_at=kind==2 ? boundary : SLOT+(st_kind==0 ? D+1 : P);
    wire [H-1:0] end_at=kind==2 ? boundary-P : SLOT;
    assign st_valid=permit && |station && left<=start_at && left>end_at;
    assign st_tick=st_valid ? start_at-left : 0;

    // Number of consecutive rows expressible by this descriptor and
    // a monotonically increasing phase. Even compressed simulation keeps
    // every launch, readout, split and transfer edge observable.
    always @* begin
        max_span=P-phase;
        if(left!=0 && left<max_span) max_span=left;
        if(kind==1 && left>SLOT+1 && left-SLOT-1<max_span)
            max_span=left-SLOT-1;
`ifdef WALK_LAKE_FAST
        // A compact joint can reach its cut with SLOT/2 rows left.
        // Also stopping here on long guards is harmless.
        if(kind==1 && left>SLOT/2+1 && left-SLOT/2-1<max_span)
            max_span=left-SLOT/2-1;
`endif
        if(kind==1 && left>1 && left-1<max_span) max_span=left-1;
        if(kind==2 && left>boundary+1 && left-boundary-1<max_span)
            max_span=left-boundary-1;
        if(kind==0 && |station && left>start_at && left-start_at<max_span)
            max_span=left-start_at;
        if(opening || split || guard_last || retire || |born || st_valid || !permit)
            max_span=1;
    end
`ifdef WALK_LAKE_SEAM_SKIP
    always @(posedge clk) if(!rst && step && (delta==0 || delta>max_span))
        $fatal(1,"skipped a physical instruction boundary");
`endif
endmodule
