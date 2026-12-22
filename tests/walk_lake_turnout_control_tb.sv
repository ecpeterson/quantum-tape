// Black-box motion scoreboards use absolute accepted round number. Only
// the upset tests below touch the triplicated storage directly.
module walk_lake_turnout_control_tb #(parameter integer NF=8);
    localparam integer P=16, H=328;
    reg clk=0,rst=1,step=0,split,guard_last;
    reg [4:0] delta;
    reg [3:0] phase;
    reg [2:0] bank,excluded;
    reg [27:0] zz,xx,init_z,read_x,read_z;
    wire [31:0] position;
    wire [1:0] on_loop,exiting;
    wire [2:0] isolated;
    wire fault;
    walk_lake_turnout #(.NF(NF)) dut(.*);
    integer t;

    task automatic pulse;
        begin #1 clk=1; #1 clk=0; #1; end
    endtask
    task automatic blank;
        begin
            step=0; split=0; guard_last=0; delta=1;
            phase=t%P; bank=t/P%7; excluded=0;
            zz=0; xx=0; init_z=0; read_x=0; read_z=0;
        end
    endtask
    task automatic restart;
        begin t=0; blank(); rst=1; pulse(); rst=0; end
    endtask
    function automatic integer addr(input integer q);
        addr=q/7*7+(q%7+t/P)%7;
    endfunction
    task automatic sample(input [1:0] riding,divert,input [2:0] mask);
        begin
            #1;
            if(fault!==0 || isolated!==mask ||
               position[15:0]!==t%(NF*P) || position[31:16]!==t%(9*P) ||
               on_loop!==riding || exiting!==divert)
                $fatal(1,"round %0d position %h on_loop %b exit %b isolation %b fault %b",
                       t,position,on_loop,exiting,isolated,fault);
        end
    endtask
    task automatic stopped;
        begin
            #1;
            if(fault!==1) $fatal(1,"unsafe turnout at round %0d",t);
            pulse(); blank(); #1;
            if(fault!==1) $fatal(1,"interlock lost at round %0d",t);
        end
    endtask
    task automatic advance;
        begin step=1; pulse(); t=t+delta; blank(); end
    endtask
    task automatic birth;
        begin init_z[addr(12)]=1; init_z[addr(19)]=1; end
    endtask

    // w and d are the first rounds with W5 and D5 respectively at the
    // lab vacancy after the split. No assumption that their order agrees.
    task automatic delivery(input integer s,w,d, input compact);
        reg [1:0] riding,divert;
        begin
            while(t<s+H) begin
                if(t==s-2*H) birth();
                if(t>=s-H && t<s) begin
                    xx[addr(12)]=1; // W5-D5
                    zz[addr(13)]=1; // W6-W0
                    xx[addr(16)]=1; // D2-V2
                end
                split=t==s-1;
                guard_last=t==s+H-1;
                riding={t>=s-2*H && t<d+P,t>=s-2*H && t<w+P};
                divert={t>=d && t<d+P,t>=w && t<w+P};
                if(compact && t>=s && t<s+H-1) begin
                    delta=P-phase;
                    if(delta>s+H-1-t) delta=s+H-1-t;
                end
                sample(riding,divert,0);
                // Keep acquisition stalled on boundary rows and throughout
                // the turnout. No arm, switch or pitch may double-advance.
                if(|init_z || split || guard_last || |divert || phase==0) begin
                    pulse(); pulse(); sample(riding,divert,0);
                end
                advance();
            end
            zz[addr(12)]=1; xx[addr(0)]=1; // W5-W6 and F0-W0 now legal
            sample(0,0,0);
            advance();
        end
    endtask

    task automatic invalid_operations;
        integer q;
        begin
            // Gaps in the two physical pairs.
            for(q=0;q<28;q=q+1) if(q==6 || q==11 || q==20 || q==27) begin
                restart(); zz[q]=1; stopped();
            end
            // F5/F6 are displaced from W5/W6. The sole installed W-D
            // edge needs a fresh pair on the two loop panels.
            for(q=5;q<=13;q=q+1) begin
                restart(); xx[q]=1; stopped();
            end
            // A contact or read on a reserved vacancy is still illegal.
            for(q=0;q<6;q=q+1) begin
                restart(); birth(); advance();
                case(q)
                    0: zz[12]=1;
                    1: zz[18]=1;
                    2: zz[19]=1;
                    3: xx[19]=1;
                    4: read_x[12]=1;
                    5: read_z[19]=1;
                endcase
                stopped();
            end
        end
    endtask

    // Split with both halves ready to go, then try to consume the last
    // guard one round early. The inclusive final outgoing cut is legal.
    task automatic crossing(input integer until_t);
        begin
            restart();
            while(t<until_t) begin
                if(t==928-2*H) birth();
                if(t>=928-H && t<928) xx[addr(12)]=1;
                split=t==927;
                sample(t>=928-2*H ? 3 : 0,t>=928 ? 3 : 0,0);
                advance();
            end
        end
    endtask

    task automatic upsets;
        begin
            // Flip a stored W5 switch bit while D5 also exits. Returning
            // it to normal must not undo its exclusion.
            crossing(932);
            dut.replica[1].track.switching[0]=0;
            sample(3,3,2); pulse();
            dut.replica[1].track.switching[0]=1;
            sample(3,3,2); advance(); sample(3,3,2);
            dut.replica[2].track.d[4]=~dut.replica[2].track.d[4];
            stopped();
            dut.replica[2].track.d[4]=~dut.replica[2].track.d[4];
            stopped();

            // Distinct simultaneous bad positions cannot be combined
            // into one trustworthy projection, even with correct phases.
            restart();
            dut.replica[0].track.f=16;
            dut.replica[2].track.d=16;
            stopped();
            restart(); excluded=4;
            dut.replica[0].track.riding=1;
            stopped();
        end
    endtask

    // The reference split at 200912 has the same two physical offsets
    // as round 1616 for 24/9 panels. W5 would need 24 extra guard rounds.
    task automatic short_guard;
        begin
            restart();
            while(t<1616+H-1) begin
                if(t==1616-2*H) birth();
                if(t>=1616-H && t<1616) xx[addr(12)]=1;
                split=t==1615;
                sample(t<1616-2*H ? 0 : t<1664 ? 3 : 1,
                       t>=1648 && t<1664 ? 2 : 0,0);
                advance();
            end
            guard_last=1;
            stopped();
        end
    endtask

    initial begin
        if(NF==24) short_guard();
        else begin
            restart(); delivery(672,672,784,0); // aligned W first
            delivery(1824,1824,1936,1);         // next pair without reset
            restart(); delivery(680,800,784,0); // mid-pitch, D first
            restart(); delivery(784,800,784,1); // aligned D first
            restart(); delivery(824,928,928,0); // wait for both
            restart(); delivery(928,928,928,0); // both at split
            invalid_operations();
            crossing(942); guard_last=1; stopped();
            crossing(943); guard_last=1; sample(3,3,0);
            advance(); sample(0,0,0);
            upsets();
        end
        $display("PASS walking turnout control");
    end
endmodule
