// Whole-device regression. Only instrument readings and the serial program
// drive the DUT. The bench never supplies a schedule, syndrome or gate plan.
// Each offer is one row. Idle time is intentionally short to stress flow
// control. Station delays here are measured in acquired rows, not clocks.
module walk_lake_device_replay #(
    parameter integer FLYBY_WALK=4368, DATA_PHASE=0, FLYBY_JOIN=2080
);
`ifdef WALK_LAKE_FLYBY
    localparam integer M=34*64, WALK=FLYBY_WALK, TOTAL=WALK+657;
    wire [31:0] position;
    wire contact;
`elsif WALK_LAKE_TURNOUT
    localparam integer M=36*64, TOTAL=5025, WALK=4368;
    wire [31:0] position;
    wire [1:0] on_loop,exiting;
`elsif WALK_LAKE_STRIPS
    localparam integer M=34*64, TOTAL=4937, WALK=4280;
    wire [63:0] position;
    wire [3:0] walk;
    wire [1:0] st_row;
    wire [15:0] st_x;
`else
    localparam integer M=28*64, TOTAL=5025, WALK=4368;
`endif
    reg clk=0,rst=1,load=0,din=0,in_valid=0,source_valid=0,meter_valid=0;
    reg [2*M-1:0] in_pins=0;
    reg [M-1:0] reader_face=0;
    reg [1:0] source_signs=0;
    reg [3:0] meter_raw=0,physical_raw;
    wire in_ready,probe,gate_valid,source_ready,meter_ready,fault,released;
    wire aborted,exhausted,read_valid,st_valid;
    wire [4:0] read_bits,st_addr;
    wire [1:0] st_kind;
    wire [3:0] st_phase,st_tick;
    wire [9:0] outframe;
    wire [6:0] fill;
    wire [60*M-1:0] gates;
`ifdef WALK_LAKE_CULTIVATION
    wire cult_ready;
    wire [2:0] cult_slice;
    wire [1279:0] cult_gates;
    reg cult_valid=0;
    reg [255:0] cult_pins;
    reg [1279:0] expected_gate;
    integer station_file,slices=0,joins=0;
    localparam EXT=5;
