// Transport test for the physical decoder. Use legal lifetime and FIFO
// transactions. Inject dense opaque payloads between dispatch and beat 0
// so every register, including normally quiet upper levels, is exercised.
// Stop before a decoder lane evaluates those synthetic payloads.
module walk_lake_turnout_spatial_tb;
    localparam integer D=7,P=16,H=328,N=28,W=99*N,BUS=99*4;
    localparam integer F=8,C=9,WL=16,DL=17,DATA=18,B=36,L=2*B;
    reg clk=0,rst=0,enter=0,leave=0,settle=0,accept=0,probe=0;
    reg [31:0] now=0;
    reg [9:0] row_count=1;
    reg [1:0] kind=0;
    reg [3:0] count=0;
    reg [95:0] ops=0;
    reg [83:0] source_word=0,clear_mask=0;
    reg [56*N-1:0] hits=0;
    wire busy,active,can_push,rejected,geometry_fault,received;
    wire [83:0] signs;
    wire [7:0] recharted;
    wire [3:0] reached;
    walk_lake_spatial dut(.*);

    wire [2*W-1:0] lane_state[0:L-1];
    wire [2*N-1:0] lane_events[0:L-1];
    for(genvar g=0;g<L;g=g+1) begin: inputs
        assign lane_state[g]=dut.unit[g].both;
        assign lane_events[g]=dut.unit[g].events;
    end

    task automatic pulse;
        begin #1 clk=1; #1 clk=0; #1; end
    endtask
    task automatic seek(input integer t);
        integer n;
        begin
            if(t>now) begin
                row_count=t-now; accept=1; pulse();
                accept=0; now=t; row_count=1;
                n=0;
                while(busy && n<64) begin pulse(); n=n+1; end
                if(busy || active || geometry_fault) $fatal(1,"bad empty prefix at %0d",t);
            end
        end
    endtask
    // Last accepted row preceding a physical pitch hop. No backdoor
    // assignments to the clocks, loop flags, switch timing or addresses.
    task automatic dispatch(input integer s,t);
        begin
            rst=1; pulse(); rst=0; now=0;
            seek(s-2*H);
            kind=0; count=2; ops={12'd19,12'd12};
            enter=1; pulse(); enter=0;
            seek(s-H);
            leave=1; pulse(); leave=0;
            kind=1; count=1; ops={2'd1,5'd19,5'd12};
            enter=1; pulse(); enter=0;
            seek(t-1);
            accept=1; pulse(); accept=0; now=t;
            if(!dut.shifting || dut.hops!==1 || dut.beat!==0 || dut.next_pitch!==t ||
               dut.work_time!==t-1 || dut.fill!==0 || geometry_fault)
                $fatal(1,"dispatch at %0d",t);
        end
    endtask

    // Known dense pattern and its complement exercise both polarities
    // at every bit. Use distinct streams for W/D and the two sectors.
    function automatic [W-1:0] pattern(input integer sector,input invert);
        reg [31:0] x;
        integer j;
        begin
            x=32'h63791bbc^(32'h6135ad47*sector);
            for(j=0;j<W;j=j+1) begin
                x={x[30:0],x[31]^x[21]^x[1]^x[0]};
                pattern[j]=x[0]^invert;
            end
        end
    endfunction
    function automatic odd_charge(input [W-1:0] bits);
        integer i,j;
        begin
            odd_charge=0;
            for(i=0;i<N;i=i+1) begin
                odd_charge=odd_charge^(bits[i]|bits[N+i]|bits[2*N+i]);
                for(j=0;j<3;j=j+1)
                    odd_charge=odd_charge^(|bits[3*N+32*(j*N+i)+:8]);
            end
        end
    endfunction
    function automatic integer panel(input integer side,t,delivered);
        begin
            if(t<delivered) panel=side ? DL : WL;
            else if(side) panel=DATA+(5+t/P)%C;
            else panel=F+(F-2+t/P)%F;
        end
    endfunction
    reg [W-1:0] payload[0:3];
    reg [N-1:0] events[0:3];
    reg [2:0] wsign,dsign;

    task automatic metadata(input integer t,w,d);
        integer wp,dp,a;
        reg [L-1:0] is_live,odd;
        reg [B-1:0] first,second,sx,sz,sm;
        reg [83:0] frame;
        begin
            wp=panel(0,t,w); dp=panel(1,t,d);
            is_live=0; odd=0; first=0; second=0; sx=0; sz=0; sm=0; frame=0;
            first[wp]=1; second[dp]=1;
            {sm[wp],sz[wp],sx[wp]}=wsign;
            {sm[dp],sz[dp],sx[dp]}=dsign;
            frame[3*12+:3]=wsign; frame[3*19+:3]=dsign;
            for(a=0;a<4;a=a+1) begin
                is_live[2*(a<2 ? wp : dp)+a%2]=1;
                odd[2*(a<2 ? wp : dp)+a%2]=odd_charge(payload[a]);
            end
            if(dut.loops!=={t<d,t<w} || dut.fcol!==(t/P)%F || dut.dcol!==(t/P)%C ||
               dut.offset!==(t/P)%7 || dut.w5!==wp || dut.d5!==dp ||
               dut.first!==first || dut.second!==second || dut.vertical!==(first|second) ||
               dut.occupied!==is_live || dut.open_end!==odd || dut.sx!==sx ||
               dut.sz!==sz || dut.sm!==sm || signs!==frame || geometry_fault)
                $fatal(1,"bad physical metadata at %0d W%0d D%0d",t,wp,dp);
        end
    endtask

    // w and d are delivery times (exclusive ends of the exit pitches).
    task automatic transfer(input integer s,w,d,t,input invert);
        integer a,q,b,from_p,to_p,slot,addr;
        reg [W-1:0] before_bank[0:L-1],after_bank[0:L-1];
        reg [W-1:0] expect_bits;
        reg [L*N-1:0] incoming;
        reg [L-1:0] engines;
        begin
            dispatch(s,t);
            if(dut.divert!=={t==d,t==w}) $fatal(1,"wrong exit order at %0d",t);
            wsign=invert ? 3'b010 : 3'b101;
            dsign=~wsign;
            incoming=0; engines=0;
            for(q=0;q<L;q=q+1) begin before_bank[q]=0; after_bank[q]=0; end
            for(a=0;a<4;a=a+1) begin
                from_p=panel(a/2,t-1,a<2 ? w : d);
                to_p=panel(a/2,t,a<2 ? w : d);
                q=2*from_p+a%2;
                payload[a]=pattern(a,invert);
                before_bank[q]=payload[a];
                after_bank[2*to_p+a%2]=payload[a];
                dut.bank[q]=payload[a];
                dut.occupied[q]=1;
                dut.open_end[q]=odd_charge(payload[a]);
                // Seed chosen so each bank also tests both parities.
                if(dut.open_end[q]!==((a==0 || a==3)^invert))
                    $fatal(1,"insufficient charge-parity coverage");
                {dut.sm[from_p],dut.sz[from_p],dut.sx[from_p]}=a<2 ? wsign : dsign;
                // One real queued comparison at the new virtual address.
                // Neither its detector bits nor its stamp may be retimed.
                slot=a<2 ? 12 : 19;
                addr=slot/7*7+(slot%7+t/P)%7;
                events[a]=(28'd1<<(a*5+1));
                hits[(2*addr+a%2)*N+:N]=events[a];
                incoming[(2*to_p+a%2)*N+:N]=events[a];
                if(a<2) engines[2*to_p+a%2]=1;
            end
            #1; metadata(t-1,w,d);
            if(!can_push || !busy) $fatal(1,"no FIFO space during hop");
            accept=1;
            for(b=1;b<=D;b=b+1) begin
                pulse();
                if(b==1) begin accept=0; hits=0; now=t+1; end
                if(dut.fill!==1 || dut.stamps[dut.rd]!==t)
                    $fatal(1,"lost queued row at beat %0d",b);
                // Every bit of every old and new bank. The low slice is
                // sent first. Check cleared loops and untouched gaps too.
                for(q=0;q<L;q=q+1) begin
                    expect_bits=(before_bank[q]>>(b*BUS)) | (after_bank[q]<<(W-b*BUS));
                    if(dut.bank[q]!==expect_bits)
                        $fatal(1,"bad bank %0d, beat %0d, delivery %0d",q,b,t);
                end
                metadata(b==D ? t : t-1,w,d);
            end
            if(!dut.pop || dut.head!==incoming || dut.stamp!==t)
                $fatal(1,"old physical address on queued comparison at %0d",t);
            pulse();
            if(dut.work_time!==t || dut.work_row!==incoming || dut.pending!==engines ||
               dut.fill!==0 || !dut.launch || geometry_fault)
                $fatal(1,"incorrect FIFO dispatch after transfer at %0d",t);
            // The W-side engines still consume both half states in the
            // guard, including the interval with just one half delivered.
            for(a=0;a<2;a=a+1) begin
                q=2*panel(0,t,w)+a;
                if(lane_state[q]!=={payload[2+a],payload[a]} ||
                   lane_events[q]!=={events[2+a],events[a]})
                    $fatal(1,"broken peer at %0d, sector %0d",t,a);
            end
        end
    endtask

    integer inv;
    initial begin
        for(inv=0;inv<2;inv=inv+1) begin
            transfer(672,688,800,688,inv);
            transfer(672,688,800,800,inv);
            transfer(680,816,800,800,inv);
            transfer(680,816,800,816,inv);
            transfer(928,944,944,944,inv);
        end
        // No release into an occupied vacancy or past an early leave.
        dispatch(672,688);
        dut.occupied[2*F]=1; pulse();
        if(!geometry_fault) $fatal(1,"occupied W vacancy accepted");
        dispatch(680,800);
        dut.occupied[2*DATA+1]=1; pulse();
        if(!geometry_fault) $fatal(1,"occupied D vacancy accepted");
        dispatch(672,688); pulse(); leave=1; pulse(); leave=0;
        if(!geometry_fault) $fatal(1,"guard ended with D5 still on loop");
        $display("PASS 10 physical transfers, both sectors and queued rows");
    end
endmodule
