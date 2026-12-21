// One distance-seven chart. Each launch consumes one comparison, even
// when the chart's coarse levels are asleep. tick is the absolute input
// row modulo 80 (16 lab positions, 40 phases of the slowest timer).
//
// State is compacted in increasing lab-column order, y fastest. The lab
// column of logical x in 1..W is (7 + tick - (2*x-1-W)*stride) mod 16.
// Empty columns are omitted. A crossing from 15 to 0 moves the last group
// to the first, rotating all fields, queues and inboxes at that scale.
// This represents moving registers in the chart store. Bank placement
// and the physical wiring between consecutive stores are separate.
module walk_chart(
    input wire clk, rst, start,
    input wire [6:0] tick,
    input wire [23:0] arrivals,        // patch order (x-1)*4 + y
    input wire [593:0] state_in,      // lab order at tick
    output wire [593:0] state_out,    // lab order at tick+1
    output wire ready,
    output logic done,
    output wire delta, live, occupied
);
    // Admit, ordinary move, extra move, extra move with transport.
    // All inputs are sampled on admission. Outputs are valid at done.
    logic [1:0] phase;
    assign ready = !rst && phase == 0;
    wire launch = start && ready;
    always_ff @(posedge clk) begin
        if (rst) begin
            done <= 0;
            phase <= 0;
        end else begin
            done <= phase == 3;
            if (launch || phase != 0) phase <= phase + 1'b1;
        end
    end

    wire fire1 = !tick[0];
    wire fire2 = tick[1:0] == 0;
    wire drift0 = tick==1 || tick==11 || tick==21 || tick==31 ||
                  tick==41 || tick==51 || tick==61 || tick==71;
    wire drift1 = tick==2 || tick==22 || tick==42 || tick==62;
    wire drift2 = tick==4 || tick==44;

    // Deliver the old slot before this row's parent intake. A timed
    // child moves its queues only on a firing, but walks on every row.
    // At W=6 the outer blocks are half width. The logical groups are
    // {1}, {2,3}, {4,5}, {6}. At W=4 they are {1,2}, {3,4}.
    wire [23:0] sent0;
    wire [7:0] sent1, arrivals1;
    wire [1:0] arrivals2;
    for (genvar y=0; y<2; y=y+1) begin : fold
        assign arrivals1[y] = ^sent0[2*y+:2];
        assign arrivals1[y+2] = ^{sent0[4+2*y+:2],sent0[8+2*y+:2]};
        assign arrivals1[y+4] = ^{sent0[12+2*y+:2],sent0[16+2*y+:2]};
        assign arrivals1[y+6] = ^sent0[20+2*y+:2];
        assign arrivals2[y] = fire1 && (^sent1[4*y+:4]);
    end

    wire [2:0] cuts, charges;
    walk_chart_plane #(.W(6), .H(4), .S(1), .T(10)) fine (
        .clk(clk), .rst(rst), .launch(launch), .phase(phase), .pos(tick[3:0]),
        .fire(1'b1), .drift(drift0), .arrivals(arrivals), .sent(sent0),
        .fields(state_in[383:0]), .result(state_out[383:0]),
        .inbox(24'b0), .pending(),
        .pipes(state_in[577:530]), .transit(state_out[577:530]),
        .cut(cuts[0]), .charged(charges[0])
    );
    walk_chart_plane #(.W(4), .H(2), .S(2), .T(10)) middle (
        .clk(clk), .rst(rst), .launch(launch), .phase(phase), .pos(tick[3:0]),
        .fire(fire1), .drift(drift1), .arrivals(arrivals1), .sent(sent1),
        .fields(state_in[511:384]), .result(state_out[511:384]),
        .inbox(state_in[527:520]), .pending(state_out[527:520]),
        .pipes(state_in[593:578]), .transit(state_out[593:578]),
        .cut(cuts[1]), .charged(charges[1])
    );
    walk_chart_plane #(.W(2), .H(1), .S(4), .T(1)) coarse (
        .clk(clk), .rst(rst), .launch(launch), .phase(phase), .pos(tick[3:0]),
        .fire(fire2), .drift(drift2), .arrivals(arrivals2), .sent(),
        .fields(state_in[519:512]), .result(state_out[519:512]),
        .inbox(state_in[529:528]), .pending(state_out[529:528]),
        .pipes(4'b0), .transit(),
        .cut(cuts[2]), .charged(charges[2])
    );
    assign delta = ^cuts;
    assign live = |state_out;
    assign occupied = (|charges) || (|state_out[593:520]);
endmodule


