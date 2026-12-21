// Play one host-compiled lap while receiving its successor, MSB first.
// ce consumes the current comparison. The last ce can also sample the
// last bit of the next packet. An invalid packet never reaches the tape.
module walk_address_replay #(
    parameter integer D = 7
) (
    input wire clk, rst, ce, bit_valid, din,
    output logic [$clog2(14*(D+1))-1:0] step,
    output logic play_valid, fault,
    output logic [6:0] xx,
    output logic [13:0] zz, prep_x, prep_z, read_x, read_z
);
    localparam integer LAP = 14*(D+1);
    localparam integer COMMAND_BITS = 13*8;
    localparam integer PACKET_BITS = COMMAND_BITS+8;

    // The receiver checks local field ranges. The host checks occupancy
    // and the legality of the sequence before sending it.
    function automatic legal(input [7:0] octet);
        case (octet[7:3])
            0:             legal = octet[2:0] == 0;
            1, 2, 6:       legal = octet[2:0] <= 4;
            3, 4, 5, 7, 8: legal = octet[2:0] <= 3;
            default:       legal = 0;
        endcase
    endfunction

    logic [COMMAND_BITS-1:0] pending, playing;
    logic [6:0] received;
    logic [7:0] crc;
    logic malformed;
    logic [$clog2(D)-1:0] phase;

    // Polynomial x^8 + x^2 + x + 1. Feeding the complemented checksum
    // through this same circuit leaves residue F3, including for memory.
    wire [7:0] next_crc = !bit_valid ? crc :
        {crc[6:0], 1'b0} ^ ((crc[7] ^ din) ? 8'h07 : 8'h00);
    wire command_bit = bit_valid && received < COMMAND_BITS;
    wire [COMMAND_BITS-1:0] next_pending = command_bit ?
        {pending[COMMAND_BITS-2:0], din} : pending;
    wire bad_command = command_bit && received[2:0] == 7 && !legal(next_pending[7:0]);
    wire overflow = bit_valid && received == PACKET_BITS;
    wire bad = malformed || bad_command || overflow;
    wire [6:0] next_count = bit_valid && !overflow ? received + 1'b1 : received;
    wire accept = !fault && !bad && next_count == PACKET_BITS && next_crc == 8'hf3;
    wire boundary = ce && step == LAP-1;
    wire first = phase == 0;
    wire last = phase == D-1;

    always @(posedge clk) begin
        if (rst || boundary) begin
            pending <= 0;
            received <= 0;
            crc <= 0;
            malformed <= 0;
            step <= 0;
            phase <= 0;
        end else begin
            pending <= next_pending;
            received <= next_count;
            crc <= next_crc;
            malformed <= bad;
            if (ce) begin
                step <= step + 1'b1;
                phase <= last ? 0 : phase + 1'b1;
            end
        end
        if (rst) begin
            playing <= 0;
            play_valid <= 0;
            fault <= 0;
        end else if (boundary) begin
            // A full packet always ends in eight CRC bits. All command
            // bits were already stored before the boundary edge.
            playing <= accept ? pending : 0;
            play_valid <= accept;
            fault <= !accept;
        end else if (ce && last) begin
            // A zero-filled shift automatically supplies the memory tail.
            playing <= {playing[COMMAND_BITS-9:0], 8'b0};
        end
    end

    // Origins name upper slots 0..4. Lower slots use indices 7..11.
    // The hardware sees only this window's origin and local operation.
    wire [7:0] command = playing[COMMAND_BITS-1 -: 8];
    wire [6:0] col = 7'b1 << command[2:0];
    wire [13:0] upper = {7'b0, col};
    wire [13:0] lower = {col, 7'b0};
    always @* begin
        xx = 0;
        zz = 0;
        prep_x = 0;
        prep_z = 0;
        read_x = 0;
        read_z = 0;
        case (command[7:3])
            1: begin // down
                xx = col;
                if (first) prep_z = lower;
                if (last) read_z = upper;
            end
            2: begin // up
                xx = col;
                if (first) prep_z = upper;
                if (last) read_z = lower;
            end
            3: begin // advance right on the work tape and left on top
                zz = upper | lower;
                if (first) prep_x = upper | (lower << 1);
                if (last) read_x = (upper << 1) | lower;
            end
            4: begin // inverse horizontal transfer
                zz = upper | lower;
                if (first) prep_x = (upper << 1) | lower;
                if (last) read_x = upper | (lower << 1);
            end
            5: begin // turn, down here and up in the next column
                xx = col | (col << 1);
                if (first) prep_z = lower | (upper << 1);
                if (last) read_z = upper | (lower << 1);
            end
            6: begin // split the target
                xx = col;
                if (first) prep_z = lower;
            end
            7, 8: begin // join the upper pair and retire the target
                zz = upper;
                if (last) read_x = command[7:3] == 7 ? (upper << 1) : upper;
            end
            default: ; // ordinary walking memory
        endcase
    end
endmodule
