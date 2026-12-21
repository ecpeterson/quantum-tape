// Resident distance-seven factory. clk is four times the comparison rate
// for packed reports (eight with PACKED_X8, 64 with PACKED_X64), sixteen with WALK_SITE.
// ce marks the first fast edge of a round. The caller supplies three copies
// of the decoder outputs, least-significant lane first. Tie fault inputs low.
// The 98 addresses follow php.walk_broadcast.subtree, rooted at (80,0).
module walk_early #(parameter bit PACKED_X8=0, parameter bit PACKED_X64=0)(
    input wire clk, ce, rst, din,
`ifdef WALK_SITE
    input wire [1791:0] bits,
`else
    input wire [506:0] bits,
`endif
    input wire [41:0] correction,
    input wire [2:0] correction_valid, t_correction, t_correction_valid,
    input wire [2:0] flip_lane,
    input wire [97:0] flip,
    output wire commit, fault, done, frame_done, dout, dispatch,
    output wire [5:0] code, active, measured, retired,
    output wire valid, event_valid,
    output wire [7:0] step, measured_step,
`ifdef WALK_SITE
    input wire [2:0] flip_row,
    output wire [31:0] event_word,
`else
    output wire [575:0] events,
    output wire [15:0] event_count,
`endif
    output wire [13:0] raw, signs,
    output wire [4:0] frame_x, frame_z,
    output wire [3:0] checks,
    output wire need_s, accept, disagree, start_j,
    output wire [2:0] source_j, lane_fault,
    output wire [97:0] tap_j, tap_valid, tx, tx_valid,
    output wire [97:0] site_use, site_join
);
    wire [2:0] dock_en;
    wire [23:0] dock_step;
    wire control_fault, reply;
    // Four dock ticks per comparison in either implementation. The clock
    // and comparison framing are trusted parts of the interface.
`ifdef WALK_SITE
    logic [1:0] divider;
    always_ff @(posedge clk) begin
        if (rst) divider <= 0;
        else if (ce) divider <= 1;
        else divider <= divider + 1'b1;
    end
    wire tick_enable = ce || divider == 0;
`else
    // The box front end also clocks six elementary station layers.
    // Keep the same four dock symbols per comparison in this mode.
    logic half;
    always_ff @(posedge clk)
        if (rst) half <= 0;
        else half <= ce || !half;
    logic [3:0] stream_divider;
    always_ff @(posedge clk) begin
        if (rst) stream_divider <= 0;
        else if (ce) stream_divider <= 1;
        else stream_divider <= stream_divider + 1'b1;
    end
    wire tick_enable = PACKED_X64 ? (ce || stream_divider==0) : (!PACKED_X8 || ce || !half);
`endif
    walk_early_control control (.fault(control_fault), .dout(reply), .*);
    walk_dock_tree tree (.start(start_j), .*);

    // Static physical masks for both S and discard. Each site selects its
    // own primitive in this round. Never use the central meter's J bit as
    // the enable for the entire seam. After a late result, fault invalidates
    // this job. The comparison clock keeps running.
    function automatic [97:0] endpoints(input [7:0] round);
        case (round)
            0: endpoints = 98'h00c61870c181803806060639f;
            1: endpoints = 98'h09c63061c18300300e060c35c;
            2: endpoints = 98'h018c30e1830300700c0c0cf74;
            3: endpoints = 98'h138c60c3830600601c0c68e50;
            4: endpoints = 98'h031861c3060600e0187878e40;
            5: endpoints = 98'h2718c187060c00c1d87860840;
            6: endpoints = 98'h0630c3860c0c0fc1f07060800;
            default: endpoints = 0;
        endcase
    endfunction
    wire [97:0] requests [0:2];
    for (genvar k=0; k<3; k=k+1) begin : timing
        assign requests[k] = dock_en[k] ? endpoints(dock_step[k*8+:8]) : 0;
    end
    // Each local endpoint votes its three requests after the last fanout.
    // A tap only becomes fresh on a new valid edge. Retire it on the
    // falling edge of the local request window. Missing the next launch
    // must never reuse a stale S from the previous rotation.
    wire [97:0] missing;
    for (genvar i=0; i<98; i=i+1) begin : actuator
        (* keep *) wire use_now = (requests[0][i] & requests[1][i]) |
                                  (requests[0][i] & requests[2][i]) |
                                  (requests[1][i] & requests[2][i]);
        logic prior_valid, fresh;
        wire consumed = (dock_en[0] && dock_step[7:0]==7) +
                        (dock_en[1] && dock_step[15:8]==7) +
                        (dock_en[2] && dock_step[23:16]==7) >= 2;
        always_ff @(posedge clk) begin
            if(rst) begin
                prior_valid <= 0;
                fresh <= 0;
            end else if (tick_enable) begin
                prior_valid <= tap_valid[i];
                // The root register reloads immediately on every start.
                // Downstream relays deassert valid during that edge.
                if(i==0 && start_j) fresh <= 1;
                else if(!tap_valid[i] || consumed) fresh <= 0;
                else if(!prior_valid) fresh <= 1;
            end
        end
        assign site_use[i] = use_now;
        assign site_join[i] = use_now && fresh && tap_valid[i] && tap_j[i];
        assign missing[i] = use_now && !(fresh && tap_valid[i]);
    end
    // A missed launch or a late relay invalidates the entire reply.
    // This reduction is a monitor only and never drives a seam.
    logic invalid;
    always_ff @(posedge clk)
        if (rst) invalid <= 0;
        else if (ce && |missing) invalid <= 1;
    assign fault = control_fault || invalid;
    assign dout = reply && !invalid;
endmodule
