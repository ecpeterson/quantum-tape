// Drive the physical FIFO without looking inside the state to generate
// inputs. Check bank ownership and the meter on an actual moving pair.
module walk_lake_flyby_spatial_tb #(parameter integer D=7);
    localparam integer P=2*D+2, H=(D+1)/2, N=D*H, B=34, L=68;
    localparam integer J=130*P, S=J+P, END_T=S+328;
    reg clk=0,rst=0,enter=0,leave=0,settle=0,accept=0,probe=0;
    reg [31:0] now=0;
    reg [9:0] row_count=1;
    reg [1:0] kind=1;
    reg [3:0] count=1;
    reg [95:0] ops={2'd1,5'd19,5'd12};
    reg [83:0] source_word=0,clear_mask=0;
    reg [56*N-1:0] hits=0;
    wire busy,active,can_push,rejected,geometry_fault,received;
    wire [83:0] signs;
    wire [7:0] recharted;
    wire [3:0] reached;

    walk_lake_spatial #(.D(D)) dut(.*);

    task automatic pulse;
        begin #1 clk=1; #1 clk=0; #1; end
    endtask
    task automatic reset;
        begin
            now=0; rst=1; pulse(); rst=0;
        end
    endtask
    task automatic push(input integer rows);
        begin
            while(!can_push) pulse();
            row_count=rows; accept=1; pulse();
            now=now+rows; row_count=1; accept=0; hits=0;
        end
    endtask
    task automatic seek(input integer t);
        begin
            while(now<t) begin
                push(t-now>1022 ? 1022 : t-now);
                while(busy) pulse();
                if(dut.fcol!==now/P%8 || dut.dcol!==now/P%9 ||
                    dut.offset!==now/P%7 || dut.next_pitch!==(now/P+1)*P)
                    $fatal(1,"bad compressed alignment at %0d",now);
            end
        end
    endtask
    task automatic open_pair;
        begin
            reset();
            seek(2);
            seek(J);
            enter=1; pulse(); enter=0;
            if(geometry_fault || !dut.paired || dut.fcol!==2 || dut.dcol!==4)
                $fatal(1,"aligned port did not open");
        end
    endtask
    task automatic detector(input integer slot,sector,u,v);
        integer addr;
        begin
            addr=slot/7*7+(slot%7+now/P)%7;
            hits[(2*addr+sector)*N+(u-1)*H+v]=1;
        end
    endtask
    integer w,d,hops,late_hops,full,checks;
    always @(posedge clk) begin
        if(rst) begin hops=0; late_hops=0; full=0; checks=0; end
        else if(dut.paired) begin
            if(dut.fill==2) full=1;
            if(dut.dispatch) begin
                w=8+(6+dut.stamp/P)%8;
                d=16+(5+dut.stamp/P)%9;
                if(dut.w5!==w || dut.d5!==d || dut.first!==(34'd1<<w) ||
                   dut.second!==(34'd1<<d) || dut.vertical!==(dut.first|dut.second))
                    $fatal(1,"wrong ownership at queued time %0d",dut.stamp);
                checks=checks+1;
            end
            if(dut.hop) begin
                hops=hops+1;
                if(active && dut.w5-8!=dut.d5-16) late_hops=late_hops+1;
            end
        end
    end
    task automatic finish;
        begin
            while(busy) pulse();
            leave=1; pulse(); leave=0;
            if(geometry_fault || dut.paired || now!=END_T || active || !full ||
               checks!=END_T-J || hops!=((END_T-J)/P))
                $fatal(1,"bad close at %0d, %0d comparisons, %0d hops",now,checks,hops);
        end
    endtask

    initial begin
        // The (0,7) reset pair gives hits 1,7,8 on the XX seam. A
        // measurement fault at the split also exercises transverse grace.
        open_pair();
        while(now<END_T) begin
            if(now==J+1 || now==J+7 || now==J+8) detector(12,1,D,1);
            if(D==7 && now==S) begin detector(12,0,3,3); detector(19,0,4,0); end
            push(1);
        end
        finish();
        if(rejected || received || reached!==4'b0011 || signs!==(84'd1<<(3*12+2)))
            $fatal(1,"wrong resident result %h, reached %h",signs,reached);

        if(D==7) begin
            // Two post-split XI faults: W5 layer 2 at S+2, D5 layer 1
            // at S+4. Known transverse rejection. The survivor walks
            // through both wraps in the guard and reaches the receiver.
            open_pair();
            while(now<END_T) begin
                if(now==S+2) detector(12,0,5,3);
                if(now==S+3) detector(12,0,5,2);
                if(now==S+4) detector(19,0,5,0);
                if(now==S+5) detector(19,0,4,0);
                push(1);
            end
            finish();
            if(!rejected || !received || reached!==4'b1111 || |signs || !late_hops)
                $fatal(1,"lost transverse rejection %h, reached %h",signs,reached);
        end

        // A wrong entry phase and a prematurely retired connection
        // must both prevent release.
        reset(); seek(J-2); enter=1; pulse(); enter=0;
        if(!geometry_fault) $fatal(1,"unaligned port accepted");
        open_pair(); seek(END_T-1); leave=1; pulse(); leave=0;
        if(!geometry_fault) $fatal(1,"early close accepted");
        $display("PASS moving pair distance %0d",D);
        $finish;
    end
    initial #100000 $fatal(1,"timeout");
endmodule
