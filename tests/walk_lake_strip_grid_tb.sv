module walk_lake_strip_grid_tb #(
    parameter integer D=7,NF=8,NW=7,ND=9,NV=10,FW=2,WD=40,DV=7
);
    reg [63:0] position;
    reg [3:0] walk;
    reg [27:0] live,zz,xx,init_x,init_z,read_x,read_z;
    reg opening,split,st_valid;
    reg [1:0] st_kind,st_row;
    reg [15:0] st_x;
    reg [$clog2(2*D+2)-1:0] st_tick;
    wire [5*6*2*(D+1)*(D+1)*(NF+NW+ND+NV)-1:0] gates;
    wire conflict;
    walk_lake_strip_grid #(
        .D(D),.NF(NF),.NW(NW),.ND(ND),.NV(NV),
        .FW(FW),.WD(WD),.DV(DV),.ROM("station.hex")
    ) dut(.*);
    integer f,status;
    initial begin
        f=$fopen("frames","r");
        if(!f) $fatal(1,"no frame input");
        while(!$feof(f)) begin
            status=$fscanf(f,"%h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h\n",
                position,walk,live,zz,xx,init_x,init_z,read_x,read_z,opening,split,
                st_valid,st_kind,st_row,st_x,st_tick);
            if(status!=16) $fatal(1,"malformed frame");
            #1;
            if(^gates===1'bx || conflict===1'bx) $fatal(1,"unresolved gate grid");
            if(conflict && |gates) $fatal(1,"conflict failed to inhibit gates");
            $display("%b %0h",conflict,gates);
        end
        $finish(0);
    end
endmodule
