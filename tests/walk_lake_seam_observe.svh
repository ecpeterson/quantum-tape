// Protected side of the physical acquisition boundary. There are three
// copies of the resident layer instruction. No Python commands, gate
// enables, offsets, or decoded geometry are sent to the seam rings.
localparam integer SG=$clog2(PITCH), SB=D+1, SH=328;
reg seam_extra=0;
wire seam_clk=clk || seam_extra;
reg [SG:0] seam_span=1;
wire seam_step=row_valid && accepting && !probe;
wire [2:0] seam_isolated,seam_bank;
wire [SG-1:0] seam_phase;
wire seam_open,seam_split,seam_guard,seam_last,seam_odd;
wire [27:0] seam_zz,seam_xx;
wire [28*SB-1:0] bridge_x,bridge_z;
wire [27:0] live,init_x,init_z,read_x,read_z;
wire st_valid,gate_issue;
wire [1:0] st_kind;
wire [4:0] st_addr;
wire [SG-1:0] st_phase,st_tick;
wire [SG:0] max_span;
wire [5*6*PIN_BITS-1:0] gate_words;
`ifdef WALK_LAKE_FLYBY
wire [31:0] position;
wire contact;
`ifdef WALK_LAKE_CULTIVATION_BENCH
`include "walk_lake_cultivator_cosim.svh"
`else
wire [PIN_BITS-1:0] connected_pins=pins;
`endif
walk_lake_flyby_pins #(.D(D),.NF(NF),.ND(ND)) aperture(
    .clk(clk),.rst(rst),.source_ready(source_ready),.source_valid(source_valid),
    .position(position),.bank(seam_bank),.phase(seam_phase),
    .physical(connected_pins),.late(reader_face),.mapped(mapped),.face(face)
);
`elsif WALK_LAKE_TURNOUT
wire [31:0] position;
wire [1:0] on_loop,exiting;
walk_lake_turnout_pins #(.D(D),.NF(NF),.ND(ND)) aperture(
    .clk(clk),.rst(rst),.source_ready(source_ready),.source_valid(source_valid),
    .position(position),.on_loop(on_loop),.exiting(exiting),.bank(seam_bank),.phase(seam_phase),
    .physical(pins),.late(reader_face),.mapped(mapped),.face(face)
);
`elsif WALK_LAKE_STRIPS
wire [63:0] strip_pos;
wire [3:0] strip_walk;
wire [1:0] st_row;
wire [15:0] st_x;
walk_lake_strip_pins #(.D(D),.NF(NF),.NW(NW),.ND(ND),.NV(NV)) aperture(
    .clk(clk),.rst(rst),.source_ready(source_ready),.source_valid(source_valid),
    .position(strip_pos),.walk(strip_walk),.bank(seam_bank),.phase(seam_phase),
    .physical(pins),.late(reader_face),.mapped(mapped),.face(face)
);
`else
assign mapped=pins;
assign face=reader_face;
`endif
integer gate_log=0;
string gate_path;
initial if($value$plusargs("gate_log=%s",gate_path)) begin
    gate_log=$fopen(gate_path,"w");
    if(!gate_log) $fatal(1,"gate stream cannot open");
end
`ifdef WALK_LAKE_FLYBY
walk_lake_flyby_emitter #(.D(D),.SLOT(SH),.NF(NF),.ND(ND),.DATA_PHASE(DATA_PHASE)) seams(
    .position(position),.contact(contact),
`elsif WALK_LAKE_TURNOUT
walk_lake_turnout_emitter #(.D(D),.SLOT(SH),.NF(NF),.ND(ND)) seams(
    .position(position),.on_loop(on_loop),.exiting(exiting),
`elsif WALK_LAKE_STRIPS
walk_lake_strip_emitter #(.D(D),.SLOT(SH),.NF(NF),.NW(NW),.ND(ND),.NV(NV)) seams(
    .position(strip_pos),.walk(strip_walk),.st_row(st_row),.st_x(st_x),
`else
walk_lake_emitter #(.D(D),.SLOT(SH)) seams(
`endif
    .live(live),.init_x(init_x),.init_z(init_z),.read_x(read_x),.read_z(read_z),
    .st_valid(st_valid),.st_kind(st_kind),.st_addr(st_addr),.st_phase(st_phase),.st_tick(st_tick),
    .max_span(max_span),.issue(gate_issue),.gates(gate_words),
    .clk(seam_clk),.rst(rst),.step(seam_step),.layers(seam_layers),
