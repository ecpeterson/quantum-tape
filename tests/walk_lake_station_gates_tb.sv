// The Python test reconstructs actual lab endpoints from this entire bus.
module walk_lake_station_gates_tb #(
    parameter integer D=7,
    parameter ROM="build/walk_lake_station.hex"
);
    localparam P=2*(D+1), SITES=P*(D+1), WIDTH=6*28*SITES*5;
    reg enable;
    reg [1:0] kind;
    reg [4:0] anchor;
    reg [$clog2(P)-1:0] phase,tick;
    wire fault,conflict;
    wire [WIDTH-1:0] commands;
    reg [WIDTH-1:0] moving;
    walk_lake_station_overlay #(.D(D),.ROM(ROM)) dut(
        .walking_gates(moving),.st_valid(enable),.st_kind(kind),
        .st_addr(anchor),.st_phase(phase),.st_tick(tick),
        .gates(commands),.fault(fault),.conflict(conflict)
    );

    integer t,k;
    initial begin
        // A moving measurement outside the station row must survive.
        moving=0;
        moving[0+:5]=4;
        enable=0; kind=3; tick=0; anchor=31; phase=1; #1;
        if(fault || conflict || commands!==moving) $fatal(1,"disabled station");
        enable=1;
        for(k=0;k<3;k=k+1) begin
            kind=k;
            for(t=0;t<(k==0 ? D+1 : P);t=t+1) begin
                // Exercise tape wrap and every even intra-panel offset.
                tick=t; phase=(2*t)%P; anchor=7*(1+t%3)+6; #1;
                if(fault!==0 || conflict!==0) $fatal(1,"legal station placement");
                $display("G %0d %0d %0d %0d %0h",kind,tick,anchor,phase,commands);
            end
        end

        // Deliberate same-wire collision. The raw reset code 14 shares
        // no set bit with code 1. Also check the wrapped neighbor at x=3.
        kind=0; tick=0; anchor=6; phase=P-2;
        moving=0; moving[5*(6*SITES+D+1+D)+:5]=1; #1;
        if(conflict!==1 || fault!==0) $fatal(1,"missed near collision");
        moving=0; moving[5*(D+1)+:5]=1; #1;
        if(conflict!==1 || fault!==0) $fatal(1,"missed wrapped collision");
        moving=0; moving[5*(SITES+D+1)+:5]=1; #1;
        if(conflict!==0 || fault!==0) $fatal(1,"spurious collision");

        // Illegal addresses and durations never issue station commands.
        phase=1; #1;
        if(fault!==1 || commands!==moving) $fatal(1,"odd offset");
        phase=0; anchor=28; #1;
        if(fault!==1 || commands!==moving) $fatal(1,"invalid tape");
        anchor=0; tick=D+1; #1;
        if(fault!==1 || commands!==moving) $fatal(1,"T overrun");
        tick=0; kind=3; #1;
        if(fault!==1 || commands!==moving) $fatal(1,"invalid circuit");
        $finish;
    end
endmodule
