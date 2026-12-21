// Local decode of a latched lap word for the two tape rows.
// Slots 0..6 are D0..D6, slots 7..13 are W0..W6. An XX bit names
// the upper endpoint. A ZZ bit names the left endpoint. Unaddressed
// live slots continue walking. The first/last strobes select overlays
// in the reset/read layers of the existing six-layer drive.
module walk_route_controls #(
    parameter integer D = 7,
    parameter integer W = 14*(D+1)
) (
    input  wire [5:0] active,
    input  wire [$clog2(W)-1:0] step,
    output wire valid, route_active, consume_dock, dock_zz, load_y,
    output logic [6:0] xx,
    output wire [13:0] zz, prep_x, prep_z, read_x, read_z
);
    // Legacy S and DUMP have no route. In 011 D J V the two middle
    // enables are independent of the V-selected routing sequencer.
    wire route = active[5:3] == 3'b011 && (active[2] || !active[1]);
    wire consume = active == 16 || active == 17 || (route && active[2]);
    wire join_y = active == 16 || (route && active[1]);
    wire seven = active[0];
    assign valid = (route || consume) && step < W;
    assign route_active = route && step < (seven ? 7*D : 5*D);
    assign consume_dock = consume && step < D;
    assign dock_zz = join_y && step < D;
    assign load_y = consume && step == 0;

    logic [13:0] horizontal, px, pz, mx, mz;
    wire first = (step % D) == 0;
    wire last = (step % D) == D-1;
    // D4-D5 and the X retirement on D5 are additional local lines.
    // The route has no drive on either slot in its first window.
    assign zz = horizontal | (dock_zz ? 14'h010 : 14'b0);
    assign prep_x = first ? px : 0;
    assign prep_z = first ? pz : 0;
    assign read_x = last ? (mx | (consume_dock ? 14'h020 : 14'b0)) : 0;
    assign read_z = last ? mz : 0;

    always @* begin
        xx = 0; horizontal = 0;
        px = 0; pz = 0; mx = 0; mz = 0;
        if (route_active && seven) begin
            case (step / D)
                0: begin xx[1] = 1; pz[8] = 1; end
                1: begin horizontal[0] = 1; mx[1] = 1; end
                2: begin xx[1] = 1; pz[1] = 1; end
                3: begin
                    horizontal[1] = 1; horizontal[8] = 1;
                    px[9] = 1; mx[2] = 1; mx[8] = 1;
                end
                4: begin
                    horizontal[2] = 1; horizontal[9] = 1;
                    px[2] = 1; px[10] = 1; mx[3] = 1; mx[9] = 1;
                end
                5: begin
                    horizontal[3] = 1; horizontal[10] = 1;
                    px[3] = 1; px[11] = 1; mx[4] = 1; mx[10] = 1;
                end
                6: begin xx[4] = 1; pz[4] = 1; mz[11] = 1; end
                default: ;
            endcase
        end else if (route_active) begin
            case (step / D)
                0: begin xx[2:0] = 7; pz[9:7] = 7; mz[0] = 1; end
                1: begin
                    horizontal[1] = 1; horizontal[7] = 1; horizontal[9] = 1;
                    px[10] = 1; mx[2] = 1; mx[8] = 1;
                end
                2: begin
                    xx[1:0] = 3; horizontal[2] = 1; horizontal[10] = 1;
                    pz[0] = 1; pz[8] = 1; px[2] = 1; px[11] = 1;
                    mz[7] = 1; mx[3] = 1; mx[10] = 1;
                end
                3: begin
                    horizontal[8] = 1; horizontal[3] = 1;
                    px[3] = 1; mx[8] = 1; mx[9] = 1; mx[4] = 1;
                end
                4: begin xx[4] = 1; pz[4] = 1; mz[11] = 1; end
                default: ;
            endcase
        end
    end
endmodule