`ifdef WALK_LAKE_SEAM_SKIP
    .span(seam_span),
`endif
    .excluded(seam_excluded),.inhibit(seam_inhibit),
    .isolated(seam_isolated),.ready(seam_ready),.opening(seam_open),
    .split(seam_split),.guard(seam_guard),.guard_last(seam_last),.fault(seam_fault),
    .phase(seam_phase),.bank(seam_bank),.zz(seam_zz),.xx(seam_xx)
);
walk_lake_seam_sites #(.D(D)) bridges(
    .phase(seam_phase),.zz(seam_zz),.xx(seam_xx),.opening(seam_open),.split(seam_split),
    .odd(seam_odd),.x_sites(bridge_x),.z_sites(bridge_z)
);

// Derive expected coordinates independently from the absolute number
// of acquired rounds and the original, unshifted logical addresses.
integer tape_t=0,join_t=-2*SH,hold_ticks=SH,guard_ticks=SH;
reg [95:0] join_ops;
integer join_count;
task automatic check_seams;
    integer age,m,a,b,physical,u,j,odd,X,Y,site;
    reg [27:0] z,x;
    reg [28*SB-1:0] expected_x,expected_z;
    begin
        age=tape_t-join_t;
        if({seam_fault,gate_issue,seam_open,seam_split,seam_guard,seam_last}!==
            {1'b0,1'b1,age==0,age==hold_ticks-1,age>=hold_ticks && age<hold_ticks+guard_ticks,age==hold_ticks+guard_ticks-1} ||
            (age<hold_ticks+guard_ticks && seam_ready) ||
            seam_bank!==tape_t/PITCH%7 || seam_phase!==tape_t%PITCH)
            $fatal(1,"physical surgery calendar mismatch at %0d",tape_t);
`ifdef WALK_LAKE_FLYBY
        if(position[15:0]!==tape_t%(NF*PITCH) ||
                position[31:16]!==(tape_t+DATA_PHASE*PITCH)%(ND*PITCH))
            $fatal(1,"bad position at %0d",tape_t);
        if(contact!==(hold_ticks==PITCH && age<PITCH)) $fatal(1,"wrong port at %0d",tape_t);
`elsif WALK_LAKE_TURNOUT
        if(position[15:0]!==tape_t%(NF*PITCH) || position[31:16]!==tape_t%(ND*PITCH))
            $fatal(1,"bad position at %0d",tape_t);
`endif
        z=0; x=0;
        expected_x=0; expected_z=0;
        if(age<hold_ticks) for(m=0;m<join_count;m=m+1) begin
            a=join_ops[12*m+:5]; b=join_ops[12*m+5+:5];
            physical=7*(a/7)+(tape_t/PITCH+a%7)%7;
            if(a/7==b/7) z[physical]=1; else x[physical]=1;
            if(age==0 || age==hold_ticks-1) begin
                // Incoming origin at reset, translated origin at read.
                u=tape_t+(age==hold_ticks-1);
                odd=u%2;
                for(j=0;j<D;j=j+1) begin
                    X=(PITCH*(a%7)+u+(a/7==b/7 ? 2*D+1 : 2*j+1))%(7*PITCH);
                    Y=PITCH*(a/7)+odd+(a/7==b/7 ? 2*j+1 : 2*D+1);
                    site=(Y/PITCH)*7*SB+X/2;
                    if(a/7==b/7) expected_x[site]=1;
                    else expected_z[site]=1;
                end
            end
        end
        if(x!==seam_xx || z!==seam_zz || bridge_x!==expected_x || bridge_z!==expected_z ||
              ((age==0 || age==hold_ticks-1) && seam_odd!==odd[0]))
            $fatal(1,"wrong enabled bridge at %0d",tape_t);
        if(service && (seam_open || seam_split || seam_last))
            $fdisplay(service,"seam %0d %0d %0d %0d %0d %0d %07h %07h",tape_t,
                seam_open,seam_split,seam_last,seam_bank,seam_phase,seam_zz,seam_xx);
    end
endtask

// Never count delivery of a delayed row as new motion. Issue and the
// final acquisition in a compressed interval use the ordinary clock.
// Expand earlier steps without changing decoder timing or pins.
task automatic seam_edge;
    integer n,age,k;
    begin
        #1;
`ifdef WALK_LAKE_CULTIVATION_BENCH
        if(rst || cultivation_start) station_pulse();
