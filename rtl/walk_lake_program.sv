// One pack_sequence frame per reset. Assert load for consecutive MSB-first
// bits, then drop it for one clock to commit the entire verified sequence.
// ready describes a stable issue until advance retires it. All indices are
// zero-based. The FIX block includes its own CX04, so its route is zero.
// Block 42 uses route for a terminal X-basis mask. Block 43 transfers
// the accepted T. Blocks 44 and 45 use route for a measurement/reset
// and a conditional Pauli respectively. Block 46 selects the parity
// instrument. Its two results retire together into mid[1:0]. Block 47
// waits one factory revolution for a local herald. Only a cold start
// has both free F panels and the required lab alignment.
module walk_lake_program #(parameter CULTIVATION=0) (
    input wire clk, rst, load, din, advance, abort, head_in, mid_in,
    input wire [3:0] checks_in,
    output wire ready,
    output reg fault, done, exhausted, aborted,
    output reg [3:0] req, pc, regs,
    output reg [5:0] block_index,
    output reg [1:0] attempt,
    output wire [4:0] route,
    output wire inverse, is_last,
    output wire [1:0] cultivation_limit,
    output reg head, head_valid,
    output reg [3:0] checks,
    output reg check_valid,
    output reg [3:0] mid,
    output wire [1:0] mid_dest
);
    localparam [1:0] RUN=0, PORT=1, FIX=2, STORE=3;
    localparam [3:0] SEQ_HEADER=0, HEADER=1, LENGTH=2, WORDS=3, INNER_CRC=4,
                     BINDINGS=5, TAIL=6, OPERAND=7, IMAGE_CRC=8, SEQ_CRC=9, END_FRAME=10, EXEC=11;
    reg [3:0] state;
    reg [15:0] words[0:255];
    reg [4:0] bindings[0:255], tails[0:127];
    // Clifford and terminal packets reuse the tail store. Measure and
    // When use the first instruction word in their request slot.
    localparam [2:0] FACTORY=0, CLIFFORD=1, TERMINAL=2, TAKE=3, MEASURE=4, WHEN=5,
                     PARITY=6, CULTIVATE=7;
    reg [2:0] format[0:15];
    reg [3:0] written; // load-time definite assignment, separate from mid
    reg [2:0] tail_count[0:15];
    reg [1:0] last_attempt[0:15];
    reg [3:0] last_req;

    // Both CRC8 checks include the incoming checksum and test for residue
    // zero. The zlib CRC32 instead reflects each byte before the next one
    // arrives, and compares the complemented result in big-endian order.
    function automatic [7:0] crc8_bit(input [7:0] crc, input b);
        crc8_bit={crc[6:0],1'b0} ^ ((crc[7]^b) ? 8'h07 : 8'h00);
    endfunction
    function automatic [31:0] crc32_byte(input [31:0] crc, input [7:0] b);
        integer i;
        reg [31:0] c;
        begin
            c=crc ^ {24'b0,b};
            for(i=0;i<8;i=i+1) c=(c>>1) ^ (c[0] ? 32'hedb88320 : 32'd0);
            crc32_byte=c;
        end
    endfunction
    reg [31:0] sequence_crc;
    reg [7:0] program_crc, image_crc;
    reg [14:0] shift;
    reg [3:0] bit_no, slot, address, last_pc;
    wire [15:0] incoming={shift,din};
    wire [7:0] octet=incoming[7:0];
    wire clifford_header=octet[7:3]==5'b01100;
    wire readout_header=octet[7:5]==3'b100;
    wire take_header=octet[7:3]==5'b11100;
    wire parity_header=octet[7:2]==6'b111100;
    wire measure_header=octet[7:4]==4'hc;
    wire when_header=octet[7:4]==4'hd;
    wire [7:0] next_program_crc=crc8_bit(program_crc,din);
    wire [7:0] next_image_crc=crc8_bit(image_crc,din);

    // Validate each complete routine as it arrives. offset is the first
    // block of this word. No measurement predicate may precede its result.
    reg [5:0] offset;
    reg [15:0] routed, starts, seen;
    reg [3:0] entry, cursor;
    reg [3:0] retry[0:15];
    wire [1:0] op_in=incoming[15:14];
    wire [2:0] src_in=incoming[13:11], dst_in=incoming[9:7];
    wire [6:0] end_block={1'b0,offset}+{1'b0,incoming[5:0]};
    wire bad_word=src_in==7 || (src_in==5 && offset<3) || (src_in==6 && offset<34) ||
        dst_in>4 || (dst_in==0 && incoming[6]) || (op_in==STORE && dst_in==0) ||
        (address==last_pc && op_in!=FIX) ||
        ((op_in==RUN || op_in==STORE) ? (incoming[5:0]==0 || end_block>34) :
         op_in==PORT ? (offset!=34 || incoming[5:0]>{2'b0,last_pc}) :
                       (offset!=35 || incoming[9:0]!=0));

    function automatic [5:0] first_block(input [3:0] i);
        case(format[i])
            CLIFFORD: first_block=36;
            TERMINAL: first_block=42;
            MEASURE: first_block=44;
            WHEN: first_block=45;
            PARITY: first_block=46;
            CULTIVATE: first_block=47;
            default: first_block=0;
        endcase
    endfunction

    // Read old locals and settled feedback for the entire issued block.
    // The PC remains on FIX during the unconditional tail of a factory
    // request. A standalone Clifford request has no program words at all.
    assign ready=state==EXEC && !fault && !done;
    // TakeT uses the same all-WAIT RUN 34 and PORT retry 0 as a
    // factory program. Its success path skips FIX and goes to TAKE.
    wire cultivated=CULTIVATION && ready && format[req]==CULTIVATE;
    assign cultivation_limit=cultivated ? last_attempt[req]+2'd1 : 2'd0;
    wire take_t=format[req]==TAKE || cultivated;
    wire [15:0] word=take_t ? (pc==0 ? 16'h0022 : pc==1 ? 16'h4000 : 16'h8000)
                            : words[{req,pc}];
    wire [2:0] src=word[13:11], dst=word[9:7];
    wire [1:0] read_bit=src[1:0]-2'd1, write_bit=dst[1:0]-2'd1;
    wire predicate=word[10] ^ (src==0 ? 1'b0 : src==5 ? head :
                               src==6 ? (checks==0) : regs[read_bit]);
    reg [5:0] remaining;
    wire [5:0] count=remaining!=0 ? remaining : word[5:0];
    wire [2:0] tail_index=block_index[2:0]-3'd4; // (block - 36) mod 8
    wire request_end=block_index!=47 &&
        (block_index>=42 || block_index==6'd35+{3'b0,tail_count[req]});
    // The effective basis uses the previous register value even if
    // this same instruction also writes that register on advance.
    assign mid_dest=ready && block_index==44 ? word[4:3] : 2'b00;
    wire basis=word[11] ^ (word[2] && mid[word[1:0]]);
    wire enabled=word[2] ^ mid[word[1:0]];
    // For a D0 MY request the high operand bit selects the Y/X pair.
    // A set guard takes the ordinary X branch. Route slot 7 is a
    // reserved encoding of the D0 stationary reader, never a wire.
    wire read_y = word[7] && !basis;
    assign route=!ready || take_t ? 5'd0 :
                 block_index==46 ? {4'd0,word[1]} :
                 block_index==44 ? {word[5],basis,read_y ? 3'd7 : word[10:8]} :
                 block_index==45 ? {enabled,word[11],word[10:8]} :
                 block_index>35 ? tails[{req,tail_index}] :
                 predicate ? bindings[{req,pc}] : 5'd0;
    assign inverse=ready && (block_index==44 ? word[6] :
                             block_index==46 ? word[0] : block_index==35 && predicate);
    assign is_last=ready && req==last_req && request_end;

    always @(posedge clk) begin
        if(rst) begin
            state<=SEQ_HEADER; fault<=0; done<=0; exhausted<=0; aborted<=0;
            sequence_crc<=32'hffffffff; image_crc<=0; program_crc<=0;
            shift<=0; bit_no<=0; slot<=0; address<=0; last_pc<=0; last_req<=0;
            entry<=0; cursor<=0; offset<=0; starts<=0; seen<=0; routed<=0;
            req<=0; pc<=0; regs<=0; block_index<=0; attempt<=0; remaining<=0;
            written<=0; mid<=0;
            head<=0; head_valid<=0; checks<=0; check_valid<=0;
        end else if(!fault && !done) begin
            if(state==EXEC) begin
                if(abort) begin
                    aborted<=1;
                    done<=1;
                end else if(load) fault<=1;
                else if(advance) begin
                    if(block_index==44) mid[mid_dest]<=mid_in;
                    // Reuse the frame unit's four-bit result bus. Both
                    // writes are atomic, leaving the upper registers alone.
                    if(block_index==46) mid[1:0]<=checks_in[1:0];
                    if(block_index<35 && predicate && dst!=0) regs[write_bit]<=word[6];
                    if(block_index>=2 && block_index<=30 && !block_index[0]) begin
                        head<=head_in;
                        head_valid<=1;
                    end
                    if(block_index==33) begin
                        checks<=checks_in;
                        check_valid<=1;
                    end
                    if(block_index==47) begin
                        // A rejected herald leaves both the live data
                        // decoder and the local PC untouched. On success
                        // enter the ordinary PORT -> TAKE continuation.
                        if(checks_in[0]) begin
                            checks<=0; check_valid<=1;
                            block_index<=34; pc<=1;
                        end else if(attempt==last_attempt[req]) begin
                            exhausted<=1; done<=1;
                        end else attempt<=attempt+1'b1;
                    end else if(block_index<34) begin
                        block_index<=block_index+1'b1;
                        remaining<=count-1'b1;
                        if(count==1) pc<=pc+1'b1;
                    end else if(block_index==34) begin
                        if(checks==0) begin
                            block_index<=take_t ? 6'd43 : 6'd35;
                            pc<=pc+1'b1;
                        end else if(attempt==last_attempt[req]) begin
                            exhausted<=1;
                            done<=1;
                        end else begin
                            // Keep PORT's write, forget the old meters.
                            block_index<=0; pc<=word[3:0]; attempt<=attempt+1'b1;
                            head<=0; head_valid<=0; checks<=0; check_valid<=0;
                        end
                    end else if(!request_end) block_index<=block_index+1'b1;
                    else if(req==last_req) done<=1;
                    else begin
                        req<=req+1'b1; pc<=0; regs<=0; attempt<=0; remaining<=0;
                        block_index<=first_block(req+1'b1);
                        head<=0; head_valid<=0; checks<=0; check_valid<=0;
                    end
                end
            end else if(advance) fault<=1;
            else if(!load) begin
                if(state==END_FRAME) begin
                    state<=EXEC;
                    block_index<=first_block(0);
                end
                else if(state!=SEQ_HEADER || bit_no!=0) fault<=1;
            end else begin
                shift<=incoming[14:0];
                bit_no<=bit_no+1'b1;
                if(bit_no[2:0]==7) begin
                    if(state!=WORDS) bit_no<=0;
                    if(state!=SEQ_CRC) sequence_crc<=crc32_byte(sequence_crc,octet);
                end
                if(state>=HEADER && state<=IMAGE_CRC) image_crc<=next_image_crc;
                if(state>=LENGTH && state<=INNER_CRC) program_crc<=next_program_crc;
                case(state)
                    SEQ_HEADER: if(bit_no==7) begin
                        if(octet[7:4]!=4'ha) fault<=1;
                        last_req<=octet[3:0];
                        state<=HEADER;
                    end
                    HEADER: if(bit_no==7) begin
                        // 0x61..0x66 are one through six route bytes
                        // followed by the usual per-request CRC8.
                        if(parity_header) begin
                            words[{slot,4'd0}]<={14'b0,octet[1:0]};
                            written[1:0]<=2'b11;
                        end else if(measure_header || when_header) begin
                            if(octet[2:0]>4) fault<=1;
                        end else if(take_header) begin
                            if(octet[1:0]==3 || (octet[2] && (!CULTIVATION || slot!=0)))
                                fault<=1;
                        end else if(readout_header) begin
                            // 0x80..0x9f contain the entire five-wire
                            // readout mask. Only a CRC8 follows.
                            if(slot!=last_req) fault<=1;
                            tails[{slot,3'd6}]<=octet[4:0];
                        end else if(clifford_header) begin
                            if(octet[2:0]==0 || octet[2:0]==7) fault<=1;
                        end else if(octet[7:5]!=2 || octet[4:3]==3 || octet[2:0]==7)
                            fault<=1;
                        format[slot]<=parity_header ? PARITY : measure_header ? MEASURE : when_header ? WHEN :
                            take_header ? (octet[2] ? CULTIVATE : TAKE) : readout_header ? TERMINAL :
                            clifford_header ? CLIFFORD : FACTORY;
                        last_attempt[slot]<=take_header ? octet[1:0] : octet[4:3];
                        tail_count[slot]<=octet[2:0];
                        address<=0;
                        state<=measure_header || when_header ? OPERAND :
                            readout_header || take_header || parity_header ? IMAGE_CRC :
                            clifford_header ? TAIL : LENGTH;
                    end
                    OPERAND: if(bit_no==7) begin
                        // incoming holds the header followed by the operand.
                        // Measure payload {MY, reset[1:0], dest[1:0], guard,
                        // source[1:0]}. Y (10) and raw T (11) need D4. Test the
                        // source before marking the destination as defined.
                        if(format[slot]==MEASURE) begin
                            if((octet[7] && incoming[11:8]!=0) || (octet[6] && incoming[10:8]!=4) ||
                               (octet[2] ? !written[octet[1:0]] : octet[1:0]!=0))
                                fault<=1;
                            written[octet[4:3]]<=1;
                        end else begin
                            // When payload {5'd0, invert, source[1:0]}.
                            if(octet[7:3]!=0 || !written[octet[1:0]]) fault<=1;
                        end
                        words[{slot,4'd0}]<=incoming;
                        state<=IMAGE_CRC;
                    end
                    LENGTH: if(bit_no==7) begin
                        if(octet[7:4]!=~octet[3:0]) fault<=1;
                        last_pc<=octet[7:4];
                        address<=0; entry<=0; cursor<=0; offset<=0; starts<=0; seen<=0;
                        state<=WORDS;
                    end
                    WORDS: if(bit_no==15) begin
                        if(bad_word) fault<=1;
                        words[{slot,address}]<=incoming;
                        routed[address]<=op_in==RUN || op_in==PORT;
                        case(op_in)
                            RUN,STORE: offset<=end_block[5:0];
                            PORT: begin
                                starts[entry]<=1;
                                retry[entry]<=incoming[3:0];
                                offset<=35;
                            end
                            FIX: begin
                                offset<=0;
                                entry<=address+1'b1;
                            end
                        endcase
                        if(address==last_pc) begin
                            address<=0;
                            state<=INNER_CRC;
                        end else address<=address+1'b1;
                    end
                    INNER_CRC: begin
                        // A routine needs at least three words, so at most
                        // five entries exist. Follow one retry per CRC bit
                        // to reject jumps into interiors and dead routines.
                        if(!starts[cursor]) fault<=1;
                        seen[cursor]<=1;
                        cursor<=retry[cursor];
                        if(bit_no==7) begin
                            if(next_program_crc!=0 || seen!=starts) fault<=1;
                            state<=BINDINGS;
                        end
                    end
                    BINDINGS: if(bit_no==7) begin
                        if(octet>30 || (octet!=0)!=routed[address]) fault<=1;
                        bindings[{slot,address}]<=octet[4:0];
                        if(address==last_pc) begin
                            address<=0;
                            state<=tail_count[slot]==0 ? IMAGE_CRC : TAIL;
                        end else address<=address+1'b1;
                    end
                    TAIL: if(bit_no==7) begin
                        // Route 31 (H on D4) is valid only in a Clifford
                        // packet. Legacy binding and tail ranges stay fixed.
                        if(octet==0 || octet>(format[slot]==CLIFFORD ? 31 : 30)) fault<=1;
                        tails[{slot,address[2:0]}]<=octet[4:0];
                        if(address+4'd1=={1'b0,tail_count[slot]}) state<=IMAGE_CRC;
                        address<=address+1'b1;
                    end
                    IMAGE_CRC: if(bit_no==7) begin
                        if(next_image_crc!=0) fault<=1;
                        address<=0;
                        if(slot==last_req) state<=SEQ_CRC;
                        else begin
                            slot<=slot+1'b1;
                            state<=HEADER;
                        end
                    end
                    SEQ_CRC: if(bit_no==7) begin
                        if(octet!=~sequence_crc[31:24]) fault<=1;
                        sequence_crc<=sequence_crc<<8;
                        if(address==3) state<=END_FRAME;
                        address<=address+1'b1;
                    end
                    default: fault<=1; // includes any bit beyond END_FRAME
                endcase
            end
        end
    end
endmodule
