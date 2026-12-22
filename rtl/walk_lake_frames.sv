// Decoder lane of the two-ring machine. Advance once with the settled
// packets of each issued block. Sample value before that edge on T+Y
// (blocks 2,4,...,30) and WAIT_OUT (33). FIX (35) has an earlier edge:
// pulse early alone with the first ZZ in raw[0] and its decoder sign in
// data_packet[10]. The latched dock chooses the remainder of the block.
// PAR (46) uses both ZZ results in raw[1:0] at early, and XX, X3,
// Z4 and V4 in raw[0] through raw[3] at retirement.
// Reset once per job. Attempts and request boundaries keep both data frames.
// In the integrated sequencer an early WHEN edge writes the known
// frame at issue. Retirement only folds signs from the optional probe.
module walk_lake_frames #(parameter EARLY_WHEN=0) (
    input wire clk, rst, advance,
    input wire [5:0] block_index,
    input wire [4:0] route,
    input wire [13:0] factory_packet,
    input wire [10:0] data_packet,
    input wire [3:0] raw,
    input wire early, inverse, cultivated,
    output wire [3:0] correction, value,
    output logic head,
    output logic [3:0] checks,
    output logic dock,
    output logic [9:0] data_frame, known_frame,
    output wire [9:0] outframe,
    output logic [13:0] prepared,
    output logic prefetched
);
    // walk_address.gates() order. The loop indices and route IDs are
    // constant at synthesis. Route zero is walking memory.
    function automatic [9:0] carry_gate(input [4:0] gate, input [9:0] p);
        integer a, b;
        reg [4:0] id;
        begin
            carry_gate = p;
            if(gate==31) begin
                carry_gate[4]=p[9];
                carry_gate[9]=p[4];
            end
            id = 0;
            for (a = 0; a < 5; a = a + 1)
                for (b = 0; b < 5; b = b + 1)
                    if (a != b) begin
                        id = id + 1'b1;
                        if (gate == id) begin
                            carry_gate[b] = p[b] ^ p[a];
                            carry_gate[5+a] = p[5+a] ^ p[5+b];
                        end
                    end
            for (a = 0; a < 5; a = a + 1)
                for (b = 0; b < 5; b = b + 1)
                    if (a < b) begin
                        id = id + 1'b1;
                        if (gate == id) begin
                            {carry_gate[a], carry_gate[b]} = {p[b], p[a]};
                            {carry_gate[5+a], carry_gate[5+b]} = {p[5+b], p[5+a]};
                        end
                    end
        end
    endfunction

    logic [4:0] x, z;
    logic y_sign, first_hold, dock_inverse;
    wire t_block = block_index >= 2 && block_index <= 30 && !block_index[0];
    wire fix_block = block_index == 35;
    wire take_block = block_index == 43;
    wire mid_block = block_index == 44;
    wire when_block = block_index == 45;
    wire parity_block = block_index == 46;
    wire mid_y=mid_block && route[2:0]==7;
    wire [4:0] selected = mid_y ? 5'b00001 : 5'b00001 << route[2:0];
    // Bit 10 refers to the old lifetime. The low ten bits hold
    // only surviving signs and the new lifetime in the measured slot.
    wire mid_sign = data_packet[10] ^
        (mid_y ? outframe[0] ^ outframe[5] :
         (|(selected & (route[3] ? outframe[9:5] : outframe[4:0]))));
    wire select_dock = fix_block && early;
    // The prefix gives e,f in bits 0,1. At retirement raw holds
    // b,r,c,d in bits 0..3. dock retains the effective basis j.
    wire par_sign = outframe[2] ^ outframe[4] ^ data_packet[10];
    // The direct suffix has just the two simultaneous X3, X/Y4 bits.
    wire par_q = raw[0] ^ raw[1] ^ (route[0] ? 1'b0 : raw[3] ^ (dock & ~raw[2]));
    function automatic [9:0] parity_frame(input [9:0] f, input j);
        parity_frame = {2'b0,f[7]^f[8]^f[9]^(j & f[4]),f[6:5],2'b0,f[2:0]};
    endfunction
    wire zz_sign = x[0] ^ data_frame[4] ^ known_frame[4] ^ data_packet[10];
    assign correction = t_block ? {3'b0, x[4] ^ factory_packet[10]} :
                        block_index == 33 ? z[4:1] :
                        mid_block ? {3'b0, mid_sign} :
                        parity_block && early ? {3'b0, par_sign} :
                        select_dock ? {3'b0, zz_sign} : 4'b0;
    // The local station returns {0,Z,X,accept}. Its accepted signs
    // enter the decoder on F0 and flow through PORT's packet exactly
    // once. No data or factory packet retires on a herald.
    assign value = block_index == 47 ? raw :
                   block_index == 33 ? raw ^ correction :
                   parity_block ? (early ? {3'b0,raw[0]^raw[1]^par_sign^inverse} :
                                            {2'b0,par_q,dock}) :
                   (t_block || mid_block || select_dock) ?
                   {3'b0, raw[0] ^ correction[0] ^ (select_dock && inverse)} : 4'b0;

    // An installed S changes Z4 before the co-issued NARROW. Its resource
    // sign was delivered in bit 13 of the preceding T+Y packet.
    wire s_z = head & (x[4] ^ factory_packet[10] ^ y_sign);
    wire [4:0] narrow_x = {^x[2:0], x[4:2], x[0]};
    wire [4:0] narrow_z = {z[1], z[4] ^ s_z, z[3], z[2] ^ z[1], z[1] ^ z[0]};

    // PORT has already moved the accepted frame to D5. Its X went into
    // the selector. Apply its Z, the S transport and the inverse byproduct
    // on D4 before the mandatory CX04 (selector 4).
    wire [4:0] gate = fix_block ? 5'd4 : route;
    wire dock_z = fix_block & (z[0] ^ (dock & data_frame[4]));
    // A known X enters the ZZ selector and picks up Z through S.
    wire known_z = fix_block & dock & (dock_inverse ^ known_frame[4]);
    // H4 receives three pair parities (joint XOR destructive read).
    // Each signed logical flow also has a minus sign at all-zero meters.
    wire [9:0] h_byproduct = route==31 ?
        {1'b1^raw[1]^raw[2],4'b0,1'b1^raw[0]^raw[1],4'b0} : 10'd0;
    wire [9:0] data_in = data_frame ^ {dock_z, 9'b0};
    wire [9:0] known_in = known_frame ^ {known_z, 9'b0};
    assign outframe = data_frame ^ known_frame;

    always_ff @(posedge clk) begin
        if (rst) begin
            data_frame <= 0;
            known_frame <= 0;
            head <= 0;
            checks <= 0;
            dock <= 0;
            dock_inverse <= 0;
            x <= 0;
            z <= 0;
            y_sign <= 0;
            first_hold <= 0;
            prepared <= 0;
            prefetched <= 0;
        end else if (EARLY_WHEN && early && when_block) begin
            known_frame <= known_frame ^ (!route[4] ? 10'b0 :
                route[3] ? {selected,5'b0} : {5'b0,selected});
        end else if (select_dock || (parity_block && early)) begin
            dock <= value[0];
            dock_inverse <= inverse;
        end else if (advance && block_index != 42 && block_index != 47) begin
            // Terminal readout uses route as a basis mask, consumes the
            // current frames and has no successor to transport them to.
            if (parity_block) begin
                data_frame <= parity_frame(data_frame,dock) ^ data_packet[9:0];
                known_frame <= parity_frame(known_frame,dock);
            end else if (take_block) begin
                // PORT put the accepted frame on D5. The raw ZZ and X
                // measurements teleport that state onto a new D4.
                data_frame <= {z[0], data_frame[8:5], x[0], data_frame[3:0]}
                              ^ data_packet[9:0];
                known_frame <= {raw[1], known_frame[8:5], raw[0], known_frame[3:0]};
            end else if (mid_block) begin
                data_frame <= (data_frame & ~{selected,selected}) ^ data_packet[9:0];
                known_frame <= known_frame & ~{selected,selected};
            end else if (when_block) begin
                data_frame <= data_frame ^ data_packet[9:0];
                if(!EARLY_WHEN) known_frame <= known_frame ^ (!route[4] ? 10'b0 :
                    route[3] ? {selected,5'b0} : {5'b0,selected});
            end else begin
                data_frame <= carry_gate(gate, data_in) ^ data_packet[9:0];
                known_frame <= carry_gate(gate, known_in) ^ h_byproduct;
            end
            if (block_index == 0) begin
                // On a hot start both opening packets are HOLDs already
                // expressed in post-NARROW coordinates. Consume only once.
`ifdef WALK_LAKE_FAST
                // A cold INIT now prepares the outputs of the first
                // route directly. Its Z signs are in those coordinates
                // too. Never apply the omitted route to these errors.
                first_hold <= 1;
`else
                first_hold <= prefetched;
`endif
                x <= prefetched ? prepared[4:0] ^ factory_packet[4:0] : 5'b0;
                z <= factory_packet[9:5] ^ (prefetched ? prepared[9:5] : 5'b0);
                prefetched <= 0;
                prepared <= 0;
                head <= 0;
                checks <= 0;
                dock <= 0;
            end else if (t_block) begin
                head <= value[0];
                y_sign <= factory_packet[13];
                x <= x ^ factory_packet[4:0];
                z <= z ^ factory_packet[9:5];
            end else if (block_index < 31) begin
                // Block 1 or S/DUMP + NARROW.
                x <= (block_index == 1 && first_hold ? x : narrow_x) ^ factory_packet[4:0];
                z <= (block_index == 1 && first_hold ? z : narrow_z) ^ factory_packet[9:5];
            end else if (block_index == 31) begin
                x <= x ^ factory_packet[4:0];
                z <= z ^ factory_packet[9:5] ^ {s_z, 4'b0};
            end else if (block_index == 32) begin
                // CHECK folds the retiring Z1..4 signs into its readouts.
                x[0] <= x[0] ^ factory_packet[0];
                z <= z ^ {factory_packet[13:10], factory_packet[5]};
            end else if (block_index == 33) begin
                checks <= value;
                x[0] <= x[0] ^ factory_packet[0];
                z[0] <= z[0] ^ factory_packet[5];
            end else if (block_index == 34) begin
                x[0] <= x[0] ^ factory_packet[0];
                z[0] <= z[0] ^ factory_packet[1];
            end else if (take_block && cultivated) begin
                // Only D-lane operations ran during this transfer.
                prepared <= 0;
                prefetched <= 0;
            end else if (fix_block || take_block) begin
                prepared <= factory_packet;  // concurrent post-route preparation
                prefetched <= 1;
            end else begin
                prepared <= prepared ^ factory_packet;  // tail HOLD
            end
        end
    end
endmodule
