// Stationary T input of the revised two-tape program, odd D >= 3.
// Bit y*W + floor(x/2) is the physical site (x,y) in doubled lab units.
// Assert start at the reset layer of lap comparison 0. Sampling t_lap
// distinguishes T from all other starts. ce advances one elementary layer.
// Drive masks describe the current edge. valid, mask and hits are registered
// for one clk after each measurement, including the first moving contraction.
module walk_wedge #(
    parameter integer D = 7,
    localparam integer W = 7*(D+1),
    localparam integer N = 4*(D+1)*W
) (
    input wire clk, rst, ce, start, t_lap,
    input wire [N-1:0] reports,
    output wire [N-1:0] reset_x, reset_z, seed,
    // Each CX bit names a check center and direction *toward* the data.
    // check_x is the static control mask. All Z centers are targets.
    output wire [N-1:0] check_x, cx_se, cx_sw, cx_ne, cx_nw, meas_x, meas_z,
    output logic busy, valid, handoff,
    output logic [N-1:0] mask, hits
);
    // The patch is parked half a pitch east of slot five. Data are at
    // (2i+1,2j+1) and check centers at (2i,2j) relative to this origin.
    localparam integer BASE = 11*(D+1)/2;
    function automatic [N-1:0] sites(input integer kind);
        integer i, j, k;
        reg x, z;
        begin
            sites = 0;
            for (j=0; j<=D; j=j+1)
                for (i=0; i<=D; i=i+1) begin
                    k = BASE + 2*j*W + i;
                    x = (i+j)%2 == 1 && j>0 && j<D;
                    z = (i+j)%2 == 0 && i>0 && i<D;
                    case (kind)
                        0: sites[k+W] = i<D && j<D && i>=j && i+j!=0;
                        1: sites[k+W] = i<D && j<D && i<j;
                        2: sites[k+W] = i+j==0;
                        3: sites[k] = x;
                        4: sites[k] = z;
                        // Only matching footprints. A Z center below the
                        // diagonal has j-i >= 2 by checkerboard parity.
                        5: sites[k] = (x && i>j) || (z && j>i);
                        6: sites[k] = z && j==0;
                        7: sites[k] = (x || z) && i<D && j<D;
                        8: sites[k] = (x || z) && i>0 && j<D;
                        9: sites[k] = (x || z) && i<D && j>0;
                       10: sites[k] = (x || z) && i>0 && j>0;
                    endcase
                end
        end
    endfunction

    localparam [N-1:0] X = sites(3), Z = sites(4), TOP = sites(6);
    localparam [N-1:0] SE = sites(7), SW = sites(8), NE = sites(9), NW = sites(10);
    logic [$clog2(D+2)-1:0] round_id;
    logic [2:0] layer;
    wire launch = !rst && ce && !busy && start && t_lap;
    wire advance = !rst && ce && busy;
    wire moving = round_id == D+1;
    wire parked = advance && !moving;
    wire prepare = launch || (parked && layer == 0);

    assign reset_x = (launch ? sites(0) : 0) | (prepare ? X : 0);
    assign reset_z = (launch ? sites(1) : 0) | (prepare ? Z : 0);
    assign seed = launch ? sites(2) : 0;
    assign check_x = X;
    assign cx_se = parked && layer == 1 ? SE : 0;
    assign cx_sw = parked ? SW & ((layer==2 ? Z : 0) | (layer==3 ? X : 0)) : 0;
    assign cx_ne = parked ? NE & ((layer==2 ? X : 0) | (layer==3 ? Z : 0)) : 0;
    assign cx_nw = parked && layer == 4 ? NW : 0;
    assign meas_x = parked && layer == 5 ? X : 0;
    assign meas_z = parked && layer == 5 ? Z : 0;

    // Keep even the random first outcomes. During the first southeast
    // merge the top Z centers read in place, all others one hop NW.
    logic [N-1:0] previous;
    wire [N-1:0] enabled = round_id == 0 ? sites(5) : X | Z;
    wire [N-1:0] current = moving ?
        (reports & TOP) | ((reports << (W+1)) & ~TOP) : reports;
    always_ff @(posedge clk) begin
        valid <= 0;
        handoff <= 0;
        mask <= 0;
        hits <= 0;
        if (rst) begin
            busy <= 0;
            layer <= 0;
            round_id <= 0;
            previous <= 0;
        end else if (launch) begin
            busy <= 1;
            layer <= 1;
            round_id <= 0;
            previous <= 0;
        end else if (advance) begin
            if (layer == 5) begin
                valid <= 1;
                handoff <= moving;
                mask <= enabled;
                hits <= enabled & (current ^ previous);
                previous <= reports & (X | Z);
                layer <= 0;
                round_id <= moving ? 0 : round_id + 1'b1;
                busy <= !moving;
            end else layer <= layer + 1'b1;
        end
    end
endmodule
