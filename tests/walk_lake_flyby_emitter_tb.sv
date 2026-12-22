// Uncompressed physical clock. Stall at an opening, split and guard,
// then challenge the port with a mistimed issue and independent upsets.
module walk_lake_flyby_emitter_tb;
    localparam integer P=16, SLOT=328, START=58*P, STOP=START+P, DONE=STOP+SLOT;
    reg clk=0,rst=1,step=0;
    reg [102:0] layer=0;
    wire [2:0] isolated,bank;
    wire [3:0] phase;
    wire [31:0] position;
    wire [27:0] xx;
    wire [60*34*64-1:0] gates;
    wire fault,ready,opening,split,guard,guard_last,issue,contact;
    walk_lake_flyby_emitter dut(
        .layers({3{layer}}), .excluded(3'd0), .inhibit(1'b0),
        .live(), .init_x(), .init_z(), .read_x(), .read_z(), .zz(),
        .st_valid(), .st_kind(), .st_addr(), .st_phase(), .st_tick(),
        .max_span(), .*
    );
    task cycle;
        begin #1 clk=1; #1 clk=0; #1; end
    endtask
    task send(input [1:0] kind,input [3:0] count,input [95:0] ops);
        begin
            if(ready!==1) $fatal(1,"issue blocked");
            step=0; layer={1'b1,kind,count,ops}; cycle();
            layer=0; step=1; #1;
        end
    endtask
    integer t;
    task verify;
        reg active;
        begin
            #1;
            active=(t>=START && t<STOP);
            if(fault!==0 || issue!==step || position[15:0]!==t%(8*P) ||
               position[31:16]!==t%(9*P) || phase!==t%P || bank!==t/P%7)
                $fatal(1,"bad address or strobe at %0d",t);
            if(contact!==active || xx!==(active ? 28'b1<<(7+(5+bank)%7) : 28'b0) ||
               opening!==(t==START) || split!==(t==STOP-1) ||
               guard!==(t>=STOP && t<DONE) || guard_last!==(t==DONE-1))
                $fatal(1,"bad seam at %0d",t);
            if(ready!==((t>=SLOT && t<START) || t>=DONE))
                $fatal(1,"bad admission at %0d",t);
        end
    endtask
    initial begin
        cycle(); rst=0; #1;
        send(0,2,96'h01300c); // W5,D5 fresh |0>
        for(t=0;t<=DONE;t=t+1) begin
            if(t==START) send(1,1,96'h66c);
            if(t==START || t==STOP-1 || t==STOP || t==DONE-1) begin
                step=0; verify(); cycle(); verify(); step=1;
            end
            verify();
`ifndef WALK_LAKE_DESCRIPTOR_ONLY
            // Observe the actual six-layer bus driven by this clock,
            // including both ordinary rounds adjoining the joint.
            if(t>=START-1 && t<=STOP) $display("%0h",gates);
`endif
            if(t<DONE) cycle();
        end
        // Both patches still exist, but have vacated the aperture.
        send(1,1,96'h66c);
        if(fault!==1 || contact!==0 || issue!==0) $fatal(1,"accepted a late port");
        cycle();
        if(fault!==1 || ready!==0) $fatal(1,"port fault lost");
        step=0; rst=1; cycle(); rst=0; step=1; #1;
        dut.port.replica[0].track.f=1; #1;
        if(fault!==0 || isolated!==1 || issue!==1 || position!==0)
            $fatal(1,"failed to isolate a bad trajectory");
        cycle();
        dut.port.replica[0].track.f=1;
        dut.port.replica[1].track.d=2; #1;
        if(fault!==1 || issue!==0 || ready!==0) $fatal(1,"failed to stop on lost quorum");
        cycle();
        dut.port.replica[1].track.d=2; #1;
        if(fault!==1 || issue!==0) $fatal(1,"loss of quorum not sticky");
        $finish(0);
    end
endmodule