`endif
        if(rst || layer_start) begin
            if(!rst) begin
                if(!seam_ready || seam_step || tape_t!==now)
                    $fatal(1,"physical schedule not ready at layer issue %0d",now);
                if(kind==1) begin
                    join_ops=ops; join_count=count; join_t=tape_t;
`ifdef WALK_LAKE_FLYBY
                    hold_ticks=(ops[4:0]==12 && ops[9:5]==19) ? PITCH : SH;
`ifdef WALK_LAKE_FAST
                    guard_ticks=(count<=2 && ops[95]) ? SH/2 : SH;
`ifdef WALK_LAKE_SHORT_SPLIT
                    if(hold_ticks!=PITCH) guard_ticks=SH/2;
`endif
                    if(hold_ticks==PITCH && guard_ticks!=SH) $fatal(1,"short Bell guard");
`endif
                    if(hold_ticks==PITCH && (count!=1 || (tape_t+6*PITCH)%(NF*PITCH)!=0 ||
                            (tape_t+(5+DATA_PHASE)*PITCH)%(ND*PITCH)!=0))
                        $fatal(1,"misaligned W5/D5 acquisition %0d",tape_t);
`endif
                end
            end
        end else if(seam_step) begin
`ifdef WALK_LAKE_FLYBY
            if(service && |connected_pins)
                $fdisplay(service,"pins %0d %0h %0h",tape_t,connected_pins,mapped);
`elsif WALK_LAKE_TURNOUT
            if(service && |pins) $fdisplay(service,"pins %0d %0h %0h",tape_t,pins,mapped);
`endif
            n=row_count;
            if(service && tape_t!=now)
                $fdisplay(service,"ahead %0d %0d",tape_t,now);
            while(n>0) begin
                check_seams();
                k=1;
`ifdef WALK_LAKE_SEAM_SKIP
                // A compressed empty row can span many pitch transfers
                // on the decoder side. Keep every transfer, reset, split
                // and guard transition explicit on the physical side.
                k=max_span;
                if(k>n) k=n;
`endif
`ifndef WALK_LAKE_DESCRIPTOR_ONLY
                k=1;
`endif
                if(k<1) $fatal(1,"empty instruction run");
                seam_span=k;
`ifdef WALK_LAKE_CULTIVATION_BENCH
                station_acquire(tape_t,k);
`endif
                if(gate_log) begin
                    $fwrite(gate_log,"%0d %0d %h %h %h %h %h %h %h %b %b %0d %0d %0d %0d",
                        tape_t,k,live,seam_zz,seam_xx,init_x,init_z,read_x,read_z,
                        seam_open,seam_split,st_valid?st_kind+1:0,st_addr,st_phase,st_tick);
`ifdef WALK_LAKE_FLYBY
                    $fwrite(gate_log," %08h %b",position,contact);
`elsif WALK_LAKE_TURNOUT
                    $fwrite(gate_log," %08h %h %h",position,on_loop,exiting);
`elsif WALK_LAKE_STRIPS
                    $fwrite(gate_log," %016h %h %0d %0d",strip_pos,strip_walk,st_row,st_x);
`endif
`ifndef WALK_LAKE_DESCRIPTOR_ONLY
`ifdef WALK_LAKE_CULTIVATION_BENCH
                    $fwrite(gate_log," %h",combined_gates);
`else
                    $fwrite(gate_log," %h",gate_words);
`endif
`endif
                    $fdisplay(gate_log,"");
                end
                if(n>k) begin
                    #1 seam_extra=1;
                    #1 seam_extra=0;
                end
                tape_t=tape_t+k; n=n-k;
            end
        end
        if(!rst && seam_fault) $fatal(1,"seam interlock at %0d",tape_t);
        if(!rst && (dut.state==dut.CLOSE || probe) && !seam_ready)
            $fatal(1,"seam guard not complete at %0d",tape_t);
    end
endtask
