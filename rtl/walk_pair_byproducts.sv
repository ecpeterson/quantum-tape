// Pauli byproducts from physical M/MX records on the two walking rings.
// Each packet contains only the record terms of the signed flows. The
// decoder tracks corrections separately, through the same issued gates.
// Sample carry before retiring the current lap. Its XOR with bits 13:10
// (bit 10 alone for ZZ) gives the uncorrected logical observation.
module walk_pair_byproducts(
    input wire clk, rst, advance,
    input wire [5:0] lap,
    input wire [3:0] factory_code, computer_code,
    input wire [13:0] factory_packet, computer_packet,
    output wire [3:0] carry,
    output wire [9:0] gauge
);
    // One-based instruction IDs in walk_pair_cover.NAMES.
    localparam [3:0] CHECK=1, CX=2, DUMP=3, DUMP_ROUTE=4, FIX1=6,
        INIT=7, NARROW=8, PORT=9, S=11, S_ROUTE=12, T_Y=13, WAIT_OUT=15;
    reg [4:0] x, z;
    reg y_sign;
    reg [9:0] data;

    // In a combined lap the S byproduct is applied on F4 before routing.
    // The recipient moves to F3. Discarding Y leaves this term absent.
    wire s_z = (factory_code==S || factory_code==S_ROUTE) &
               (x[4] ^ factory_packet[10] ^ y_sign);
    wire [4:0] routed_x = {^x[2:0], x[4:2], x[0]};
    wire [4:0] routed_z = {z[1], z[4] ^ s_z, z[3], z[2] ^ z[1], z[1] ^ z[0]};
    function automatic [9:0] cx04(input [9:0] p);
        begin
            cx04 = p;
            cx04[4] = p[4] ^ p[0];
            cx04[5] = p[5] ^ p[9];
        end
    endfunction

    // After PORT, x[0],z[0] describe the delivered resource on D5.
    // Its Z and the installed S act on D4 before the return CX.
    wire dock_z = z[0] ^ ((computer_code==FIX1) & data[4]);
    assign carry = lap==35 ? {3'b0, data[4] ^ x[0]} :
                   factory_code==CHECK ? z[4:1] :
                   factory_code==T_Y ? {3'b0, x[4]} : 4'b0;
    assign gauge = data;  // final on retirement of lap 36

    always_ff @(posedge clk) begin
        if(rst) begin
            x <= 0;
            z <= 0;
            y_sign <= 0;
            data <= 0;
        end else if(advance) begin
            if(lap<35) begin
                // Keep the computer across retries. Only the first attempt
                // performs the outward CX, including on rejection.
                data <= (computer_code==CX ? cx04(data) : data) ^ computer_packet[9:0];
                case(factory_code)
                    INIT: begin
                        x <= 0;
                        z <= factory_packet[9:5];
                        y_sign <= 0;
                    end
                    NARROW, DUMP_ROUTE, S_ROUTE: begin
                        x <= routed_x ^ factory_packet[4:0];
                        z <= routed_z ^ factory_packet[9:5];
                    end
                    T_Y, DUMP, S: begin
                        x <= x ^ factory_packet[4:0];
                        z <= z ^ factory_packet[9:5] ^ {s_z, 4'b0};
                        if(factory_code==T_Y) y_sign <= factory_packet[13];
                    end
                    CHECK, WAIT_OUT: begin
                        x[0] <= x[0] ^ factory_packet[0];
                        z[0] <= z[0] ^ factory_packet[5];
                    end
                    PORT: begin
                        // Nominal X converts the factory's T-dagger to T.
                        x[0] <= x[0] ^ factory_packet[0] ^ 1'b1;
                        z[0] <= z[0] ^ factory_packet[1];
                    end
                    default: ; // REJECT discards the remaining resource.
                endcase
            end else if(lap==36) begin
                // FIX is one packet spanning two laps. Ignore the next
                // factory's concurrent INIT and NARROW during this tail.
                data <= cx04(data ^ {dock_z, 9'b0}) ^ computer_packet[9:0];
            end
        end
    end
endmodule
