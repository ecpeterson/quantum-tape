// Fold settled decoder packets and issue decisions on two walking rings.
//
// One accepted beat retires a lap of corrections on both rings. Beat index
// and attempt start at zero. Stop the input with valid=0 while waiting for
// a packet. The next early parity arrives separately because later signs
// in that same lap can still depend on future comparisons.
//
//   0..33    factory INIT through WAIT_OUT, computer WAIT or programmed CX
//   1,3..29  also consume the next T's raw ZZ and its correction (zz)
//   32       also consume raw X checks F4..F1 and dispatch CX/hold + PORT/retire
//   34       PORT or retirement + computer CX/hold. On delivery consume
//            the raw consumer ZZ and zz from the start of the first FIX lap
//   35       one folded packet for the two FIX laps, including the return CX
//
// With PROGRAMMED, retire_cx describes the computer operation that produced
// compute. Its beat can trail the lap currently running on the rings.
// invert_s toggles the transfer decision on delivery, before frame transport.
//
// F0's nominal X converting T-dagger to T and the known noiseless gauge
// byproducts are absorbed into the parity taps in this experiment. The
// registers carry corrections relative to that convention, never Pauli truth.
// The four retired X read signs are already folded into CHECK[13:10].
//
// Clock, enable, beat tags and raw taps are trusted. Each state bank has
// its own voter and correction lane. Keep separate copies during mapping.
typedef struct packed {
    logic [7:0] attempt, limit;
    logic [5:0] index;
    logic [4:0] x, z;
    logic [9:0] data, frame;
    logic [3:0] checks;
    logic [1:0] port;
    logic y_sign, early, branch, install;
    logic head_valid, check_valid, select_valid;
    logic exhausted, done, bad;
} walk_pair_state_t;

