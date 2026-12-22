module walk_lake_turnout_grid_tb #(
    parameter integer D=7,NF=8,ND=9,
    localparam integer G=$clog2(2*D+2), W=60*(D+1)*(D+1)
);
    reg [31:0] position;
    reg [2:0] bank;
    reg [G-1:0] phase,st_phase,st_tick;
    reg [1:0] on_loop,exiting,st_kind;
    reg [27:0] live,zz,xx,init_x,init_z,read_x,read_z;
    reg opening,split,st_valid;
    reg [4:0] st_addr;
    wire [28*W-1:0] walking;
    wire [(2*NF+2*ND+2)*W-1:0] gates;
    wire fault;
    walk_lake_expand #(.D(D),.STATION_ROM("station.hex")) expand(.gates(walking),.*);
    walk_lake_turnout_grid #(.D(D),.NF(NF),.ND(ND)) dut(.*);
    integer f,status;
    initial begin
        f=$fopen("frames","r");
        if(!f) $fatal(1,"missing frame input");
        while(!$feof(f)) begin
            status=$fscanf(f,"%h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h\n",
                position,bank,phase,on_loop,exiting,live,zz,xx,init_x,init_z,
                read_x,read_z,opening,split,st_valid,st_kind,st_addr,st_phase,st_tick);
            if(status!=19) $fatal(1,"bad frame");
            #1;
            if(fault!==0 || ^gates===1'bx) $fatal(1,"invalid descriptor or unresolved gates");
            $display("%0h",gates);
        end
        $finish(0);
    end
endmodule
