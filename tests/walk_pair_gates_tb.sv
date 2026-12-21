// Emit accepted bundles in template-code order. Include two-cycle stalls
// during issue and check stability before advancing the layer counter.
module walk_pair_gates_tb;
    reg clk=0,rst=1,start=0,enable=0;
    reg [39:0] descriptor,programs [0:4095];
    wire valid,last,layer_last,fault;
    wire [2:0] layer;
    wire [223:0] gates;
    wire [3:0] gate_count,read_count;
    wire [16:0] readout;
    wire [9:0] row_readout;
    wire [8:0] mpp_count;
    wire [263:0] packed_out={readout,row_readout,layer,gate_count,read_count,layer_last,last,gates};
    walk_pair_gates dut(.*);
    reg [263:0] hold;
    string folder;
    integer i,fd,count=0,pause_count=0;
    task tick;
        begin #1; clk=1; #1; clk=0; #1; end
    endtask
    initial begin
        if(!$value$plusargs("MICRO=%s",folder)) $fatal(1,"microcode");
        $readmemh({folder,"/gate_round.hex"},programs);
        fd=$fopen({folder,"/accepted.hex"},"w");
        tick(); rst=0;
        for(i=0;i<4096;i=i+1) if(programs[i]!=0) begin
            descriptor=programs[i]; start=1; tick(); start=0;
            count=0;
            while(!last) begin
                if(valid) begin
                    if(pause_count%17==0) begin
                        hold=packed_out;
                        enable=0;
                        tick(); tick();
                        if(valid!==1 || packed_out!==hold) $fatal(1,"unstable gate output");
                    end
                    pause_count=pause_count+1;
                    $fdisplay(fd,"%h",packed_out);
                end
                enable=1; tick(); count=count+1;
                if(fault || count>512 || mpp_count!==descriptor[8:0]) $fatal(1,"bad drive %d",i);
            end
            $fdisplay(fd,"%h",packed_out);
            enable=1; tick();
            if(fault || valid) $fatal(1,"bad gate end %d",i);
        end
        $fclose(fd);
        start=1; descriptor=0; tick();
        if(fault!==1) $fatal(1,"empty descriptor accepted");
        $finish;
    end
endmodule
