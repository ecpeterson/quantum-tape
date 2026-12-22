// Decode the physical station addresses only on the observation port.
// An independent input-side mapping below follows the acquisition clock.
localparam integer PITCH=2*D+2;
`ifdef WALK_LAKE_FLYBY
localparam integer UNITS=2*(2*NF+2*ND);
function automatic integer logical_lane(input integer lane_id);
    logical_lane=2*dut.decoder.logical_slot(lane_id/2,dut.decoder.fcol,dut.decoder.dcol,
        2'b00)+lane_id%2;
endfunction
// Report the two owners on each actual decoder hop through the guard.
// Use the dispatch counters, which may lag physical acquisition.
integer half_id,src_panel,dst_panel;
always @(posedge clk) if(!rst) begin
    if(dut.decoder.dispatch && !probe &&
            (dut.decoder.fcol!==(dut.decoder.stamp/PITCH)%NF ||
             dut.decoder.dcol!==(dut.decoder.stamp/PITCH)%ND))
        $fatal(1,"flyby bank mismatch at %0d",dut.decoder.stamp);
    if(dut.decoder.hop && dut.decoder.paired && service)
        for(half_id=0;half_id<2;half_id=half_id+1) begin
            src_panel=half_id ? dut.decoder.d5 : dut.decoder.w5;
            dst_panel=dut.decoder.neighbor(src_panel,1);
            $fdisplay(service,"hop %0d %0d %0d %0d %0d %0d",dut.decoder.next_pitch,
                half_id,src_panel,dst_panel,dut.decoder.occupied[2*src_panel+:2],
                dut.decoder.beat+1);
        end
end
// One observation per L1 charge assigned the old label. Count these on
// commit, including an even number that cancels from the reported parity.
for(genvar w=2*NF+1;w<4*NF;w=w+2) begin: resident_commit
    wire [(D+1)/2-1:0] qualified=dut.decoder.unit[w].lane.residents;
    integer v;
    always @(posedge clk) if(!rst && service && dut.decoder.commit[w] && |qualified)
        for(v=0;v<(D+1)/2;v=v+1)
            if(qualified[v]) $fdisplay(service,"resident %0d %0d %0d %0d %0d",
                dut.decoder.work_time,w/2,dut.decoder.d5,v,
                dut.decoder.unit[w].lane.stack[1].before_u[32*(N-(D+1)/2+v)+:8]-1);
end
`elsif WALK_LAKE_TURNOUT
localparam integer UNITS=2*(2*NF+2*ND+2);
function automatic integer logical_lane(input integer lane_id);
    logical_lane=2*dut.decoder.logical_slot(lane_id/2,dut.decoder.fcol,dut.decoder.dcol,
        dut.decoder.loops)+lane_id%2;
endfunction
// Transfer checks use the physical bank inputs, independently of the
// decoder lane snapshot comparison. Record t as the first row after hop.
integer half_id,src_panel,dst_panel;
reg recording_pair=0;
always @(posedge clk) if(!rst) begin
    if(dut.decoder.start_pair) recording_pair<=1;
    if(dut.decoder.paired && dut.state==dut.CLOSE) recording_pair<=0;
    if(dut.decoder.hop && recording_pair && service) begin
        for(half_id=0;half_id<2;half_id=half_id+1) begin
            src_panel=half_id ? dut.decoder.d5 : dut.decoder.w5;
            dst_panel=dut.decoder.divert[half_id] ? (half_id ? 2*NF+3 : NF+1) :
                      dut.decoder.neighbor(src_panel,1);
            $fdisplay(service,"hop %0d %0d %0d %0d %0d %0d",dut.decoder.next_pitch,
                half_id,src_panel,dst_panel,dut.decoder.occupied[2*src_panel+:2],
                dut.decoder.beat+1);
        end
    end
