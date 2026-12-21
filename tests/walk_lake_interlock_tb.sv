// Force loss of an eligible pair on an otherwise acceptable physical
// offer. A transient loss must suppress both endpoints and latch.
module walk_lake_interlock_tb;
    reg clk=0,rst=1,load=0,din=0,in_valid=0;
    wire in_ready,gate_valid,fault,released,source_ready,meter_ready;
    wire [107519:0] gates;
    walk_lake_device dut(
        .in_pins(3584'b0),.reader_face(1792'b0),.physical_raw(4'd0),
        .meter_raw(4'd0),.meter_valid(1'b0),.source_valid(1'b0),.source_signs(2'd0),
        .st_valid(),.st_kind(),.st_addr(),.st_tick(),.st_phase(),.probe(),.fill(),
        .read_valid(),.read_bits(),.outframe(),.exhausted(),.aborted(),.*
    );
    task pulse;
        begin #2 clk=1; #2 clk=0; #2; end
    endtask
    integer i,toggles=0;
    reg [87:0] packet=88'ha1c80045da003885dd3b0a; // MX then WHEN
    always @(fault) if(in_valid) begin
        toggles=toggles+1;
        if(toggles>20) begin
            in_valid=0;
            $fatal(1,"nonsettling loss of quorum");
        end
    end
    task check_stop;
        begin
            if(fault!==1 || {in_ready,gate_valid,source_ready,meter_ready,released,
                 dut.core.accept,dut.core.local_cmd.accept,dut.emitter.issue,
                 dut.intake.backlog.push}!==0 || gates!==0)
                $fatal(1,"unsafe output after loss of quorum");
        end
    endtask
    initial begin
        pulse(); rst=0; load=1;
        for(i=87;i>=0;i=i-1) begin din=packet[i]; pulse(); end
        load=0; pulse();
        for(i=0;i<100 && !gate_valid;i=i+1) pulse();
        if(!gate_valid || fault) $fatal(1,"missing initial plan");
        force dut.core.replica[2].engine.accept=1'b1;
        pulse();
        release dut.core.replica[2].engine.accept;
        #1;
        if(dut.core.control_bad!==3'b100 || fault || !in_ready)
            $fatal(1,"expected C excluded");
        force dut.core.replica[1].engine.accept=1'b0;
        #1; in_valid=1; #1;
        if(dut.row_valid!==1) $fatal(1,"interlock withdrew its own input");
        check_stop();
        pulse();
        in_valid=0;
        release dut.core.replica[1].engine.accept;
        #1; check_stop();
        pulse(); check_stop();
        $display("PASS immediate and sticky interlock");
        $finish;
    end
endmodule
