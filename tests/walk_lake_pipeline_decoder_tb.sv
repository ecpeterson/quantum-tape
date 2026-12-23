// Directed B-profile checks. The only syndrome inputs are physical
// half-rows. The first two traces are the d=7 flying-seam witnesses,
// addressed to the lower lip of the new D4 receiver.
`include "walk_lake_pipeline_stages.svh"
module walk_lake_pipeline_decoder_tb;
    localparam integer J=2080, S=J+16;
    reg clk=0,rst=0,accept=0,probe=0,enter=0,leave=0,settle=0,birth_f0=0;
    reg first=0,read_y=0;
    reg [31:0] now=0;
    reg [5:0] stage=0;
    reg [1:0] leg=0;
    reg [10:0] stage_left=0;
    reg [9:0] row_count=1;
    reg [4351:0] pins=0;
    reg [83:0] source_word=0,clear_mask=0;
    wire [83:0] signs;
    wire [1567:0] comparison;
    wire busy,active,rejected,fault,pin_pending;
    walk_lake_pipeline_decoder #(.DATA_PHASE(1)) dut(.*);

    task automatic pulse;
        begin #1 clk=1; #1 clk=0; #1; end
    endtask
    task automatic reset;
        begin
            now=0; rst=1; pulse(); rst=0;
        end
    endtask
    task automatic start(input integer which,n);
        begin
            stage=which; stage_left=n; first=1;
            enter=1; pulse(); enter=0;
            source_word=0;
        end
    endtask
    task automatic push(input integer n);
        begin
            row_count=n; accept=1; pulse(); accept=0;
            now=now+n; pins=0; first=0; stage_left=stage_left-n;
            while(busy) pulse();
        end
    endtask
    task automatic finish;
        begin
            while(stage_left>0) push((active || pin_pending) ? 1 :
                                     stage_left>1022 ? 1022 : stage_left);
            leave=1; pulse(); leave=0;
            if(fault) $fatal(1,"decoder fault at %0d",now);
        end
    endtask
    task automatic data_pin(input integer slot,x,y);
        begin
            pins[1024+((8*(slot+1)+now/2+x)%72)*8+y]=1;
        end
    endtask
    task automatic w5_pin(input integer x,y);
        begin
            pins[512+((48+now/2+x)%64)*8+y]=1;
        end
    endtask
    task automatic bell;
        begin
            reset();
            start(`BP_SUPPLY,128); finish();
            // W0/W6 X prep coincides with a D3/D4 Z retirement.
            // Neither a wrong-basis incoming W6 center nor a wrong-
            // basis final D3 expansion may create a detector.
            start(`BP_PREP,328);
            pins[512+((56+now/2+1)%64)*8+1]=1;
            #1; if(|comparison) $fatal(1,"wrong prep basis");
            push(1); push(326);
            pins[2176+1024+((32+(now+1)/2)%72)*8+1]=1;
            #1; if(|comparison) $fatal(1,"wrong readout basis");
            push(1); finish();
            if(pin_pending) $fatal(1,"kept dead D3 expansion");
            start(`BP_WZZ,328); finish();
            start(`BP_BIRTH,328);
            data_pin(3,1,1); data_pin(4,0,1); w5_pin(0,1);
            #1; if(|comparison) $fatal(1,"mixed-basis split prep");
            push(1); finish();
            start(`BP_WAIT,J-now); finish();
            start(`BP_BELL,16);
        end
    endtask
    initial begin
        // A center on the opening cut is suppressed. The later low-lip
        // hits at 1,7,8 become W5 seam charges and pay the XX meter.
        bell();
        data_pin(4,3,0);
        #1; if(|comparison) $fatal(1,"compared an unborn seam");
        push(1);
        while(now<S) begin
            if(now==J+1 || now==J+7 || now==J+8) data_pin(4,3,0);
            push(1);
        end
        finish();
        start(`BP_BELL_GUARD,328); finish();
        if(active || rejected || signs!==(84'd1<<38))
            $fatal(1,"incorrect D4 seam meter %h",signs);

        // A known two-fault transverse rejection must survive the
        // split and both strips wrapping independently in the guard.
        bell(); finish();
        start(`BP_BELL_GUARD,328);
        push(2);
        w5_pin(5,7); push(1);
        w5_pin(5,5); push(1);
        data_pin(4,5,1); push(1);
        data_pin(4,4,0); push(1);
        finish();
        if(!rejected || active || |signs || dut.decoder.reached!==4'b1111)
            $fatal(1,"lost the unresolved transverse charge");

        // A verdict can arrive during the suffix. Its frame must stay
        // live while old D4 receives the MY correction and both fresh
        // Z+ histories acquire nonzero X signs in their spare banks.
        reset(); read_y=1;
        start(`BP_WAIT,136); finish();
        start(`BP_READ,328); push(248);
        source_word=3; birth_f0=1; pulse(); birth_f0=0; source_word=0;
        finish();
        source_word=84'd2<<54;
        start(`BP_MY,16); finish();
        start(`BP_RESET,328);
        data_pin(3,1,1); data_pin(4,1,1);
        data_pin(3,0,1); data_pin(4,0,1); // wrong basis at birth
        push(1); finish();
        if(signs!==((84'd1<<72)|(84'd1<<75)|(84'd2<<54)|3))
            $fatal(1,"old D and fresh V signs mixed %h",signs);
        clear_mask=84'd63<<51; settle=1; pulse(); settle=0;
        if(fault || rejected || signs!==((84'd1<<51)|(84'd1<<54)|3))
            $fatal(1,"renewal lost history or buffered F0 %h",signs);

        // A caller cannot skip over even a single nonempty input row.
        data_pin(3,1,1); push(2);
        if(!fault) $fatal(1,"compressed a live detector");
        $display("PASS D4 seam, delayed split, renewal and F0");
        $finish;
    end
    initial #100000 $fatal(1,"timeout");
endmodule
