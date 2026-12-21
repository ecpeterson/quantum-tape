// Control side of the resident walking factory. The calibrated phase clocks
// clk (rounds) and fast (graph engine subclocks) are synchronous. The fast
// domain must sample the toggle only after the falling-edge window update.
// The wires bits are the local qubit readouts, ordered as in walk_lap.
// walk_meter and walk_rom are generated from geometry and prior rates.
//
// The engine has data-dependent latency. late is sticky, and invalidates
// the entire attempt. Never release when fault is high. A recorded run
// tests cycle counts, not a clock-frequency or worst-case guarantee.
module walk_processor #(
    parameter integer D=3, M=107, K=96, V=2520, B=$clog2(V+1), DEG=11, ASSIST=0, WALKING=0,
    parameter integer PORTS=6*(D*D-1), L=14+PORTS
)(
    input wire clk, fast, rst, din,
    input wire [M-1:0] bits,
    // Optional internal matching accelerator. The testbench implements
    // it in software. ASSIST=0 leaves the entire connection unused.
    input wire assist_valid,
    input wire [L-1:0] assist,
    output wire dout, done, frame_done, fault, fallback,
    output logic [5:0] active,
    output logic [7:0] position
);
    localparam integer W = 7*(2*D+2);
    localparam [5:0] NONE = 63, PARK = 23, ACCEPT = 18, REJECT = 19;
    wire dispatch, bus_valid, bus_bit, protocol_error, need_s, accept;
    wire [5:0] code;
    wire [4:0] frame_x, frame_z;
    wire [3:0] checks;
    wire [13:0] signs;
    walk_factory #(.D(D),.SLACK(1)) master (.*);
    walk_frame #(.D(D)) tracker (.*);

    logic [5:0] previous, measured;
    logic [7:0] step_number;
    wire valid = active != NONE;
    wire [K-1:0] detectors;
    wire [15:0] count;
    wire [13:0] packet;
    walk_meter meter(.clk(clk), .rst(rst), .valid(valid), .code(active),
        .step(position), .bits(bits), .detectors(detectors), .packet(packet), .count(count));

    always_ff @(posedge clk) begin
        if (rst) begin
            position <= 0;
            step_number <= 0;
            active <= NONE;
            previous <= NONE;
            measured <= NONE;
        end else begin
            measured <= active;
            step_number <= position;
            if (position == W-1) begin
                position <= 0;
                previous <= active;
                active <= (active == ACCEPT) ? PARK :
                          (active == REJECT || done) ? NONE : code;
            end else begin
                position <= position + 1'b1;
                if (active == PARK && position == D-1) active <= NONE;
            end
        end
    end

    // A stored lap and the first D rounds of the next. The full incoming
    // stabilizer word occupies the low bits of each lap's first slice.
    logic [V-1:0] work, body, hits;
    logic [15:0] offset, body_size;
    logic [13:0] raw;
    logic [PORTS-1:0] outgoing, carry;
    logic toggle;
    logic [5:0] first, second;
    logic [15:0] ports;
    wire [15:0] n_out = (D*D-1) *
        ((measured==REJECT) ? 0 :
         (measured==ACCEPT || measured==20 || measured==15) ? 1 :
         (measured==21) ? 6 : 5);
    wire [15:0] base = step_number == 0 ? 0 : offset;
    wire [V-1:0] slice = {{(V-K){1'b0}},detectors};
    wire [V-1:0] expanded = (step_number==0 ? outgoing : work) ^ (slice << base);

    wire [B-1:0] vertex;
    wire [DEG*B-1:0] neighbors;
    wire [DEG*L-1:0] labels;
    wire boundary, reachable, busy, complete, reject, single_safe;
    wire [DEG-1:0] pair_safe;
    wire [L-1:0] boundary_label, path_label, correction;
    logic seen;
    wire start = toggle != seen;
    always_ff @(posedge fast) if (rst) seen <= 0; else seen <= toggle;
    walk_rom rom(.*);
    walk_graph #(.V(V), .B(B), .L(L), .K(DEG), .GUARD(1))
        graph(.clk(fast), .done(complete), .*);
    wire [L-1:0] chosen = (ASSIST && fallback) ? assist : correction;
    // Only the T station has this early decoder. The full window still
    // provides all other signs, every outgoing endpoint and a backup
    // for the ZZ measurement if the automaton reports a collision.
    wire head_ready, head_correction, head_flagged;
    if (WALKING) begin : station
        walk_seed_head head(.position(position[6:0]), .ready(head_ready),
            .correction(head_correction), .flagged(head_flagged), .*);
    end else begin : no_station
        assign head_ready = 0;
        assign head_correction = 0;
        assign head_flagged = 0;
    end
    wire use_head = WALKING && first == 13 && head_ready && !head_flagged;
    assign signs = raw ^ {chosen[13:11], use_head ? head_correction : chosen[10], chosen[9:0]};

    wire [PORTS-1:0] reversed;
    for (genvar i=0; i<PORTS; i=i+1)
        assign reversed[PORTS-1-i] = chosen[14+i];

    logic late;
    assign fault = late || protocol_error;
    always_ff @(negedge clk) begin
        if (rst) begin
            toggle <= 0;
            offset <= 0;
            body_size <= 0;
            work <= 0;
            body <= 0;
            hits <= 0;
            outgoing <= 0;
            carry <= 0;
            ports <= 0;
            raw <= 0;
            first <= NONE;
            second <= NONE;
            late <= 0;
        end else begin
            if (measured != NONE) begin
                work <= expanded;
                offset <= base+count;
                if (step_number == W-1) begin
                    raw <= packet;
                    body_size <= base+count-n_out;
                    ports <= n_out;
                    outgoing <= expanded >> (base+count-n_out);
                    body <= (expanded ^ carry) & ({V{1'b1}} >> (V-(base+count-n_out)));
                end
            end
            if (step_number == D-1 && previous != NONE && previous != PARK) begin
                first <= previous;
                second <= measured;
                hits <= (measured==NONE) ? body : body ^ (expanded << body_size);
                toggle <= ~toggle;
                if (busy) late <= 1;
            end
            // Check before the frame tracker samples at W/2-7.
            if (position == W/2-7 && previous != NONE && previous != PARK) begin
                if (!complete || reject || busy || start) late <= 1;
                if (ASSIST && fallback && !assist_valid) late <= 1;
                if (WALKING && first == 13 && !head_ready) late <= 1;
                carry <= reversed >> (PORTS-ports);
            end
        end
    end
endmodule
