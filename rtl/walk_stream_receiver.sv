// Distance-seven adapter from the three-level decoder to walk_early_control.
// Packet i occupies bits 14*(i%3)+:14 at every level. The three decoder
// fields therefore represent time slots. The controller ports instead
// expect three copies of the *same* correction for their redundant lanes.
//
// Releases and faults arrive on any clock. Only a controller comparison
// edge (ce) consumes a packet or samples the early T correction. Include
// a release on that same edge before testing the deadline and clearing
// the packet. The T selector read is nondestructive.
module walk_stream_receiver(
    input wire clk, rst, ce, commit,
    input wire [5:0] active, retired,
    input wire [7:0] step,
    input wire [2:0] releases,
    input wire [35:0] times,
    input wire [125:0] delta,
    input wire overflow, pending,
    output wire [41:0] correction,
    output wire [2:0] correction_valid, t_correction, t_correction_valid,
    output wire fault
);
    localparam [5:0] NONE=63, T_Y=22;
    localparam [11:0] LAST=3926;
    logic [11:0] base;
    logic [2:0] current;
    wire [2:0] previous = {current[0],current[2:1]};
    // The initial 112 comparisons of NONE do not consume a lap. After
    // lap 34 this advances to 3920 for the seven real PARK comparisons.
    always_ff @(posedge clk) begin
        if (rst) begin
            base <= 0;
            current <= 3'b001;
        end else if (ce && step==111 && active!=NONE) begin
            base <= base+12'd112;
            current <= {current[1:0],current[2]};
        end
    end

    wire [11:0] final_cut = base+12'd8 > LAST ? LAST : base+12'd8;
    wire [11:0] early_cut = base+12'd18;
    wire [2:0] complete, early;
    wire [41:0] changes [0:2];
    for (genvar j=0; j<3; j=j+1) begin : level
        logic [11:0] through;
        // Time units are one comparison at levels 0 and 1, two at level 2.
        // All requested boundaries are even, including the final PARK cut.
        wire [11:0] stamp = times[j*12+:12] << (j==2);
        wire [11:0] latest = releases[j] ? stamp : through;
        assign complete[j] = latest >= final_cut;
        assign early[j] = latest >= early_cut;
        assign changes[j] = releases[j] ? delta[j*42+:42] : 0;
        always_ff @(posedge clk)
            if (rst) through <= 0;
            else if (releases[j]) through <= stamp;
    end

    logic [41:0] saved;
    wire [41:0] words = saved ^ changes[0] ^ changes[1] ^ changes[2];
    wire [41:0] clear_mask = {{14{previous[2]}},{14{previous[1]}},{14{previous[0]}}};
    always_ff @(posedge clk)
        if (rst) saved <= 0;
        else if (ce && commit) saved <= words & ~clear_mask;
        else saved <= words;

    wire [13:0] packet = previous[0] ? words[13:0] :
                         previous[1] ? words[27:14] : words[41:28];
    wire selector = current[0] ? words[10] : current[1] ? words[24] : words[38];
    wire ready_packet = retired!=NONE && (&complete);
    wire ready_selector = active==T_Y && (&early);
    wire late = ce && ((commit && !ready_packet) ||
                       (active==T_Y && step==93 && !ready_selector));
    logic bad;
    always_ff @(posedge clk)
        if (rst) bad <= 0;
        else if (overflow || pending || late) bad <= 1;

    assign fault = bad || overflow || pending || late;
    assign correction = {3{packet}};
    assign correction_valid = {3{ready_packet && !fault}};
    assign t_correction = {3{selector}};
    assign t_correction_valid = {3{ready_selector && !fault}};
endmodule
