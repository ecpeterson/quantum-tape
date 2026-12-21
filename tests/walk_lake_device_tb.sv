// Only local pins and the serial program enter the integrated device.
// The stored read bit is driven for exactly one physical row.
module walk_lake_device_tb;
    localparam integer M=28*64;
    reg clk=0,rst=1,load=0,din=0,in_valid=0,source_valid=0;
    reg [3:0] physical_raw=0;
    wire in_ready,probe,gate_valid,fault,source_ready,meter_ready,released,st_valid;
    wire [1:0] st_kind;
    wire [3:0] st_tick;
    wire [9:0] outframe;
    wire [6:0] fill;
    wire [60*M-1:0] gates;
    walk_lake_device dut(
        .in_pins({2*M{1'b0}}),.reader_face({M{1'b0}}),.meter_raw(4'd0),
        .meter_valid(1'b0),.source_signs(2'd0),.st_addr(),.st_phase(),
        .read_valid(),.read_bits(),.exhausted(),.aborted(),.*
    );
    task pulse;
        begin #2 clk=1; #2 clk=0; #2; end
    endtask
    integer scenario,y,i,row,diagnostics,cycles,peak,returned,waits;
    reg [87:0] packet;
    reg [60*M-1:0] plan;
    initial begin
        for(scenario=0;scenario<3;scenario=scenario+1) begin
            y=scenario==2; waits=0;
            rst=1; pulse(); rst=0;
            packet=y ? 88'ha1c08064da0038c0e6c1ae : 88'ha1c80045da003885dd3b0a;
            load=1;
            for(i=87;i>=0;i=i-1) begin din=packet[i]; pulse(); end
            load=0; pulse(); row=0; cycles=0; peak=0; diagnostics=0; returned=0;
            while(!released && cycles<4000) begin
                if(fault || meter_ready) $fatal(1,"unexpected fault or external meter at %d",row);
                if(scenario==0 && row==656 && !gate_valid) waits=waits+1;
                if(gate_valid) begin
`ifndef WALK_LAKE_DESCRIPTOR_ONLY
                    // The complete first gate plan must already be visible
                    // before we present either the raw sample or pin valid.
                    if(row==0) begin
                        plan=gates;
                        pulse();
                        if(!gate_valid || !(|plan) || gates!==plan || ^plan===1'bx)
                            $fatal(1,"missing or unstable plan");
                    end
                    if(row==3) begin $display("PLAN PASS"); $finish; end
`endif
                    if(st_valid !== (y && row>=328 && row<344) ||
                       (st_valid && (st_kind!=2 || st_tick!=row-328))) $fatal(1,"wrong MY visit");
                    if(|dut.emitter.init_z !== (row==(y?344:328)))
                        $fatal(1,"wrong birth %d",row);
                    // The original shared timer sampled one row early
                    // on this upset and silently cleared the WHEN bit.
                    if(scenario==1 && row==325) begin
                        if(dut.samples.replica[0].track.left!==3)
                            $fatal(1,"unexpected sampling clock");
                        dut.samples.replica[0].track.left[0]=0;
                    end
                    // Clean MX. Space the last pitch at 100 clocks per
                    // report. Measure when the next plan can launch.
                    if(scenario==0 && row>=640 && row<656) repeat(99) pulse();
                    if(scenario==0 && row==656) begin
                        $display("PLAN WAIT %0d",waits);
                        if(waits>6) $fatal(1,"delayed gate plan");
                    end
                    if(row==(y?343:327)) physical_raw=1;
                    if(y && row==384 && !returned) begin
                        if(!source_ready || fill!=56) $fatal(1,"bad stationary backlog");
                        source_valid=1; returned=1;
                    end else begin
                        in_valid=1; row=row+1;
                    end
                end else if(probe && in_ready) begin
                    if(outframe!==128) $fatal(1,"late frame update");
                    in_valid=1; diagnostics=diagnostics+1;
                end
                pulse(); in_valid=0; physical_raw=0; source_valid=0;
                if(fill>peak) peak=fill;
                cycles=cycles+1;
            end
            if(!released || fault || outframe!==128 || dut.core.mid!==1 ||
               dut.samples.bad!==(scenario==1 ? 3'b001 : 3'b000) || row!=672 || diagnostics!=657 ||
               peak!=(y?64:0)) $fatal(1,"failed read result %d %d %d",row,peak,outframe);
            $display("PASS %0d %0d %0d",y,row,peak);
        end
    end
endmodule
