// Stream *physical site* reports to the station. No masks, detection events,
// frame values or decisions arrive over the test interface. Each request
// advances a complete six-layer x 128-round lap, including its quiet prefix.
module walk_lake_cultivator_tb;
    reg clk=0,rst=0,start=0,step=0;
    reg [7:0] limit=0;
    reg [255:0] pins=0;
    wire [1279:0] gates;
    wire busy,valid,accepted,exhausted,fault;
    wire [15:0] tick;
    wire [268:0] detectors;
    wire [1:0] frame;
    wire [47:0] face;
    wire [2:0] isolated;
    wire [63:0] mask;
    walk_lake_cultivator dut(.*);
    walk_lake_cultivator_face align(.face(face),.mask(mask));

    task advance;
        begin #1; clk=1; #1; clk=0; #1; end
    endtask
    localparam integer STDIN='h80000000;
    integer command,upset,t;
    reg [255:0] sample [0:76];
    reg [255:0] buffer;
    reg [1279:0] presented;
    initial forever begin
        if($fscanf(STDIN,"%d",command)!=1) $finish;
        case(command)
            1,4: begin
                if($fscanf(STDIN,"%d",limit)!=1) $fatal(1,"limit");
                if(command==1) begin
                    rst=1; advance(); rst=0;
                end else if(busy || fault) $fatal(1,"unsafe rearm");
                start=1; advance(); start=0;
                if({fault,busy,valid,tick,isolated}!=={3'b010,19'b0}) $fatal(1,"reset");
                $display("READY");
                $fflush();
            end
            2: begin
                if(busy!==1 || $fscanf(STDIN,"%d",upset)!=1) $fatal(1,"idle");
                for(t=0;t<77;t=t+1) begin
                    if($fscanf(STDIN,"%b",buffer)!=1) $fatal(1,"site reports");
                    sample[t]=buffer;
                end
                for(t=0;t<768;t=t+1) begin
                    if(t==767) begin
                        // Disturb one or two independent decision paths.
                        if(upset & 1) dut.rail[1].unit.captured[0]=~dut.rail[1].unit.captured[0];
                        if(upset & 2) dut.rail[0].unit.captured[1]=~dut.rail[0].unit.captured[1];
                    end
                    // Read commands before step. Stall active layers with
                    // unknown pins and ensure the sequencer holds position.
                    step=0; pins='x;
                    #1; presented=gates;
                    if(t>=691) advance();
                    pins=t<691 ? 'x : sample[t-691];
                    step=1;
                    #1;
                    if(gates!==presented) $fatal(1,"unstable command");
                    if(t<691) begin
                        if(gates!==0) $fatal(1,"early issue");
                    end else $display("G %h",gates);
                    advance();
                    if(t<767 && {fault,busy,valid}!==3'b010) $fatal(1,"early decision");
                end
                step=0;
                #1;
                if(gates!==0 || (!fault && (!valid || busy!=(~accepted & ~exhausted))))
                    $fatal(1,"cut");
                $display("RESULT %d %d %d %h %h %h %d %d %h",
                         fault,accepted,exhausted,frame,face,detectors,tick,isolated,mask);
                $fflush();
            end
            3: $finish;
            default: $fatal(1,"unknown command");
        endcase
    end
endmodule
