// Frame tracker for walk_factory with SLACK >= 1. Connect code, need_s,
// accept and protocol_error directly to the master. Both modules use the
// same round clock and synchronous reset. Keep clocking after master done.
//
// signs is INTERNAL. The decoder supplies one word of corrected parities
// per physical lap j >= 1 on edge (j+1)*W + W/2-7, one edge before the
// next dispatch. First edge after reset is zero. Fields from LSB to MSB:
//   0..4   walking X byproducts in D0..D4 order
//   5..9   walking Z byproducts in D0..D4 order
//   10..13 pair: XA XB ZA ZB, T/S: a b x -, CHECK: readX1..4,
//          WAIT+Y: - - - source. Zero-fill unused terms.
// A route packet carries the ten route signs and, when J=1, S's a,b,x.
// Equivalently x,b can already be folded into X3,Z3 with bits 12,11 zero.
//
// The frame refers to the end of the last committed lap. For a job of R
// rounds, frame_done rises at R+W/2-7. DOUT sends 1, accept, X0, Z0 on
// edges R+W through R+W+3. Reset before another job.
module walk_frame #(
    parameter integer D = 3
) (
    input  logic       clk,
    input  logic       rst,
    input  logic [5:0] code,
    input  logic       protocol_error,
    input  logic [13:0] signs,
    output logic       need_s,
    output wire        accept,
    output logic [4:0] frame_x,
    output logic [4:0] frame_z,
    output logic [3:0] checks,
    output logic       frame_done,
    output logic       dout
);
    localparam integer W = 7*(2*D + 2);
    localparam integer SAMPLE = W/2 - 7;
    localparam logic [5:0] RT = 13, INIT = 14, CHECK = 15, S = 16,
                           DUMP = 17, ACCEPT = 18, REJECT = 19,
                           WAIT_SOURCE = 21, EMPTY = 63;
    logic [$clog2(W)-1:0] position;
    logic [5:0] running, retired;
    logic [4:0] nx, nz;
    logic y_sign, checked;
    logic [3:0] response;
    assign accept = checked && checks == 0;

    // Codes 1..4, 5..8 and 9..12 enumerate CX, XC and SWAP in that order.
    wire [1:0] left = retired[1:0] - 2'd1;
    wire [2:0] right = {1'b0, left} + 3'd1;
    wire branch = signs[10] ^ frame_x[4];
    wire route = retired[5:3] == 3'b011;
    wire dock = route && retired[2];
    wire [3:0] check_word = signs[13:10] ^ frame_z[4:1] ^ signs[9:6];
    always @* begin
        nx = frame_x ^ signs[4:0];
        nz = frame_z ^ signs[9:5];
        if (retired >= 1 && retired <= 12) begin
            if (retired <= 4) begin
                nx[right] = nx[right] ^ frame_x[left];
                nz[left] = nz[left] ^ frame_z[right];
            end else if (retired <= 8) begin
                nx[left] = nx[left] ^ frame_x[right];
                nz[right] = nz[right] ^ frame_z[left];
            end else begin
                nx[left+:2] = nx[left+:2] ^ {2{frame_x[left] ^ frame_x[right]}};
                nz[left+:2] = nz[left+:2] ^ {2{frame_z[left] ^ frame_z[right]}};
            end
            nx[left+:2] = nx[left+:2] ^ signs[11:10];
            nz[left+:2] = nz[left+:2] ^ signs[13:12];
        end else if (route) begin
            nx = {^frame_x[2:0], frame_x[4:2], frame_x[0]} ^ signs[4:0];
            nz = {frame_z[1], frame_z[4:3], frame_z[2] ^ frame_z[1],
                  frame_z[0] ^ frame_z[1]} ^ signs[9:5];
            if (dock && retired[1]) begin
                // The S correction uses incoming D4. Its state leaves on D3.
                nx[3] = nx[3] ^ signs[12];
                nz[3] = nz[3] ^ signs[11] ^ branch ^ y_sign;
            end
        end else if (retired == RT || retired == S) begin
            nx[4] = nx[4] ^ signs[12];
            nz[4] = nz[4] ^ signs[11] ^ (retired == S ? branch ^ y_sign : 1'b0);
        end else if (retired == INIT) begin
            nx = 0;  // All patches are X eigenstates.
        end else if (retired == CHECK) begin
            nx = {4'b0, ~nx[0]};  // Convert T-dagger|+> to T|+>.
            nz = {4'b0, nz[0]};
        end else if (retired == REJECT) begin
            nx = 0;
            nz = 0;
        end
    end

    always_ff @(posedge clk) begin
        if (rst) begin
            position <= 0;
            running <= EMPTY;
            retired <= EMPTY;
            frame_x <= 0;
            frame_z <= 0;
            need_s <= 0;
            y_sign <= 0;
            checks <= 0;
            checked <= 0;
            frame_done <= 0;
            response <= 0;
            dout <= 0;
        end else if (!protocol_error) begin
            if (position == W-1) begin
                position <= 0;
                running <= code;
                retired <= running;
            end else position <= position + 1'b1;

            if (position == SAMPLE && retired != EMPTY && !frame_done) begin
                frame_x <= nx;
                frame_z <= nz;
                if (dock) begin
                    need_s <= 0;
                    y_sign <= 0;
                end
                case (retired)
                    RT: need_s <= branch;
                    WAIT_SOURCE: y_sign <= signs[13];
                    S, DUMP: begin
                        need_s <= 0;
                        y_sign <= 0;
                    end
                    CHECK: begin
                        checks <= check_word;
                        checked <= 1;
                    end
                    ACCEPT, REJECT: begin
                        frame_done <= 1;
                        response <= {1'b1, accept, nx[0], nz[0]};
                    end
                    default: ;
                endcase
            end
            dout <= 0;
            if (frame_done && position < 4) begin
                dout <= response[3];
                response <= {response[2:0], 1'b0};
            end
        end
    end
endmodule
