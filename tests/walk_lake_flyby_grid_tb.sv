module walk_lake_flyby_grid_tb #(
    parameter integer D=7,NF=8,ND=9,PORT_D4=0,
    localparam integer G=$clog2(2*D+2), W=60*(D+1)*(D+1)
);
    reg [31:0] position;
    reg [2:0] bank;
    reg [G-1:0] phase,st_phase,st_tick;
    reg [1:0] st_kind;
    reg [27:0] live,zz,xx,init_x,init_z,read_x,read_z;
    reg opening,split,st_valid;
    reg [4:0] st_addr;
    wire [28*W-1:0] walking;
    wire [(2*NF+2*ND)*W-1:0] gates;
    wire fault;
    walk_lake_expand #(.D(D),.STATION_ROM("station.hex"),.PORT_D4(PORT_D4)) expand(.gates(walking),.*);
    walk_lake_flyby_grid #(.D(D),.NF(NF),.ND(ND)) dut(.*);
    integer f,status;
    initial begin
        f=$fopen("frames","r");
        if(!f) $fatal(1,"missing frame input");
        while(!$feof(f)) begin
            status=$fscanf(f,"%h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h\n",
                position,bank,phase,live,zz,xx,init_x,init_z,
                read_x,read_z,opening,split,st_valid,st_kind,st_addr,st_phase,st_tick);
            if(status!=17) $fatal(1,"bad frame");
            #1;
            if(fault!==0 || ^gates===1'bx) $fatal(1,"invalid descriptor or unresolved gates");
            $display("%0h",gates);
        end
        $finish(0);
    end
endmodule
