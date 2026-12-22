// Station and moving device share acquisition time. A single accepted
// walking row advances six sublayers even when the bench compresses idle
// input. During a stall both clocks hold their physical position.
wire herald=dut.block_index==47;
wire [7:0] station_limit={6'd0,cultivation_limit};
reg station_clk=0,station_step=0;
reg [255:0] report_rows[0:76];
reg [255:0] station_pins;
wire [1279:0] station_gates;
wire station_busy,station_valid,station_accepted,station_exhausted,station_fault;
wire [15:0] station_tick;
wire [268:0] station_detectors;
wire [1:0] station_frame;
wire [47:0] station_face;
wire [63:0] station_mask_f0;
walk_lake_cultivator station(
    .clk(station_clk),.rst(rst),.start(cultivation_start),.step(station_step),
    .limit(station_limit),.pins(station_pins),.gates(station_gates),
    .busy(station_busy),.valid(station_valid),.accepted(station_accepted),
    .exhausted(station_exhausted),.fault(station_fault),.tick(station_tick),
    .detectors(station_detectors),.frame(station_frame),.face(station_face),
    .isolated()
);
walk_lake_cultivator_face handoff(.face(station_face),.mask(station_mask_f0));

// No new transaction on the stationary reader link. The accepted
// measurement mask contributes once on F0's first contraction edge,
// before the comoving projection and before any row buffering.
reg handoff_pending=0;
always @(posedge clk) begin
    if(rst || acquire) handoff_pending<=0;
    else if(herald && meter_ready && meter_valid) handoff_pending<=station_accepted;
end
wire [PIN_BITS-1:0] connected_pins={pins[PIN_BITS-1:64],
    pins[63:0] ^ (handoff_pending ? station_mask_f0 : 64'd0)};

task automatic read_station;
    integer j;
    reg [255:0] row;
    begin
        if(!station_busy || now!=station_tick || dut.remaining!=128)
            $fatal(1,"station out of phase at %0d",now);
        for(j=0;j<77;j=j+1) begin
            if($fscanf(STDIN,"%b",row)!=1) $fatal(1,"missing station pins");
            report_rows[j]=row;
        end
    end
endtask

task automatic station_pulse;
    begin #1 station_clk=1; #1 station_clk=0; #1; end
endtask

// A full gate log retains every sublayer, including F7/F0 during the
// attempt. Only the descriptor build may compress multiple rows.
`ifndef WALK_LAKE_DESCRIPTOR_ONLY
reg [6*5*PIN_BITS-1:0] combined_gates;
`endif
task automatic station_acquire(input integer time0,rows_in);
    integer j,u,l;
    begin
`ifndef WALK_LAKE_DESCRIPTOR_ONLY
        combined_gates=gate_words;
`endif
        if(handoff_pending && (time0!=station_tick || position[15:0]!=0 ||
            !live[seam_bank] || init_x[seam_bank] || init_z[seam_bank] || st_valid))
            $fatal(1,"F0 did not inherit a live input at %0d",time0);
        if(herald) begin
            if(|live[13:0] || st_valid || !station_busy)
                $fatal(1,"station footprint occupied at %0d",time0);
            for(j=0;j<6*rows_in;j=j+1) begin
                u=6*(time0%128)+j;
                station_pins=u<691 ? 'x : report_rows[u-691];
                station_step=1;
                #1;
                if(station_fault || (u<691 && station_gates!==0))
                    $fatal(1,"invalid station gate at %0d",u);
`ifndef WALK_LAKE_DESCRIPTOR_ONLY
                l=j*5*PIN_BITS;
                if(rows_in!=1 || gate_words[l+:640]!==0 || gate_words[l+7*640+:640]!==0)
                    $fatal(1,"F7/F0 gate collision");
                combined_gates[l+7*640+:640]=station_gates[639:0];
                combined_gates[l+:640]=station_gates[1279:640];
`endif
                station_pulse();
                if(station_fault || station_valid!==(u==767))
                    $fatal(1,"station cut at wrong layer %0d",u);
            end
            station_step=0;
        end
    end
endtask
