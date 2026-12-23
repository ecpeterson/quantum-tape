// Sparse per-pass words at the actual decoder clock, in logical slot order.
for(genvar lane_id=0;lane_id<UNITS;lane_id=lane_id+1) begin: scope
    wire lane_clk=`OBSERVED_DECODER.unit[lane_id].local_clk;
    wire [$clog2(UNITS)-1:0] other=`OBSERVED_DECODER.unit[lane_id].other;
    wire [6*N-1:0] fine=`OBSERVED_DECODER.unit[lane_id].lane.new_f;
    wire [1:0] sub=`OBSERVED_DECODER.unit[lane_id].lane.snapshot;
    wire complete=`OBSERVED_DECODER.unit[lane_id].lane.complete[0];
    integer pass;
    always @(posedge lane_clk) if(snapshots && !rst) begin
        #1;
        if(sub || complete) for(pass=sub ? sub : 1;pass<=(sub ? sub : 3);pass=pass+1) begin
            if(|fine[0+:3*N])
                $fdisplay(snapshots,"%0d 0 %0d %0d %0h",`OBSERVED_DECODER.work_time,pass,
                          logical_lane(lane_id),fine[0+:3*N]);
            if(|fine[3*N+:3*N])
                $fdisplay(snapshots,"%0d 0 %0d %0d %0h",`OBSERVED_DECODER.work_time,pass,
                          logical_lane(other),fine[3*N+:3*N]);
        end
    end
    for(genvar level=1;level<=3;level=level+1) begin: plane
        integer at;
        wire [1:0] phase=`OBSERVED_DECODER.unit[lane_id].lane.stack[level].plane.phase;
        wire [64*N-1:0] word_out=`OBSERVED_DECODER.unit[lane_id].lane.after_u[level];
        always @(posedge lane_clk) if(snapshots && phase && !rst) begin
            at=phase;
            #1;
            if(|word_out[0+:32*N])
                $fdisplay(snapshots,"%0d %0d %0d %0d %0h",`OBSERVED_DECODER.work_time,level,at,
                          logical_lane(lane_id),word_out[0+:32*N]);
            if(|word_out[32*N+:32*N])
                $fdisplay(snapshots,"%0d %0d %0d %0d %0h",`OBSERVED_DECODER.work_time,level,at,
                          logical_lane(other),word_out[32*N+:32*N]);
        end
    end
end