`else
    localparam EXT=3;
`endif
    walk_lake_device #(.DATA_PHASE(DATA_PHASE)) dut(.*);

    integer prog,rows,stations,meters,plans,comparisons,results;
    integer n,i,cycles=0,delivered=0,row=0,returns=0,input_byte,external=0;
    reg [2*M-1:0] sample;
    reg [60*M-1:0] plan;
    reg [1:0] signs;
    reg [M-1:0] face;
    reg [3:0] poison,report,raw;
    integer cut,backlog;
    task pulse;
        begin
            #2 clk=1; #2 clk=0; #2;
            cycles=cycles+1;
            if(!rst && (fault!==0 || aborted!==0 || exhausted!==0 ||
                dut.core.control_bad!==0 || cycles>60000))
                $fatal(1,"device stopped at row %0d, cycle %0d",row,cycles);
        end
    endtask

    // Dequeue order, including empty rows. The terminal drain is observable
    // on the same pins, but must never issue a physical gate.
    always @(posedge clk) if(!rst && dut.row_valid && dut.row_ready) begin
        if(dut.core.now!==delivered || dut.row_count!==1 ||
           ^dut.core.comparison===1'bx || probe!==(delivered>=WALK))
            $fatal(1,"wrong decoder row at %0d",delivered);
        if(|dut.core.comparison)
            $fdisplay(comparisons,"%0d %0h",delivered,dut.core.comparison);
        delivered=delivered+1;
    end

    // Same format as the gate audit. All values are observed before any
    // report for the round. Check stability a second time on acceptance.
    task log_plan;
        begin
            plan=gates;
            $fwrite(plans,"%0d 1 %h %h %h %h %h %h %h %b %b %0d %0d %0d %0d",
                row,dut.emitter.live,dut.emitter.zz,dut.emitter.xx,
                dut.emitter.init_x,dut.emitter.init_z,dut.emitter.read_x,
                dut.emitter.read_z,dut.emitter.opening,dut.emitter.split,
                st_valid?st_kind+1:0,st_addr,st_phase,st_tick);
`ifdef WALK_LAKE_FLYBY
            if(position[15:0]!==row%128 || position[31:16]!==(row+16*DATA_PHASE)%144 ||
                ^gates===1'bx || !(|gates))
                $fatal(1,"bad four-strip plan at %0d",row);
`ifdef WALK_LAKE_CULTIVATION
            if(contact!==(row>=FLYBY_JOIN && row<FLYBY_JOIN+16))
                $fatal(1,"wrong Bell window at %0d",row);
            if(contact) joins=joins+1;
`else
            if(contact!==0) $fatal(1,"unexpected contact at %0d",row);
`endif
`elsif WALK_LAKE_TURNOUT
            if(position[15:0]!==row%128 || position[31:16]!==row%144 ||
                {on_loop,exiting}!==0 || ^gates===1'bx || !(|gates))
                $fatal(1,"bad six-row plan at %0d",row);
`elsif WALK_LAKE_STRIPS
            $fwrite(plans," %016h %h %0d %0d",position,walk,st_row,st_x);
`endif
`ifndef WALK_LAKE_DESCRIPTOR_ONLY
`ifndef WALK_LAKE_TURNOUT
`ifndef WALK_LAKE_FLYBY
            $fwrite(plans," %h",gates);
`endif
`endif
`endif
            $fdisplay(plans,"");
        end
    endtask

`ifdef WALK_LAKE_CULTIVATION
    task local_slice;
        begin
            if(in_ready || !gate_valid || probe || meter_ready || source_ready ||
               cult_slice!==slices%6 || row!=slices/6)
                $fatal(1,"unexpected local acquisition at %0d",row);
            if(!cult_slice) plan=gates;
            // One memory upset in the local counter must not shift the
            // gate schedule or any subsequent report acquisition.
            if(slices==112) begin
                dut.acquisition[1].track.slice[0]=~dut.acquisition[1].track.slice[0];
                #1;
            end
            if(slices>112 && dut.bad!==3'b010) $fatal(1,"lost rail isolation");
            if(slices%768<691) begin expected_gate=0; cult_pins='x; end
            else if($fscanf(station_file,"%b %h",cult_pins,expected_gate)!=2)
                $fatal(1,"missing local instruments");
            // Hold the offer on the last layer, and keep the physical
            // input invalid during quiet and active portions of the lap.
            if(slices%768==767 || slices%37==0) begin
                pulse();
                if(!cult_ready || cult_slice!==slices%6) $fatal(1,"lost local plan");
            end
            if(cult_gates!==expected_gate || plan!==gates) $fatal(1,"wrong gate at %0d",slices);
            cult_valid=1; pulse(); cult_valid=0; cult_pins='x;
            slices=slices+1;
        end
    endtask
`endif

    task acquire;
        begin
            if(row>=TOTAL || probe!==(row>=WALK) || gate_valid!==(row<WALK))
                $fatal(1,"wrong gate/probe boundary at %0d",row);
            if(gate_valid) log_plan();
            else if(row==WALK)
                $fdisplay(results,"probe %0d %0d",dut.core.mid,dut.core.known_frame);
            if($fscanf(rows,"%h %h",report,sample)!=2) $fatal(1,"missing row %0d",row);
            // Exercise held plans during the walk and around both samples.
            if(row%157==0 || report!=poison) begin
                pulse();
                if(!in_ready) $fatal(1,"withdrawn offer at %0d",row);
            end
            in_valid=1; in_pins=sample; physical_raw=report;
            #1;
            if(in_ready!==1 || (row<WALK && (gate_valid!==1 || plan!==gates)))
                $fatal(1,"plan depends on acquisition at %0d",row);
            pulse();
            in_valid=0; in_pins=0; physical_raw=poison;
            row=row+1;
            #1;
        end
    endtask

    task station;
        begin
            if($fscanf(stations,"%d %d %h %h",cut,backlog,signs,face)!=4 ||
               cut!=row || fill!=0) $fatal(1,"bad station request at %0d",row);
            // Invalidate both ports until the solver actually returns.
            source_signs=~signs; reader_face=~face;
            while(row<cut+backlog) begin
                if(!source_ready || !gate_valid || meter_ready || dut.core.now!=cut)
                    $fatal(1,"unexpected station progress at %0d",row);
                acquire();
            end
            if(fill!==backlog || !source_ready || dut.core.now!=cut)
                $fatal(1,"bad station backlog at %0d",row);
            source_signs=signs; reader_face=face; source_valid=1;
            pulse(); source_valid=0; source_signs=~signs; reader_face=~face;
            if(source_ready) $fatal(1,"repeated station request");
            returns=returns+1;
        end
    endtask

    initial begin
`ifdef WALK_LAKE_CULTIVATION
        station_file=$fopen("cult.txt","r");
`endif
        prog=$fopen("job.txt","r"); rows=$fopen("pins.txt","r");
        stations=$fopen("stations.txt","r"); meters=$fopen("meters.txt","r");
        plans=$fopen("plans.txt","w"); comparisons=$fopen("comparisons.txt","w");
        results=$fopen("results.txt","w");
        if($fscanf(prog,"%h %d",poison,n)!=2) $fatal(1,"malformed job");
        physical_raw=poison;
        pulse(); rst=0; load=1;
        for(i=0;i<8*n;i=i+1) begin
            if(i%8==0)
                if($fscanf(prog,"%h",input_byte)!=1) $fatal(1,"short job");
            din=input_byte[7-i%8]; pulse();
        end
        load=0; din=0; pulse();
        while(!released) begin
`ifdef WALK_LAKE_CULTIVATION
            if(cult_ready) local_slice();
            else
`endif
            if(source_ready) station();
            else if(in_ready) acquire();
            else if(meter_ready) begin
                if($fscanf(meters,"%h",raw)!=1) $fatal(1,"extra raw request at %0d",row);
                external=external+1;
                meter_raw=~raw; pulse();
                if(!meter_ready) $fatal(1,"advanced past invalid meter");
                meter_raw=raw; meter_valid=1; #1;
                if(dut.core.at_dock)
                    $fdisplay(results,"basis %0d %0d %0d",row,dut.core.value,dut.core.correction);
                pulse();
                meter_valid=0; meter_raw=~raw; #1;
            end else if(dut.core.state==dut.core.RETIRE) begin
                if(dut.core.block_index==46) begin
                    if(dut.consume!==1) $fatal(1,"paired read not consumed");
                    $fdisplay(results,"samples %0d",dut.stored);
                end
                $fwrite(results,"commit %0d %0d %0d %0d %0d",row,dut.core.block_index,
                    dut.core.value,dut.core.correction,dut.core.data_packet);
                pulse();
                $fdisplay(results," %0d %0d %0d",dut.core.mid,dut.core.data_frame,dut.core.known_frame);
            end else pulse();
        end
`ifdef WALK_LAKE_CULTIVATION
        if(joins!=16 || slices!=2*768) $fatal(1,"incorrect contact or retry count");
`endif
        if(row!=TOTAL || delivered!=TOTAL || external!=EXT || fill!=0 ||
           released!==1 || dut.core.active!==0 || read_valid!==0)
            $fatal(1,"bad completion at %0d/%0d",row,delivered);
        $fdisplay(results,"release %0d %0d %0d",returns,dut.core.mid,outframe);
        $finish;
    end
endmodule
