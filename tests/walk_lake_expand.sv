// Replay distinct physical instructions through the same gate array
// used by the live endpoint. Only the simulation eliminates duplicates.
module walk_lake_expand_test #(parameter integer D=7);
    localparam integer G=$clog2(2*D+2);
    reg [G-1:0] phase,st_phase,st_tick;
    reg [27:0] live,zz,xx,init_x,init_z,read_x,read_z;
    reg opening,split,st_valid;
    reg [1:0] st_kind;
    reg [4:0] st_addr;
    wire [5*6*28*2*(D+1)*(D+1)-1:0] gates;
    wire fault;
    integer fd,n;
    walk_lake_expand #(.D(D)) dut(.*);
    initial begin
        fd=$fopen("rows.txt","r");
        if(!fd) $fatal(1,"rows not found");
        while(!$feof(fd)) begin
            n=$fscanf(fd,"%d %h %h %h %h %h %h %h %d %d %d %d %d %d %d\n",
                phase,live,zz,xx,init_x,init_z,read_x,read_z,opening,split,
                st_valid,st_kind,st_addr,st_phase,st_tick);
            if(n!=15) $fatal(1,"bad instruction");
            #1;
            if(fault!==0) $fatal(1,"conflicting physical gates");
            $display("%h",gates);
        end
    end
endmodule
