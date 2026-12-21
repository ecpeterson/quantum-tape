// Exhaust the virtual decoder interface. Only this testbench can read the
// original image. Pointers in the two layouts are deliberately independent.
module walk_pair_stencil_tb;
    import "DPI-C" function int grid_open(input string name);
    import "DPI-C" function void grid_read(input int unsigned address,output bit [127:0] value);
    reg clk=0, rst=1, bind_row=0;
    reg [11:0] instruction=0;
    reg [232:0] station [0:4095];
    wire [53:0] layout_word=station[instruction][232:179];
    reg [31:0] addr_a=0, addr_b=0;
    wire [127:0] data_a,data_b;
    wire fault;
    walk_pair_stencil dut(.*);

    string path,rom;
    integer pass_id,code,t,v,k,i,duration,n;
    integer rows=0,detectors=0;
    integer pages [0:3];
    bit [127:0] header,reference,ptrs,lengths,first,last;
    reg [127:0] pointers,mask;
    reg [31:0] base,old,offset,old_offset;

    task tick;
        begin
            #1; clk=1; #1; clk=0;
            if(!rst && fault!==0)
                $fatal(1,"stencil fault at instruction %h ports %h %h",instruction,addr_a,addr_b);
        end
    endtask

    initial begin
        if(!$value$plusargs("MICRO=%s",path) || !$value$plusargs("GRID_ROM=%s",rom))
            $fatal(1,"missing microcode or reference");
        if(!grid_open(rom)) $fatal(1,"cannot open reference");
        $readmemh({path,"/station.hex"},station);
        for(k=0;k<4;k=k+1) pages[k]=0;
        tick();
        rst=0;
        bind_row=1;
        for(code=1;code<=15;code=code+1) begin
            grid_read(code,header);
            duration={16'd0,header[67:52]};
            for(t=0;t<=duration;t=t+1) begin
                instruction={code[3:0],t[7:0]};
                tick();
                rows=rows+1;
            end
        end
        bind_row=0;
        for(pass_id=1;pass_id<=16;pass_id=pass_id+1) begin
            code=pass_id;
            if(pass_id==16) begin
                $display("Coverage %0d %0d %0d %0d %0d %0d",rows,detectors,
                         pages[0],pages[1],pages[2],pages[3]);
                // Exercise the remap of the already executed FIX0 prefix
                // into the FIX1 sign convention without issuing FIX1.
                addr_a=0; addr_b=0;
                rst=1;
                tick();
                rst=0;
                bind_row=1;
                for(t=0;t<=64;t=t+1) begin
                    instruction={4'd5,t[7:0]};
                    tick();
                end
                bind_row=0;
                code=6;
            end
            grid_read(code,header);
            addr_a=code;
            addr_b=0;
            tick();
            if(data_a[99:32]!==header[99:32])
                $fatal(1,"code %d bad header %h expected %h",code,data_a,header);
            base=data_a[31:0];
            old=header[31:0];
            offset={4'd0,data_a[127:100]};
            old_offset={4'd0,header[127:100]};
            n={12'd0,header[51:32]};
            duration={16'd0,header[67:52]};
            for(t=0;t<=duration;t=t+1) begin
                addr_a=offset+t;
                addr_b=addr_a+1;
                grid_read(old_offset+t,first);
                grid_read(old_offset+t+1,last);
                tick();
                if(data_a[19:0]!==first[19:0] || data_b[19:0]!==last[19:0])
                    $fatal(1,"code %d t %d limits %d %d expected %d %d",code,t,
                        data_a[19:0],data_b[19:0],first[19:0],last[19:0]);
            end
            if(pass_id==16) begin
                grid_read(old_offset+65,last);
                n={12'd0,last[19:0]}-1;
            end
            for(v=0;v<n;v=v+1) begin
                addr_a=base+3*v;
                addr_b=0;
                grid_read(old+3*v,reference);
                tick();
                if(data_a[35:0]!==reference[35:0])
                    $fatal(1,"code %d v %d wrong position %h expected %h",code,v+1,data_a,reference);
                detectors=detectors+1;
                addr_a=base+3*v+1;
                addr_b=addr_a+1;
                grid_read(old+3*v+1,ptrs);
                grid_read(old+3*v+2,lengths);
                tick();
                if(data_b[63:0]!==lengths[63:0])
                    $fatal(1,"code %d v %d wrong counts %h expected %h",code,v+1,data_b,lengths);
                pointers=data_a;
                addr_b=0;
                for(k=0;k<4;k=k+1) begin
                    // The inverse lookup additionally carries the last-hit
                    // time. Filter queries clip it to the acquired prefix.
                    case(k)
                        0: mask={34'd0,{94{1'b1}}};
                        1: mask={18'd0,{110{1'b1}}};
                        2: mask={108'd0,{20{1'b1}}};
                        default: mask={94'd0,{34{1'b1}}};
                    endcase
                    for(i=0;i<{16'd0,lengths[16*k+:16]};i=i+1) begin
                        addr_a=pointers[32*k+:32]+i;
                        grid_read(ptrs[32*k+:32]+i,reference);
                        tick();
                        if((data_a&mask)!==(reference&mask))
                            $fatal(1,"code %d v %d lane %d row %d addr %h got %h expected %h",
                                   code,v+1,k,i,addr_a,data_a,reference);
                        pages[k]=pages[k]+1;
                    end
                end
            end
            $display("Checked %0d detectors of code %0d",n,code);
        end
        // The first unissued row has no such fallback.
        addr_a=base+3*n;
        addr_b=0;
        #1; clk=1; #1; clk=0;
        if(fault!==1) $fatal(1,"accepted unissued FIX1 row");
        $display("Verified adaptive prefix and unavailable suffix");
        $finish;
    end
endmodule
