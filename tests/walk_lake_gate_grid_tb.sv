module walk_lake_gate_grid_tb #(parameter integer D=7);
    localparam integer A=2*D+2,N=A*(D+1);
    reg [$clog2(A)-1:0] phase;
    reg [27:0] live,zz,xx,init_x,init_z,read_x,read_z;
    reg opening,split;
    wire [5*6*28*N-1:0] gates;
    wire conflict;
    walk_lake_gate_grid #(.D(D)) dut(.*);
    integer f,status;
    initial begin
        f=$fopen("frames","r");
        if(!f) $fatal(1,"no frame input");
        while(!$feof(f)) begin
            status=$fscanf(f,"%d %h %h %h %h %h %h %h %b %b\n",
                phase,live,zz,xx,init_x,init_z,read_x,read_z,opening,split);
            if(status!=10) $fatal(1,"malformed frame");
            #1;
            if(conflict!==0 || ^gates===1'bx) $fatal(1,"invalid gate grid");
            $display("%0h",gates);
        end
        phase=0; live='1; zz=0; xx=1; init_x=0; init_z=0; read_x=0; read_z=0;
        opening=0; split=0;
        #1; if(conflict!==0) $fatal(1,"legal vertical link");
        zz=1;
        #1; if(conflict!==1) $fatal(1,"double use of endpoint");
        zz=0; read_x=1<<7;
        #1; if(conflict!==1) $fatal(1,"retiring a joined partner");
        read_x=0; live[7]=0;
        #1; if(conflict!==1) $fatal(1,"missing second endpoint");
        xx=1<<21;
        #1; if(conflict!==1) $fatal(1,"off-grid vertical partner");
        $finish(0);
    end
endmodule