(* keep_hierarchy = "yes" *)
module walk_pair_lane #(
    parameter bit PROGRAMMED=0
)(
    input wire clk, rst, valid, flip,
    input wire retire_cx, invert_s,
    input wire [7:0] limit,
    input wire [5:0] beat,
    input wire [13:0] packet,
    input wire [9:0] compute,
    input wire [3:0] raw,
    input wire zz,
    input walk_pair_state_t a, b, c,
    output walk_pair_state_t stored
);
    wire walk_pair_state_t q = (a & b) | (b & c) | (c & a);
    walk_pair_state_t n;

    function automatic [9:0] cx04(input [9:0] incoming);
        begin
            cx04 = incoming;
            cx04[4] = incoming[4] ^ incoming[0];
            cx04[5] = incoming[5] ^ incoming[9];
        end
    endfunction

    // A co-issued S changes Z4 before routing. Its recipient moves to 3.
    wire s_z = q.branch & (q.x[4] ^ packet[10] ^ q.y_sign);
    wire [4:0] routed_x = {^q.x[2:0], q.x[4:2], q.x[0]} ^ packet[4:0];
    wire [4:0] routed_z = {q.z[1], q.z[4] ^ s_z, q.z[3], q.z[2] ^ q.z[1],
                           q.z[0] ^ q.z[1]} ^ packet[9:5];
    wire did_cx = PROGRAMMED ? retire_cx : (q.index == 34 && q.attempt == 0);
    wire [9:0] arrived = (did_cx ? cx04(q.data) : q.data) ^ compute;
    wire z4 = q.z[0] ^ q.port[1] ^ (q.install & q.data[4]);

    always @* begin
        n = q;
        n.head_valid = 0;
        n.check_valid = 0;
        n.select_valid = 0;
        if (valid && !q.bad) begin
            if (q.done || beat != q.index) n.bad = 1;
            else begin
                n.index = q.index + 1'b1;
                n.data = arrived;
                if (q.index == 0) begin
                    n.x = 0;
                    n.z = packet[9:5];
                    n.branch = 0;
                    n.y_sign = 0;
                    n.checks = 0;
                end else if (q.index <= 30) begin
                    if (q.index[0]) begin
                        n.x = routed_x;
                        n.z = routed_z;
                        n.branch = raw[0] ^ zz ^ routed_x[4];
                        n.head_valid = 1;
                        n.early = zz;
                    end else begin
                        if (q.early != packet[10]) n.bad = 1;
                        n.x = q.x ^ packet[4:0];
                        n.z = q.z ^ packet[9:5];
                        n.y_sign = packet[13];
                    end
                end else case (q.index)
                    31: begin
                        n.x = q.x ^ packet[4:0];
                        n.z = q.z ^ packet[9:5] ^ {s_z, 4'b0};
                    end
                    32: begin
                        n.x = {4'b0, q.x[0] ^ packet[0]};
                        n.z = {4'b0, q.z[0] ^ packet[5]};
                        n.checks = raw ^ packet[13:10] ^ q.z[4:1];
                        n.check_valid = 1;
                    end
                    33: begin
                        n.x[0] = q.x[0] ^ packet[0];
                        n.z[0] = q.z[0] ^ packet[5];
                    end
                    34: begin
                        if (q.checks == 0) begin
                            n.port = packet[1:0];
                            n.install = raw[0] ^ zz ^ arrived[4] ^ q.x[0] ^ packet[0] ^
                                        (PROGRAMMED && invert_s);
                            n.early = zz;
                            n.select_valid = 1;
                        end else if (q.attempt + 1'b1 == q.limit) begin
                            n.exhausted = 1;
                            n.done = 1;
                        end else begin
                            // Reject just the factory. Preserve the computer frame.
                            n.attempt = q.attempt + 1'b1;
                            n.index = 0;
                        end
                    end
                    35: begin
                        if (q.early != packet[10]) n.bad = 1;
                        n.data = q.data;
                        n.frame = cx04(q.data ^ {z4, 9'b0}) ^ packet[9:0];
                        n.done = 1;
                    end
                    default: n.bad = 1;
                endcase
            end
        end
    end

    always_ff @(posedge clk) begin
        if (rst) begin
            stored <= '0;
            stored.limit <= limit;
            stored.bad <= (limit == 0);
        end else stored <= flip ? ~n : n;
    end
endmodule

module walk_pair_control #(
    parameter bit PROGRAMMED=0
)(
    input wire clk, rst, valid,
    input wire retire_cx, invert_s,
    input wire [7:0] limit,
    input wire [5:0] beat,
    input wire [41:0] packet,
    input wire [29:0] compute,
    input wire [3:0] raw,
    input wire [2:0] zz, flip,
    output wire ready, disagree, fault, done, exhausted,
    output wire head_valid, branch, check_valid, send_port, retry, start_cx,
    output wire select_valid, install, return_cx,
    output wire [3:0] checks,
    output wire [4:0] fx, fz,
    output wire [1:0] port_frame,
    output wire [9:0] data_frame, out_frame
);
    wire walk_pair_state_t a, b, c;
    wire walk_pair_state_t q = (a & b) | (a & c) | (b & c);
    walk_pair_lane #(.PROGRAMMED(PROGRAMMED)) u0(
                      .stored(a), .packet(packet[13:0]), .compute(compute[9:0]),
                      .zz(zz[0]), .flip(flip[0]), .*);
    walk_pair_lane #(.PROGRAMMED(PROGRAMMED)) u1(
                      .stored(b), .packet(packet[27:14]), .compute(compute[19:10]),
                      .zz(zz[1]), .flip(flip[1]), .*);
    walk_pair_lane #(.PROGRAMMED(PROGRAMMED)) u2(
                      .stored(c), .packet(packet[41:28]), .compute(compute[29:20]),
                      .zz(zz[2]), .flip(flip[2]), .*);

    assign ready = !(q.bad || q.done);
    assign disagree = (a != b) || (b != c);
    assign fault = q.bad;
    assign done = q.done && !q.bad;
    assign exhausted = q.exhausted && !q.bad;
    assign head_valid = q.head_valid && !q.bad;
    assign branch = q.branch;
    assign check_valid = q.check_valid && !q.bad;
    assign checks = q.checks;
    assign send_port = check_valid && (q.checks == 0);
    assign retry = check_valid && (q.checks != 0) && (q.attempt + 1'b1 < q.limit);
    // Only the legacy schedule requests its outward CX at CHECK.
    assign start_cx = !PROGRAMMED && check_valid && (q.attempt == 0);
    assign select_valid = q.select_valid && !q.bad;
    assign install = q.install;
    assign return_cx = select_valid;
    assign fx = q.x;
    assign fz = q.z;
    assign port_frame = q.port;
    assign data_frame = q.data;
    assign out_frame = q.frame;
endmodule

