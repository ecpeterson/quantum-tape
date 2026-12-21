// Rolling hierarchy for the distance-seven pair of rings. Supply the
// filter survivors once, with absolute positions {t,x,y}. Pulse start
// after the last push of each sweep. through is the last time of *stable*
// filter output, inclusive. No hits may arrive later for a closed row.
// Keep blocks and the geometry service stable through done. Only the last
// sweep asserts terminal. A fault invalidates the job and requires reset.
//
// Each core spans four aligned cells of width b=r/2. A hit can see a
// peer three cells away, then a competitor three cells beyond that. With
// cell alignment and graph padding reserve 7*b+2*floor(b/4) on each side:
// 7, 14 and 30 rows for r=2,4,8. The 51-row margin also spans the entire
// 56-column circumference in x, so this upper engine is shared.
//
// Solve only if a new hit matures. An old hit retained in the overlap is
// an *input* again even if erased in an earlier sweep. Pay a winning mask
// exactly once, when the first hit of its group crosses the frontier.
module walk_pair_window_boxes #(
    parameter integer CAP=64,
    localparam integer C=$clog2(CAP+1), A=CAP>1 ? $clog2(CAP) : 1
)(
    input wire clk,rst,push,start,terminal,
    input wire [27:0] hit,
    input wire [47:0] hit_pos,
    input wire [15:0] through,
    input wire [8:0] blocks,
    output wire req,
    output wire [2:0] op,
    output wire [27:0] vid,
    output wire [15:0] idx,
    input wire ack,
    input wire [27:0] resolved,
    input wire [47:0] pos,
    input wire [133:0] item,
    input wire last,empty,
    output wire win,done,fault,
    output wire [15:0] radius,
    output reg [15:0] pending,
    output wire [47:0] key,
    output wire [223:0] members,
    output wire [31:0] owners,
    output wire [55:0] masks,
    output wire [15:0] occupancy
);
    localparam [16:0] MARGIN=51;
    localparam [3:0] LOAD=0, CHECK=1, FEED=2, KICK=3, SOLVE=4, READ=5,
        FIND=6, REPORT=7, CELL=8, PEER=9, COMPACT=10, FINISH=11, FAIL=12, NEXT=13;
    reg [3:0] state;
    reg [75:0] rows [0:CAP-1];
    reg [C-1:0] count,cursor,write_at,checked;
    reg [CAP-1:0] claimed;
    reg [16:0] frontier,stop_at;
    reg [15:0] cut;
    reg have_cut,drain;
    // Between sweeps frontier points to the first unretired row. During
    // a sweep, this engine owns the half-open band [frontier,stop_at).
    wire [16:0] after_cut={1'b0,through}+1'b1;
    wire [A-1:0] slot=cursor[A-1:0];
    wire [75:0] row=rows[slot];
    wire [16:0] t={1'b0,row[75:60]};
    wire mature=t>=frontier && t<stop_at;
    assign occupancy=16'(count);
    assign fault=state==FAIL;
    assign done=state==FINISH || fault;

    wire solver_win,solver_done,solver_fault;
    wire [15:0] solver_radius;
    wire [47:0] solver_key;
    wire [223:0] solver_members;
    wire [31:0] solver_owners;
    wire [55:0] solver_masks;
    walk_pair_grid_boxes #(.CAP(CAP)) hierarchy(
        .clk(clk),.rst(state!=FEED && state!=KICK && state!=SOLVE || rst),
        .start(state==KICK),.push(state==FEED),.hit(row[27:0]),
        .period(10'd56),.levels(4'd3),.through(cut),.blocks(blocks),
        .req(req),.op(op),.vid(vid),.idx(idx),.ack(ack),.resolved(resolved),
        .pos(pos),.item(item),.last(last),.empty(empty),
        .win(solver_win),.done(solver_done),.fault(solver_fault),
        .radius(solver_radius),.pending(),.key(solver_key),
        .members(solver_members),.owners(solver_owners),.masks(solver_masks)
    );

    // Buffer the disjoint winners so a single row read per clock suffices
    // for membership, ownership, pending-cell deduplication and compaction.
    reg [375:0] queue [0:CAP-1];
    reg [C-1:0] emitted,winners;
    reg [375:0] group;
    assign {radius,key,members,owners,masks}=group;
    reg older,owned;
    wire [7:0] matches_id;
    for(genvar k=0;k<8;k=k+1)
        assign matches_id[k]=members[28*k+:28]==row[27:0];
    assign win=state==REPORT && owned && !older;

    // A final unresolved 4x4x4 cell may straddle a retirement cut. Count
    // it on the sweep owning its first surviving hit in (t,x,y,id) order.
    reg [75:0] anchor;
    reg [C-1:0] resume_at;
    reg duplicate;
    wire prior=!claimed[slot] && row<anchor &&
                row[75:62]==anchor[75:62] && row[59:46]==anchor[59:46] &&
                row[43:30]==anchor[43:30];
    always @(posedge clk) begin
        if(rst) begin
            state<=LOAD;
            count<=0;
            cursor<=0;
            frontier<=0;
            pending<=0;
            have_cut<=0;
            drain<=0;
        end else if((push || start) && (state!=LOAD || drain || (push && start)))
            state<=FAIL;
        else case(state)
            LOAD: if(push) begin
                if(count>=C'(CAP) || hit[19:0]==0 || hit_pos[31:16]>=56 ||
                   (have_cut && hit_pos[47:32]<=cut)) state<=FAIL;
                else begin
                    rows[count[A-1:0]]<={hit_pos,hit};
                    count<=count+1'b1;
                end
            end else if(start) begin
                if(have_cut && through<cut) state<=FAIL;
                else begin
                    cut<=through;
                    have_cut<=1;
                    drain<=terminal;
                    stop_at<=terminal ? after_cut : after_cut>MARGIN ? after_cut-MARGIN : 0;
                    checked<=0;
                    cursor<=0;
                    claimed<=0;
                    emitted<=0;
                    winners<=0;
                    write_at<=0;
                    state<=count!=0 ? CHECK : FINISH;
                end
            end
            CHECK: begin
                if(t>{1'b0,cut}) state<=FAIL;
                else if(mature || cursor+1'b1==count) begin
                    cursor<=0;
                    state<=mature ? FEED : COMPACT;
                end else cursor<=cursor+1'b1;
            end
            FEED: begin
                // A mature candidate may have short-circuited CHECK.
                // The solver validates all positions against the ROM.
                if(cursor+1'b1==count) begin cursor<=0; state<=KICK; end
                else cursor<=cursor+1'b1;
            end
            KICK: state<=SOLVE;
            SOLVE: begin
                if(solver_fault) state<=FAIL;
                else if(solver_done) begin
                    cursor<=0;
                    if(checked!=count) state<=FAIL;
                    else state<=winners!=0 ? READ : CELL;
                end else if(solver_win) begin
                    if(winners>=count) state<=FAIL;
                    else begin
                        queue[winners[A-1:0]]<={solver_radius,solver_key,solver_members,
                                         solver_owners,solver_masks};
                        winners<=winners+1'b1;
                    end
                end else if(req && ack && op==0 && checked<count) begin
                    // The solver looks up each ID in arrival order first.
                    if(row!={pos,resolved}) state<=FAIL;
                    checked<=checked+1'b1;
                    if(checked+1'b1<count) cursor<=cursor+1'b1;
                end
            end
            READ: begin
                group<=queue[emitted[A-1:0]];
                emitted<=emitted+1'b1;
                owned<=0;
                older<=0;
                cursor<=0;
                state<=FIND;
            end
            FIND: begin
                if(cursor+1'b1==count) state<=REPORT;
                else cursor<=cursor+1'b1;
                if(|matches_id) begin
                    if(claimed[slot]) state<=FAIL;
                    claimed[slot]<=1;
                    if(t<frontier) older<=1;
                    if(mature) owned<=1;
                end
            end
            REPORT: begin
                cursor<=0;
                state<=emitted<winners ? NEXT : CELL;
            end
            // At least four intervening clocks for the packet serializer.
            NEXT: state<=READ;
            CELL: begin
                if(cursor==count) begin
                    write_at<=0;
                    cursor<=0;
                    state<=COMPACT;
                end else if(mature && !claimed[slot]) begin
                    anchor<=row;
                    resume_at<=cursor+1'b1;
                    cursor<=0;
                    duplicate<=0;
                    state<=PEER;
                end else cursor<=cursor+1'b1;
            end
            PEER: begin
                if(prior) duplicate<=1;
                if(cursor+1'b1==count) begin
                    cursor<=resume_at;
                    state<=CELL;
                    if(!prior && !duplicate) begin
                        if(&pending) state<=FAIL;
                        else pending<=pending+1'b1;
                    end
                end else cursor<=cursor+1'b1;
            end
            COMPACT: begin
                if(cursor==count) begin
                    count<=write_at;
                    state<=FINISH;
                end else begin
                    if(!drain && t+MARGIN>=stop_at) begin
                        rows[write_at[A-1:0]]<=row;
                        write_at<=write_at+1'b1;
                    end
                    cursor<=cursor+1'b1;
                end
            end
            FINISH: begin frontier<=stop_at; state<=LOAD; end
            default: state<=FAIL;
        endcase
    end
endmodule
