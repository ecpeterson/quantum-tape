// One program per reset. Sample MSB first on load. The length byte holds
// the last PC and its complement, followed by 16-bit words and CRC-8/07.
// On issue, pc, word and execute describe this lap using the old registers.
// A taken write becomes visible on the edge, even inside a repeated RUN.
module walk_pair_program(
    input wire clk, rst, load, din, issue,
    input wire [5:0] lap,
    input wire head_valid, branch, check_valid,
    input wire [3:0] checks,
    output wire loaded, execute,
    output wire [3:0] pc, regs,
    output wire [15:0] word,
    output wire fault
);
    localparam [1:0] LENGTH=0, WORDS=1, CRC=2, READY=3;
    localparam [1:0] RUN=0, PORT=1, FIX=2, STORE=3;
    reg [1:0] state;
    reg failed;
    reg [15:0] memory[0:15];
    reg [3:0] bit_no, address, last_pc;
    reg [14:0] shift;
    reg [7:0] crc;
    wire [15:0] incoming={shift,din};
    wire [7:0] next_crc={crc[6:0],1'b0} ^ ((crc[7]^din) ? 8'h07 : 8'h00);
    assign loaded=state==READY;

    // Every possible entry starts a whole attempt: 34 RUN/STORE laps, PORT,
    // then FIX. Validate the linear schedule while the bits arrive.
    reg [5:0] offset;
    wire [1:0] op_in=incoming[15:14];
    wire [2:0] src_in=incoming[13:11], dst_in=incoming[9:7];
    wire [6:0] end_lap={1'b0,offset}+{1'b0,incoming[5:0]};
    wire bad_word=src_in==7 || (src_in==5 && offset<3) || (src_in==6 && offset<34) ||
        (op_in==STORE && dst_in==0) || dst_in>4 || (dst_in==0 && incoming[6]) ||
        (address==last_pc && op_in!=FIX) ||
        ((op_in==RUN || op_in==STORE) ? (incoming[5:0]==0 || end_lap>34) :
         op_in==PORT ? (offset!=34 || incoming[5:0]>{2'b0,last_pc}) :
         op_in==FIX  ? (offset!=35 || incoming[9:0]!=0) : 1'b1);

    // Follow one rejection edge per CRC bit. At least three words per
    // attempt means at most five entries, so by the last bit all reachable
    // entries have been seen. A branch into a RUN interior is illegal.
    reg [3:0] entry, cursor;
    reg [3:0] retry[0:15];
    reg [15:0] starts, seen;
    wire bad_load=load && (
        (state==LENGTH && bit_no==7 && incoming[7:4]!=~incoming[3:0]) ||
        (state==WORDS && bit_no==15 && bad_word) ||
        (state==CRC && (!starts[cursor] || (bit_no==7 && (next_crc!=0 || seen!=starts)))) ||
        loaded);

    reg [3:0] index, storage;
    reg [5:0] expected, remaining;
    reg halted, head_ready, last_head, check_ready, check_ok;
    assign pc=index;
    assign regs=storage;
    assign word=loaded ? memory[index] : 16'd0;
    wire [1:0] op=word[15:14];
    wire [2:0] src=word[13:11], dst=word[9:7];
    wire [1:0] read_bit=src[1:0]-2'd1, write_bit=dst[1:0]-2'd1;
    wire predicate=word[10] ^ (src==0 ? 1'b0 : src==5 ? last_head :
                               src==6 ? check_ok : storage[read_bit]);
    wire [5:0] count=remaining!=0 ? remaining : word[5:0];
    wire t_lap=lap>=2 && lap<=30 && !lap[0];
    wire bad_feedback=(head_valid || check_valid) &&
        (!loaded || halted || issue || expected!=lap+6'd1 ||
         (head_valid && (!t_lap || head_ready)) ||
         (check_valid && (lap!=33 || check_ready)));
    wire bad_issue=issue && (
        !loaded || load || halted || lap!=expected || index>last_pc ||
        (src==5 && (lap<3 || !head_ready)) || (src==6 && (lap<34 || !check_ready)) ||
        (op!=FIX && index==last_pc) ||
        ((op==RUN || op==STORE) ? (count==0 || {1'b0,lap}+{1'b0,count}>34) :
         op==PORT ? (lap!=34 || !check_ready || word[5:0]>{2'b0,last_pc}) :
         op==FIX  ? lap!=35 : 1'b1));
    // An invalid issue must suppress the command before its sampling edge.
    assign fault=failed || (!rst && (bad_issue || bad_feedback));
    wire take=issue && !rst && !fault && predicate;
    assign execute=take && op!=STORE;

    always @(posedge clk) begin
        if(rst) begin
            state<=LENGTH; failed<=0; bit_no<=0; address<=0; last_pc<=0;
            shift<=0; crc<=0; offset<=0; entry<=0; cursor<=0; starts<=0; seen<=0;
            index<=0; storage<=0; expected<=0; remaining<=0; halted<=0;
            head_ready<=0; last_head<=0; check_ready<=0; check_ok<=0;
        end else if(bad_load || fault) failed<=1;
        else if(load) begin
            shift<=incoming[14:0];
            crc<=next_crc;
            bit_no<=bit_no+1'b1;
            case(state)
                LENGTH: if(bit_no==7) begin
                    last_pc<=incoming[7:4];
                    state<=WORDS; bit_no<=0;
                end
                WORDS: if(bit_no==15) begin
                    memory[address]<=incoming;
                    case(op_in)
                        RUN, STORE: offset<=end_lap[5:0];
                        PORT: begin
                            offset<=35;
                            starts[entry]<=1;
                            retry[entry]<=incoming[3:0];
                        end
                        FIX: begin
                            offset<=0;
                            if(address!=last_pc) entry<=address+1'b1;
                        end
                        default: failed<=1;
                    endcase
                    if(address==last_pc) state<=CRC;
                    else address<=address+1'b1;
                end
                CRC: begin
                    seen[cursor]<=1;
                    cursor<=retry[cursor];
                    if(bit_no==7) state<=READY;
                end
                default: failed<=1;
            endcase
        end else if(issue) begin
            if(take && dst!=0) storage[write_bit]<=word[6];
            // A previous attempt's feedback never supplies a predicate.
            // The freshly issued T supersedes the previous head after
            // reading it, before the new result arrives in flight.
            if(lap==0 || t_lap) head_ready<=0;
            if(lap==0) check_ready<=0;
            case(op)
                RUN, STORE: begin
                    expected<=lap+1'b1;
                    remaining<=count-1'b1;
                    if(count==1) index<=index+1'b1;
                end
                PORT: begin
                    expected<=check_ok ? 35 : 0;
                    index<=check_ok ? index+1'b1 : word[3:0];
                end
                FIX: halted<=1;
                default: failed<=1;
            endcase
        end else begin
            if(head_valid) begin
                last_head<=branch;
                head_ready<=1;
            end
            if(check_valid) begin
                check_ok<=checks==0;
                check_ready<=1;
            end
        end
    end
endmodule
