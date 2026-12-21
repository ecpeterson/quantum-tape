// 35-lap d=7 live controller. WALK_RESIDENT instantiates the four-bank
// geometry store. Otherwise the geometry is supplied via external ports.
// One comparison every 64 edges. A missed transfer invalidates the job.
module walk_stream_factory(
    input wire clk,rst,din,
    input wire [506:0] bits,
`ifndef WALK_RESIDENT
    output wire [19:0] xy_addr,
    input wire [11:0] xy_data,
    output wire [25:0] channel_addr,
    input wire [130:0] channel_data,
    output wire [2:0] rom_en,
    output wire [77:0] rom_addr,
    input wire [173:0] rom_data,
`endif
    output logic [5:0] phase,
    output wire [5:0] active,retired,
    output wire [7:0] step,
    output wire ce,commit,start_j,fault,dout,frame_done,
    output wire [2:0] source_j,
    output wire [4:0] frame_x,frame_z,
    output wire [13:0] raw,signs,
    output wire [97:0] site_use,site_join
);
    assign ce=phase==5;
    always_ff @(posedge clk)
        if (rst) phase<=0;
        else phase<=phase+1'b1;

    wire [5:0] measured;
    wire [7:0] measured_step;
    wire [575:0] events;
    wire [15:0] event_count;
    wire event_valid,control_fault,reply;
    wire dispatch;
    wire [5:0] code;
    wire [41:0] correction;
    wire [2:0] correction_valid,t_correction,t_correction_valid;
    walk_early #(.PACKED_X64(1)) controller(
        .flip(98'b0),.flip_lane(3'b0),.fault(control_fault),.dout(reply),
        .dispatch(dispatch),.code(code),
        .clk(clk),.rst(rst),.din(din),.ce(ce),.bits(bits),
        .correction(correction),.correction_valid(correction_valid),
        .t_correction(t_correction),.t_correction_valid(t_correction_valid),
        .active(active),.step(step),.retired(retired),.measured(measured),
        .event_valid(event_valid),.measured_step(measured_step),.events(events),
        .event_count(event_count),.frame_x(frame_x),.frame_z(frame_z),
        .frame_done(frame_done),.commit(commit),.start_j(start_j),.source_j(source_j),
        .raw(raw),.signs(signs),.site_use(site_use),.site_join(site_join));

    // Only the first row of the diagonal preparation changes the packed
    // meter. Retain all 240 incoming checks, then the 21 new comparisons.
    wire [20:0] wedge;
    walk_stream_taps taps(.clk(clk),.ce(ce),.bits(bits),.wedge(wedge));
    wire first_t=measured==22 && measured_step==0;
    wire [399:0] row_hits=first_t ? {139'b0,wedge,events[239:0]} : events[399:0];
    wire [15:0] count=first_t ? 16'd261 : event_count;
    wire row_valid=phase==6 && event_valid;
    wire row_last=measured==23 && measured_step==6;
    wire row_ready;
    logic [19:0] row_base;
    logic missed;
    always_ff @(posedge clk) begin
        if (rst) begin
            row_base<=0;
            missed<=0;
        end else if (row_valid) begin
            row_base<=row_base+count;
            if (!row_ready || count>400) missed<=1;
        end
    end

    wire [2:0] releases;
    wire [35:0] times;
    wire [125:0] delta;
    wire overflow,out_valid,out_end,out_last,decode_fault;
    wire [19:0] out_id;
`ifdef WALK_RESIDENT
    // At phase 6 dispatch and code hold the command chosen on the
    // previous edge, at step 50 or 95. Only PARK is implicit.
    wire install=phase==6 && (dispatch || (active==18 && step==51));
    wire [5:0] template_code=active==18 ? 6'd23 : code;
    wire [19:0] xy_addr;
    wire [11:0] xy_data,rom_en;
    wire [103:0] channel_addr;
    wire [523:0] channel_data;
    wire [311:0] rom_addr;
    wire [695:0] rom_data;
    wire memory_fault;
    walk_resident_store memory(.fault(memory_fault),.*);
`else
    wire memory_fault=0;
`endif
    walk_stream decoder(.commit(releases),.commit_time(times),.out_ready(1'b1),.*);
    walk_stream_receiver receiver(.pending(out_valid && !out_end),.fault(decode_fault),.*);
    assign fault=control_fault || decode_fault || missed || memory_fault;
    assign dout=reply && !fault;
endmodule