end
`else
localparam integer UNITS=56;
function automatic integer logical_lane(input integer lane_id);
    logical_lane=14*(lane_id/14)+(lane_id%14+14-2*dut.decoder.offset)%14;
endfunction
`endif
for(genvar station=0;station<UNITS;station=station+1) begin: scope
    wire lane_clk=dut.decoder.unit[station].local_clk;
    wire [$clog2(UNITS)-1:0] other=dut.decoder.unit[station].other;
    wire [6*N-1:0] fine=dut.decoder.unit[station].lane.new_f;
    wire [1:0] sub=dut.decoder.unit[station].lane.snapshot;
    wire complete=dut.decoder.unit[station].lane.complete[0];
    integer pass;
    always @(posedge lane_clk) if(snapshots && !rst) begin
        #1;
        if(sub || complete) for(pass=sub ? sub : 1;pass<=(sub ? sub : 3);pass=pass+1) begin
            if(|fine[0+:3*N])
                $fdisplay(snapshots,"%0d 0 %0d %0d %0h",dut.decoder.work_time,pass,
                          logical_lane(station),fine[0+:3*N]);
            if(|fine[3*N+:3*N])
                $fdisplay(snapshots,"%0d 0 %0d %0d %0h",dut.decoder.work_time,pass,
                          logical_lane(other),fine[3*N+:3*N]);
        end
    end
    for(genvar level=1;level<=3;level=level+1) begin: plane
        integer at;
        wire [1:0] phase=dut.decoder.unit[station].lane.stack[level].plane.phase;
        wire [64*N-1:0] word_out=dut.decoder.unit[station].lane.after_u[level];
        always @(posedge lane_clk) if(snapshots && phase && !rst) begin
            at=phase;
            #1;
            if(|word_out[0+:32*N])
                $fdisplay(snapshots,"%0d %0d %0d %0d %0h",dut.decoder.work_time,level,at,
                          logical_lane(station),word_out[0+:32*N]);
            if(|word_out[32*N+:32*N])
                $fdisplay(snapshots,"%0d %0d %0d %0d %0h",dut.decoder.work_time,level,at,
                          logical_lane(other),word_out[32*N+:32*N]);
        end
    end
end

// 'wall_clock' includes the idle clock edges between detector reports.
// 'cycles' only counts simulated rising edges. Use 64 bits for long jobs.
longint wall_clock=0, due=-1, delay_total=0, queue_total=0, elapsed_rows=0;
longint arrival[0:DEPTH];
integer stalls=0,peak_delay=0,peak_fill=0,wait_rows=0,max_wait=0;
integer transfers=0,live_transfers=0,wraps=0,peak_lanes=0,service_begin=-1;
integer cost=0,period=100,waiting,compressed;
// The reader finishes later than the expansion to which it belongs.
// Count the required upstream storage separately from the lane FIFO.
integer reader_extra=0, reader_peak=0, reader_wait=0, reader_max=0;
reg catching_up=0;
integer boundary_slack=2147483647,meter_slack=2147483647;
longint physical_work=0;
reg exact;
initial begin
    exact=$test$plusargs("exact");
    if(!$value$plusargs("period=%d",period)) period=100;
    if(!$value$plusargs("reader_extra=%d",reader_extra)) reader_extra=0;
    if(reader_extra<0) $fatal(1,"invalid reader latency");
    if(period<1) $fatal(1,"invalid input period");
end
always @(posedge clk) if(!rst) begin
    if(meter_ready && meter_valid && due>=0 && due-wall_clock-1<meter_slack)
        meter_slack=due-wall_clock-1;
    if(dut.decoder.dispatch) begin
        if(!probe && dut.decoder.offset!==(dut.decoder.stamp/PITCH)%7)
            $fatal(1,"station mismatch at %0d",dut.decoder.stamp);
        service_begin=cycles;
        compressed=dut.decoder.span;
        waiting=wall_clock-arrival[dut.decoder.stamp%(DEPTH+1)];
        if(waiting>0) begin
            wait_rows=wait_rows+1;
            queue_total=queue_total+waiting;
            if(waiting>max_wait) max_wait=waiting;
        end
        if($countones(dut.decoder.work)>peak_lanes) peak_lanes=$countones(dut.decoder.work);
    end
    if(dut.decoder.hop) begin
        transfers=transfers+1;
        if(dut.active) live_transfers=live_transfers+1;
        if(dut.decoder.offset==6) wraps=wraps+1;
    end
end
task automatic account;
    begin
        wall_clock=wall_clock+1;
        if(dut.decoder.fill>peak_fill) peak_fill=dut.decoder.fill;
        if(service_begin>=0 && !dut.decoder.servicing) begin
            cost=cycles-service_begin;
            // A compressed run spans only idle rows, each costing one
            // clock plus one metadata shift on a full pitch boundary.
            if(service)
                $fdisplay(service,"physical %0d %0d %0d %0d %0d",
                          dut.decoder.work_time,compressed,cost,dut.decoder.offset,probe);
            elapsed_rows=elapsed_rows+cost+compressed-1;
            if(!probe) physical_work=physical_work+cost+compressed-1;
            if(compressed>1) cost=cost>1 ? 2 : 1;
            if(cost>peak) peak=cost;
            service_begin=-1;
        end
    end
endtask