module walk_chart_plane #(
    parameter integer W=6, H=4, S=1, T=10,
    localparam integer N=W*H, A=$clog2(T+1), B=4*A
) (
    input wire clk, rst, launch,
    input wire [1:0] phase,
    input wire [3:0] pos,
    input wire fire, drift,
    input wire [N-1:0] arrivals,
    output wire [N-1:0] sent,
    input wire [N*B-1:0] fields,       // each cell {c,b,a,charge}, 0 absent
    output logic [N*B-1:0] result,
    input wire [N-1:0] inbox,
    output logic [N-1:0] pending,
    input wire [2*N-1:0] pipes,        // {new,old}
    output logic [2*N-1:0] transit,
    output logic cut,
    output wire charged
);
    // Generate 16-entry constants at elaboration. first[x] denotes the
    // logical column at rank zero (x zero-based). Subsequent lab columns
    // have decreasing logical x. The last rank may wrap even on a row
    // without a CA firing.
    function automatic [15:0] schedule(input integer x);
        integer t, j, col, low;
        begin
            schedule = 0;
            for (t=0; t<16; t=t+1) begin
                low = 16;
                for (j=0; j<W; j=j+1) begin
                    col = (23+t-(2*j+1-W)*S)%16;
                    if (x == -1) begin
                        if (col == 15) schedule[t] = 1;
                    end else if (col < low) begin
                        low = col;
                        schedule[t] = x == j;
                    end
                end
            end
        end
    endfunction

    localparam [15:0] WRAP = schedule(-1);
    wire [W-1:0] first;
    for (genvar x=0; x<W; x=x+1) begin : origin
        localparam [15:0] FIRST = schedule(x);
        assign first[x] = FIRST[pos];
    end

    // rank = (origin - x) mod W. This permutation is its own inverse.
    // Arrivals and the outgoing parity lines use logical coordinates.
    function automatic [N-1:0] reorder(input [N-1:0] bits, input [W-1:0] origin_mask);
        integer r,x;
        begin
            reorder = 0;
            for (r=0; r<W; r=r+1)
                for (x=0; x<W; x=x+1)
                    if (origin_mask[(x+r)%W]) reorder[r*H+:H] = bits[x*H+:H];
        end
    endfunction
    assign sent = reorder(pipes[N-1:0], first);
    wire [N-1:0] received = reorder(arrivals, first) ^ inbox;

    logic advance, wrap;
    logic [W-1:0] left_end, right_end;
    wire [N-1:0] leaving, present, westward, southward, promote;
    wire [N*B-1:0] updated;
    wire ordinary = phase == 1;
    wire rotate = phase == 3 && wrap;
    assign charged = |present;
    always_ff @(posedge clk) begin
        if (rst) begin
            advance <= 0;
            wrap <= 0;
            left_end <= 0;
            right_end <= 0;
            cut <= 0;
        end else if (launch) begin
            advance <= fire;
            wrap <= WRAP[pos];
            left_end <= first;
            right_end <= {first[W-2:0],first[W-1]};
            cut <= drift && (^leaving);
        end
    end

    for (genvar i=0; i<N; i=i+1) begin : at
        localparam integer R=i/H, Y=i%H;
        localparam integer WEST=(i+H)%N, EAST=(i+N-H)%N;
        localparam integer SOUTH=(i+N-1)%N, NORTH=(i+1)%N;
        localparam integer PREV=EAST;
        wire [W/2-1:0] in_left;
        for (genvar x=0; x<W/2; x=x+1) begin : half
            assign in_left[x] = first[(x+R)%W];
        end
        wire center = first[(R+W/2-1)%W] || first[(R+W/2)%W];
        wire [B-1:0] shifted = center ? {fields[B*i+A+:B-A],{A{1'b0}}} :
                               (|in_left) ? fields[B*EAST+:B] : fields[B*WEST+:B];
        assign leaving[i] = first[(R+W-1)%W] && (|fields[B*i+:A]);
        assign present[i] = |result[B*i+:A];

        // Rank adjacency wraps around the tape, but logical left and
        // right are open boundaries, including the two-cell top level.
        walk_lake_cell #(.T(T)) cell_logic (
            .here(result[B*i+:B]),
            .west(left_end[R] ? {B{1'b0}} : result[B*WEST+:B]),
            .east(right_end[R] ? {B{1'b0}} : result[B*EAST+:B]),
            .south(Y==0 ? {B{1'b0}} : result[B*SOUTH+:B]),
            .north(Y==H-1 ? {B{1'b0}} : result[B*NORTH+:B]),
            .ordinary(ordinary), .fresh(pending[i]),
            .from_east(!right_end[R] && westward[EAST]),
            .from_north(Y!=H-1 && southward[NORTH]),
            .send_west(westward[i]), .send_south(southward[i]),
            .promote(promote[i]), .result(updated[B*i+:B])
        );
        wire [B-1:0] next_here = advance ? updated[B*i+:B] : result[B*i+:B];
        wire [B-1:0] next_prev = advance ? updated[B*PREV+:B] : result[B*PREV+:B];
        always_ff @(posedge clk) begin
            if (rst) begin
                result[B*i+:B] <= 0;
                pending[i] <= 0;
                transit[i] <= 0;
                transit[N+i] <= 0;
            end else if (launch) begin
                result[B*i+:B] <= drift ? shifted : fields[B*i+:B];
                pending[i] <= received[i];
                transit[i] <= fire ? pipes[N+i] : pipes[i];
                transit[N+i] <= pipes[N+i];
            end else if (phase != 0) begin
                result[B*i+:B] <= rotate ? next_prev : next_here;
                if (ordinary && advance) begin
                    pending[i] <= 0;
                    transit[N+i] <= promote[i];
                end else if (rotate) begin
                    pending[i] <= pending[PREV];
                    transit[i] <= transit[PREV];
                    transit[N+i] <= transit[N+PREV];
                end
            end
        end
    end
endmodule
