// Signed d=7 chart contexts for the resident factory. The host presents
// exactly one of start / add / finish on each accepted edge (ready high).
// start opens a row and optionally retags using the successor opcode.
// add supplies a promotion at site 4*(x-1)+y. Equal arrivals XOR.
// finish runs each live chart through a common walking engine. done pulses
// with the XOR of right-exit labels in correction. Empty rows still count.
// With consecutive commands the cost is 2 + adds + 5 * charts to step.
// For transfers add one edge per source slot and one extra per collision.
//
// A slot holds one entire chart, including messages without charges and
// promotions in flight. Each level is packed in physical column order at
// the current tick. A stable in-place compaction preserves insertion order,
// including when three or more charts map onto the same successor mask.
// SLOTS is a capacity, not an approximation to the rule. On overflow or
// another protocol error failed stays high until reset. Discard that job.
module walk_chart_bank #(
    parameter integer SLOTS=8  // 1..255
) (
    input wire clk, rst, start,
    input wire [5:0] op,
    input wire transfer, add,
    input wire [13:0] mask,
    input wire [4:0] site,
    input wire finish,
    output wire ready,
    output reg done, failed,
    output reg [13:0] correction,
    output reg [7:0] count,
    output reg [6:0] tick,
    output reg occupied
);
    localparam integer P=SLOTS>1 ? $clog2(SLOTS) : 1;
    localparam [2:0] IDLE=0, RETAG=1, MERGE=2, COLLECT=3, ISSUE=4, RUN=5;
    localparam [5:0] WAIT=0, T=13, INIT=14, CHECK=15, S=16, DUMP=17,
                     ACCEPT=18, REJECT=19, WAIT_OUT=20, T_Y=22, PARK=23,
                     NARROW=25, DUMP_NARROW=29, S_NARROW=31;

    reg [2:0] phase;
    reg [5:0] action;
    reg [P-1:0] src, merge_at;
    reg [7:0] kept;
    reg [13:0] tags [0:SLOTS-1];
    reg [23:0] arrivals [0:SLOTS-1];
    reg [593:0] states [0:SLOTS-1];
    reg [593:0] incoming;
    wire [593:0] current = states[phase == MERGE ? merge_at : src];
    wire [13:0] old = tags[src];
    wire last = src + 8'd1 == count;
    wire [6:0] next_tick = tick == 79 ? 0 : tick + 7'd1;
    assign ready = !rst && (phase == IDLE || phase == COLLECT);

    // forward() of the two five-bit Pauli planes. A late X4 through T or
    // S also contributes to this operation's ZZ result. Bit 13 leaving
    // T+Y is the Y-resource sign only at a dock operation.
    function automatic [13:0] forward(input [13:0] m, input [5:0] code);
        reg [4:0] x, z;
        reg join_y, route, parity;
        begin
            join_y = code==S || code==S_NARROW;
            route = code==NARROW || code==DUMP_NARROW || code==S_NARROW;
            x = m[4:0];
            z = m[9:5] ^ {join_y && m[13],4'b0};
            parity = (join_y || code==T_Y || code==T) && x[4];
            if (route) begin
                x = {^x[2:0],x[4:2],x[0]};
                z = {z[1],z[4:3],z[2]^z[1],z[0]^z[1]};
            end
            case (code)
                CHECK: forward = {m[9:6],4'b0,m[5],4'b0,m[0]};
                REJECT: forward = {3'b0,m[5],10'b0};
                default: forward = {3'b0,parity,z,x};
            endcase
        end
    endfunction

    // Fold the fields of two charts in the same physical phase. A timed
    // charge retains its age when alone. A pair cancels. Message ages
    // take the youngest nonempty value. Inboxes and pipes add mod 2.
    function automatic [593:0] combine(input [593:0] a, b);
        integer i, j;
        reg [3:0] u, v;
        begin
            combine = a ^ b;
            for (i=0; i<32; i=i+1) begin
                if (|a[16*i+:4] && |b[16*i+:4]) combine[16*i+:4] = 0;
                for (j=1; j<4; j=j+1) begin
                    u = a[16*i+4*j+:4];
                    v = b[16*i+4*j+:4];
                    combine[16*i+4*j+:4] = (u==0 || (v!=0 && v<u)) ? v : u;
                end
            end
            for (i=0; i<2; i=i+1)
                combine[513+4*i+:3] = a[513+4*i+:3] | b[513+4*i+:3];
        end
    endfunction

    function automatic has_charge(input [593:0] data);
        integer i;
        begin
            has_charge = |data[593:520] || data[512] || data[516];
            for (i=0; i<32; i=i+1)
                has_charge = has_charge || |data[i*16+:4];
        end
    endfunction

    wire dock = action==S || action==S_NARROW || action==DUMP || action==DUMP_NARROW;
    wire expired = |old[13:10] && !(old==14'h2000 && dock);
    wire [13:0] next_tag = forward(old,action);
    wire [13:0] wanted = phase==RETAG ? next_tag : mask;
    wire [7:0] limit = phase==RETAG ? kept : count;
    reg found;
    reg [P-1:0] dest;
    integer i;
    always @* begin
        found = 0;
        dest = 0;
        for (i=0; i<SLOTS; i=i+1)
            if (i<limit && tags[i]==wanted) begin
                found = 1;
                dest = i;
            end
    end

    wire engine_ready, engine_done, delta, live, engine_occupied;
    wire [593:0] updated;
    walk_chart chart (
        .clk(clk), .rst(rst), .start(phase == ISSUE && engine_ready),
        .tick(tick), .arrivals(arrivals[src]), .state_in(current),
        .state_out(updated), .ready(engine_ready), .done(engine_done),
        .delta(delta), .live(live), .occupied(engine_occupied)
    );

    // One read port and one write port for chart contexts. No context
    // reset fanout. After reset all slots are invalid until appended.
    wire append = phase==COLLECT && add && !start && !finish && mask!=0 &&
                  site<24 && !found && count<SLOTS;
    wire move = phase==RETAG && !expired && next_tag!=0 && !found;
    wire write_slot = move || phase==MERGE || append || (phase==RUN && engine_done && live);
    wire [P-1:0] write_at = append ? count[P-1:0] : phase==MERGE ? merge_at : kept[P-1:0];
    wire [593:0] write_data = append ? 0 : phase==MERGE ? combine(current,incoming)
                                          : move ? current : updated;
    always @(posedge clk)
        if (write_slot) states[write_at] <= write_data;

    integer k;
    always @(posedge clk) begin
        if (rst) begin
            phase <= IDLE;
            done <= 0;
            failed <= 0;
            count <= 0;
            tick <= 0;
            src <= 0;
            kept <= 0;
            correction <= 0;
            occupied <= 0;
        end else begin
            done <= 0;
            case (phase)
                IDLE: begin
                    if (add || finish) failed <= 1;
                    if (start) begin
                        action <= op;
                        src <= 0;
                        kept <= 0;
                        correction <= 0;
                        occupied <= 0;
                        for (k=0; k<SLOTS; k=k+1) arrivals[k] <= 0;
                        if (transfer) case (op)
                            WAIT,T,INIT,CHECK,S,DUMP,ACCEPT,REJECT,WAIT_OUT,T_Y,
                            PARK,NARROW,DUMP_NARROW,S_NARROW: ;
                            default: failed <= 1;
                        endcase
                        phase <= transfer && count!=0 ? RETAG : COLLECT;
                    end
                end
                RETAG: begin
                    if (expired && has_charge(current)) failed <= 1;
                    if (move) begin
                        tags[kept[P-1:0]] <= next_tag;
                        kept <= kept + 1'b1;
                    end
                    if (!expired && next_tag!=0 && found) begin
                        merge_at <= dest;
                        incoming <= current;
                        phase <= MERGE;
                    end else if (last) begin
                        count <= kept + move;
                        phase <= COLLECT;
                    end else src <= src + 1'b1;
                end
                MERGE: begin
                    if (last) begin
                        count <= kept;
                        phase <= COLLECT;
                    end else begin
                        src <= src + 1'b1;
                        phase <= RETAG;
                    end
                end
                COLLECT: begin
                    if (start || (add && finish)) failed <= 1;
                    else if (add && mask!=0) begin
                        if (site>=24 || (!found && count==SLOTS)) failed <= 1;
                        else if (found) arrivals[dest] <= arrivals[dest] ^ (24'd1 << site);
                        else begin
                            tags[count[P-1:0]] <= mask;
                            arrivals[count[P-1:0]] <= 24'd1 << site;
                            count <= count + 1'b1;
                        end
                    end else if (finish) begin
                        src <= 0;
                        kept <= 0;
                        if (count == 0) begin
                            phase <= IDLE;
                            tick <= next_tick;
                            done <= 1;
                        end else phase <= ISSUE;
                    end
                end
                ISSUE: if (engine_ready) phase <= RUN;
                RUN: if (engine_done) begin
                    if (delta) correction <= correction ^ old;
                    occupied <= occupied || engine_occupied;
                    if (live) begin
                        tags[kept[P-1:0]] <= old;
                        kept <= kept + 1'b1;
                    end
                    if (last) begin
                        count <= kept + live;
                        tick <= next_tick;
                        phase <= IDLE;
                        done <= 1;
                    end else begin
                        src <= src + 1'b1;
                        phase <= ISSUE;
                    end
                end
                default: begin failed <= 1; phase <= IDLE; end
            endcase
        end
    end
endmodule
