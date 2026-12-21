// Opposite values on every pin except its own single acquisition edge.
// A held offer may not count as a read, including at the two endpoints.
module walk_lake_samples_tb;
    reg clk=0,rst=1,arm=0,step=0,consume=0;
    reg [3:0] physical_raw=0;
    reg [1:0] late=0;
    wire [3:0] data;
    wire pending,valid,fault;
    walk_lake_samples dut(.span(10'd1),.*);
    task pulse;
        begin #2 clk=1; #2 clk=0; #2; end
    endtask
    integer v,n,basis,rows;
    initial begin
        // X/X, Y/X, X/Y and a single damaged acquisition path for X/Y.
        for(basis=0;basis<4;basis=basis+1) for(v=0;v<4;v=v+1) begin
            rst=1; pulse(); rst=0;
            late=basis==3 ? 2 : basis;
            rows=late ? 344 : 328;
            arm=1; pulse(); arm=0;
            for(n=1;n<=rows;n=n+1) begin
                step=0; physical_raw=~v; pulse();
                if(valid!==0 || fault!==0 || pending!==1) $fatal(1,"early read");
                step=1;
                physical_raw={2'b00,n==(late[1]?344:328) ? v[1] : ~v[1],
                                   n==(late[0]?344:328) ? v[0] : ~v[0]};
                if(basis==3 && n==327) begin
                    case(v)
                        0: dut.replica[0].track.left[0]=~dut.replica[0].track.left[0];
                        1: dut.replica[1].track.delayed=0;
                        2: dut.replica[2].track.full=1;
                    endcase
                end
                pulse();
            end
            step=0; physical_raw=~v;
            if(basis==3 && v==3) dut.replica[0].track.store=0;
            repeat(3) pulse();
            if(valid!==1 || fault!==0 || pending!==1 || data!==v[3:0])
                $fatal(1,"expected %b got %b",v[3:0],data);
            if(basis==3 && dut.bad===0) $fatal(1,"damaged register not isolated");
            consume=1; pulse(); consume=0;
            if({valid,pending,fault}!==0) $fatal(1,"retirement failed");
        end
        // The first bad register is still excluded. A second dissent
        // must stop transfers even if the damaged payload later heals.
        dut.replica[1].track.full=1; #1;
        if({fault,valid,pending}!==3'b100) $fatal(1,"second dissent ignored");
        pulse(); dut.replica[1].track.full=0; #1;
        if({fault,valid,pending}!==3'b100) $fatal(1,"loss cleared without reset");
        $display("PASS acquisition, isolated storage upsets and loss of quorum");
        $finish;
    end
endmodule
