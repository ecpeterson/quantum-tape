// Resident two-ring hierarchy. Push the filter's unclaimed canonical IDs
// after rst, then pulse start. All coordinates, graph rows and adjacency
// signs come via the geometry service. Hold the descriptor table, through,
// period, levels and blocks fixed until done. A request retires on req & ack.
//
// Each winning strobe has up to eight canonical IDs (zero padding), four
// owner bytes and four corresponding XOR masks, low lane first. Subtract
// radius/2 from the t and y fields of key. pending counts DISTINCT cells at
// the last enabled level. Any overflow poisons the pass, including all its
// preceding commits. Pulse rst before the next pass.
module walk_pair_grid_boxes #(
    parameter integer CAP=256, V=12, E=15,
    localparam integer C=$clog2(CAP+1)
)(
    input wire clk, rst, start,
    input wire [9:0] period,
    input wire [15:0] through,
    input wire [8:0] blocks,
    input wire [3:0] levels,
    input wire push,
    input wire [27:0] hit,

    output wire req,
    output wire [2:0] op,
    output wire [27:0] vid,
    output wire [15:0] idx,
    input wire ack,
    input wire [27:0] resolved,
    input wire [47:0] pos,
    input wire [133:0] item,
    input wire last, empty,

    output wire win, done, fault,
    output reg [15:0] radius, pending,
    output wire [47:0] key,
    output wire [223:0] members,
    output reg [31:0] owners,
    output wire [55:0] masks
);
    localparam [4:0] IDLE=0, LOOK=1, INSERT=2, NEW=3, GROUP=4, RANGE=5,
        ENUM=6, MAP=7, EDGE=8, FOLLOW=9, ROW=10, BEGIN_JOB=11, RUN=12,
        STOP=13, FAIL=14;
    reg [4:0] state;
    reg [3:0] level;
    reg [C-1:0] total, cursor, insertion, forwarded;
    // Sort all pending hits by (t,x,y,id). When a scale completes the
    // leftovers are already in that order at the front of the same RAM.
    reg [75:0] queue [0:CAP-1];
    reg [75:0] entry;
    wire [75:0] front=queue[cursor];
    wire [75:0] previous=queue[insertion-1'b1];

    reg [3:0] count, slot;
    reg [27:0] ids [0:7];
    reg [47:0] sites [0:7];
    reg [V-1:0] pointers [0:7];
    reg [7:0] mapped, survived;
    reg [15:0] low_t, high_t, recent;
    wire [15:0] margin=2*radius-1+(radius>>3);
    wire [15:0] b=radius>>1;
    reg [8:0] block_no;
    reg [27:0] current, final_id;
    reg [V-1:0] vertices, source;
    reg [E-1:0] arcs, first_arc;
    reg [15:0] offset;
    reg [2:0] lanes;

    // Give vertices dense indices in ascending canonical ID order so
    // walk_pair_boxes can still break ties on the minimum vertex. Slot
    // zero is the open boundary. Buckets use exact tags and collision
    // chains, never a truncated detector as the identity.
    reg [27:0] tag [0:(1<<V)-1];
    reg [47:0] xyz [0:(1<<V)-1];
    reg [V-1:0] bucket [0:(1<<V)-1], chain [0:(1<<V)-1];
    function automatic [V-1:0] hash_id(input [27:0] v);
        hash_id = v ^ (v>>V) ^ (v>>(2*V));
    endfunction

    assign req=state==LOOK || (state==RANGE && block_no<blocks) ||
               state==ENUM || state==EDGE;
    assign op=state==RANGE ? 5 : state==EDGE ? 4 : 0;
    assign vid=state==LOOK ? front[27:0] :
               state==RANGE ? {block_no[7:0],4'b0,low_t} :
               state==ENUM ? current : state==EDGE ? tag[source] : 0;
    assign idx=state==RANGE ? high_t : state==EDGE ? offset : 0;

    // Save an arc only on a collision. An old bucket from an earlier
    // image can be ignored unless its index is valid in this image and
    // the current tag hashes to that bucket. Every re-used index has
    // already been inserted into its own bucket before it can be read.
    reg [27:0] saved_dest;
    reg [21:0] saved_label;
    reg saved_last;
    reg [V-1:0] link;
    wire [27:0] dest=state==FOLLOW ? saved_dest : item[27:0];
    wire [21:0] signed_owner=state==FOLLOW ? saved_label : item[133:112];
    wire [7:0] owner=signed_owner[21:14];
    wire final_edge=state==FOLLOW ? saved_last : last;
    wire [V-1:0] bucket_addr=hash_id(state==ENUM ? current : dest);
    wire [V-1:0] head=bucket[bucket_addr];
    wire [V-1:0] candidate=state==FOLLOW ? link : head;
    wire [27:0] candidate_tag=tag[candidate];

    function automatic [15:0] gap(input [15:0] a,z);
        gap=a>z ? a-z : z-a;
    endfunction

    function automatic spatial(input [47:0] p,q,input [15:0] m,input [9:0] wrap);
        reg [15:0] dx;
        begin
            dx=gap(p[31:16],q[31:16]);
            spatial=gap(p[47:32],q[47:32])<=m && gap(p[15:0],q[15:0])<=m &&
                    (dx<=m || wrap-dx<=m);
        end
    endfunction

    reg [1:0] wr;
    reg [E-1:0] addr, a, z;
    reg [V-1:0] target;
    reg [47:0] point;
    reg [55:0] label;
    wire job_done, job_win, job_pending, job_error;
    wire [7:0] slots;
    wire [15:0] full_period={6'b0,period};
    walk_pair_boxes #(.N(8),.W(56),.V(V),.E(E)) solver(
        .clk(clk), .rst(rst || state==NEW), .start(state==BEGIN_JOB),
        .wr(wr), .addr(addr), .a(a), .z(z), .target(target), .point(point),
        .label(label), .period(full_period), .b(b), .count(count),
        .done(job_done), .win(job_win), .pending(job_pending), .error(job_error),
        .key(key), .delta(masks), .slots(slots), .proposal(), .visit()
    );
    assign win=state==RUN && job_win;
    assign done=state==STOP || state==FAIL;
    assign fault=state==FAIL;
    for (genvar g=0;g<8;g=g+1)
        assign members[28*g+:28]=slots[g] ? ids[g] : 0;

    always @(posedge clk) begin : scheduler
        integer i;
        reg found, walk_chain, duplicate;
        reg [2:0] lane, k;
        reg [47:0] cell_mask;
        wr<=0;
        if (rst) begin
            state<=IDLE;
            total<=0;
            pending<=0;
            radius<=2;
            level<=1;
            cursor<=0;
            forwarded<=0;
        end else if ((push || start) && state!=IDLE) state<=FAIL;
        else case(state)
            IDLE: begin
                if (push) begin
                    if (total>=CAP || !hit || start) state<=FAIL;
                    else begin
                        queue[total]<={48'b0,hit};
                        total<=total+1'b1;
                    end
                end else if (start) begin
                    if (!period || !levels || levels>7 || blocks>256) state<=FAIL;
                    else state<=total==0 ? STOP : LOOK;
                end
            end
            LOOK: if (ack) begin
                if (empty || resolved!=vid || pos[47:32]>through || pos[31:16]>=period)
                    state<=FAIL;
                else begin
                    entry<={pos,resolved};
                    insertion<=cursor;
                    state<=INSERT;
                end
            end
            INSERT: begin
                if (insertion!=0 && previous==entry) state<=FAIL;
                else if (insertion!=0 && previous>entry) begin
                    queue[insertion]<=previous;
                    insertion<=insertion-1'b1;
                end else begin
                    queue[insertion]<=entry;
                    if (cursor+1'b1<total) begin
                        cursor<=cursor+1'b1;
                        state<=LOOK;
                    end else begin
                        cursor<=0;
                        state<=NEW;
                    end
                end
            end
            NEW: begin
                count<=0;
                block_no<=0;
                vertices<=0;
                arcs<=0;
                first_arc<=0;
                source<=1;
                slot<=0;
                offset<=0;
                lanes<=0;
                owners<=0;
                mapped<=0;
                survived<=0;
                if (4*radius>period || (full_period & (b-1'b1))!=0) state<=FAIL;
                else state<=GROUP;
            end
            GROUP: begin
                // No radius-r core can touch two islands with gap >=2r.
                if (cursor==total || (count!=0 && front[75:60]-recent>=2*radius)) begin
                    high_t<=through-recent<margin ? through : recent+margin;
                    state<=RANGE;
                end else if (count==8) state<=FAIL;
                else begin
                    if (!count) low_t<=front[75:60]<margin ? 0 : front[75:60]-margin;
                    ids[count]<=front[27:0];
                    sites[count]<=front[75:28];
                    count<=count+1'b1;
                    recent<=front[75:60];
                    cursor<=cursor+1'b1;
                end
            end
            RANGE: begin
                if (block_no==blocks) begin
                    if (mapped!=((9'b1<<count)-1'b1)) state<=FAIL;
                    else state<=MAP;
                end else if (ack) begin
                    if (empty) block_no<=block_no+1'b1;
                    else if (item[19:0]==0 || item[27:20]!=block_no ||
                             item[55:48]!=block_no || item[55:28]<item[27:0]) state<=FAIL;
                    else begin
                        current<=item[27:0];
                        final_id<=item[55:28];
                        state<=ENUM;
                    end
                end
            end
            ENUM: if (ack) begin
                if (current==final_id) begin
                    block_no<=block_no+1'b1;
                    state<=RANGE;
                end else current<=current+1'b1;
                // Union of the padded neighborhoods of all island hits.
                found=0;
                if (pos[47:32]>=low_t && pos[47:32]<=high_t)
                    for (i=0;i<8;i=i+1)
                        if (i<count && spatial(pos,sites[i],margin,period)) found=1;
                if (empty || resolved!=current || pos[31:16]>=period) state<=FAIL;
                else if (found) begin
                    if (&vertices || pos[47:32]+3*b>=65536 || pos[15:0]+3*b>=65536)
                        state<=FAIL;
                    else begin
                        vertices<=vertices+1'b1;
                        tag[vertices+1'b1]<=current;
                        xyz[vertices+1'b1]<=pos;
                        bucket[bucket_addr]<=vertices+1'b1;
                        // The prior head belongs to this job iff the
                        // index and the current bucket tag both agree.
                        if (head!=0 && head<=vertices && hash_id(candidate_tag)==bucket_addr)
                            chain[vertices+1'b1]<=head;
                        else chain[vertices+1'b1]<=0;
                        for (i=0;i<8;i=i+1)
                            if (i<count && ids[i]==current) begin
                                mapped[i]<=1;
                                pointers[i]<=vertices+1'b1;
                            end
                    end
                end
            end
            MAP: begin
                wr<=1;
                addr<=slot;
                target<=pointers[slot];
                if (slot+1'b1==count) state<=EDGE;
                else slot<=slot+1'b1;
            end
            EDGE,FOLLOW: if (state==FOLLOW || ack) begin
                // Keep the canonical neighbor order, including both
                // sides of a cut. Drop destinations outside the image.
                if (state==EDGE && empty) begin
                    if (last) state<=ROW;
                    else if (&offset) state<=FAIL;
                    else offset<=offset+1'b1;
                end else begin
                    found=0;
                    walk_chain=0;
                    if (dest==0) found=1;
                    else if (candidate!=0 && candidate<=vertices) begin
                        if (candidate_tag==dest) found=1;
                        else if (hash_id(candidate_tag)==bucket_addr && chain[candidate]!=0)
                            walk_chain=1;
                    end
                    if (walk_chain) begin
                        saved_dest<=dest;
                        saved_label<=signed_owner;
                        saved_last<=final_edge;
                        link<=chain[candidate];
                        state<=FOLLOW;
                    end else begin
                        if (final_edge) state<=ROW;
                        else if (&offset) state<=FAIL;
                        else begin
                            offset<=offset+1'b1;
                            state<=EDGE;
                        end
                        if (found) begin
                            lane=lanes;
                            for (i=0;i<4;i=i+1)
                                if (i<lanes && owner==owners[8*i+:8]) lane=i;
                            if (lane==4 || &arcs || owner>=blocks) state<=FAIL;
                            else begin
                                if (lane==lanes) begin
                                    owners[8*lane+:8]<=owner;
                                    lanes<=lanes+1'b1;
                                end
                                wr<=3;
                                addr<=arcs;
                                target<=dest==0 ? 0 : candidate;
                                label<={42'b0,signed_owner[13:0]}<<(14*lane);
                                arcs<=arcs+1'b1;
                            end
                        end
                    end
                end
            end
            ROW: begin
                wr<=2;
                addr<=source;
                point<=xyz[source];
                a<=first_arc;
                z<=arcs;
                if (source==vertices) state<=BEGIN_JOB;
                else begin
                    offset<=0;
                    first_arc<=arcs;
                    source<=source+1'b1;
                    state<=EDGE;
                end
            end
            BEGIN_JOB: state<=RUN;
            RUN: begin
                if (job_error) state<=FAIL;
                else if (job_pending) begin
                    // The solver retires in increasing slot order. Count
                    // distinct final cells here. Separate time islands
                    // cannot contain two instances of the same cell.
                    k=0;
                    for (i=0;i<8;i=i+1) if (slots[i]) k=i;
                    queue[forwarded]<={sites[k],ids[k]};
                    forwarded<=forwarded+1'b1;
                    survived[k]<=1;
                    if (level==levels) begin
                        duplicate=0;
                        cell_mask={3{~(b-1'b1)}};
                        for (i=0;i<8;i=i+1)
                            if (survived[i] && ((sites[i]^sites[k])&cell_mask)==0) duplicate=1;
                        if (!duplicate) pending<=pending+1'b1;
                    end
                end else if (job_done) begin
                    if (cursor<total) state<=NEW;
                    else if (forwarded==0 || level==levels) state<=STOP;
                    else begin
                        radius<=radius<<1;
                        level<=level+1'b1;
                        total<=forwarded;
                        forwarded<=0;
                        cursor<=0;
                        state<=NEW;
                    end
                end
            end
            STOP: state<=STOP;
            default: state<=FAIL;
        endcase
    end
endmodule
