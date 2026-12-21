// Comparison half of a distance-seven station instruction. The four planes
// in ascending order are outgoing F, outgoing C, current F, current C.
// Keep two acquired rows per ring, independent of how many clocks the
// decoder spends on a comparison. At a cut both planes need the same past.
module walk_pair_compare(
    input wire clk, rst, advance, align,
    input wire [555:0] descriptors,
    input wire [7:0] slot,
    input wire [1:0] plane,
    input wire [4095:0] raw,
    output wire [15:0] sensor,
    output wire [63:0] ids,
    output wire [39:0] probes,
    output reg fault
);
    // Each 24-bit slot contains a row-relative ID and parity rule number.
    // Rules hold five {age,ordinal} taps. Age 3 is the sign bank.
    reg [23:0] slots [0:157367];
    reg [59:0] parities [0:23487];
`ifdef SYNTHESIS
    initial begin
        $readmemh("compare_slots.hex",slots);
        $readmemh("compare_parities.hex",parities);
    end
`else
    string path;
    initial begin
        if(!$value$plusargs("MICRO=%s",path)) $fatal(1,"missing comparison rules");
        $readmemh({path,"/compare_slots.hex"},slots);
        $readmemh({path,"/compare_parities.hex"},parities);
    end
`endif

    reg [2047:0] old, older;
    wire [3:0] overflow;
    wire [4095:0] history [0:3];
    for(genvar p=0;p<4;p=p+1) begin : planes
        wire [9:0] count=descriptors[139*p+16+:10];
        assign probes[p*10+:10]={1'b0,descriptors[139*p+26+:9]};
        assign overflow[p]=|(raw[p*1024+:1024] >> count);
        assign history[p]={1024'd1,older[(p%2)*1024+:1024],
                           old[(p%2)*1024+:1024],raw[p*1024+:1024]};
    end

    // At the Bell handoff, FIX consumes five old computer ports, then
    // the output of PORT. INIT has no incoming factory checks. Every
    // other join has identical port order on each side of the cut.
    wire handoff=align && probes[29:20]==0 && probes[9:0]!=0;
    wire mismatched=handoff ? probes[39:30]!=probes[19:10]+probes[9:0] :
        (probes[39:30]!=probes[19:10] || probes[29:20]!=probes[9:0]);
    for(genvar s=0;s<4;s=s+1) begin : sectors
        wire [7:0] previous_c=descriptors[139+35+s*26+18+:8];
        wire [3:0] parity;
        wire [63:0] local_ids;
        for(genvar p=0;p<4;p=p+1) begin : compare
            localparam integer BASE=139*p;
            wire [15:0] first=descriptors[BASE+:16];
            wire [17:0] ptr=descriptors[BASE+35+s*26+:18];
            wire [7:0] count=descriptors[BASE+35+s*26+18+:8];
            wire shift=p==0 && handoff;
            wire [7:0] index=shift ? slot-previous_c : slot;
            wire valid=index<count && (!shift || slot>=previous_c);
            wire [23:0] entry=slots[valid ? ptr+{10'd0,index} : 18'd0];
            wire [59:0] taps=parities[entry[14:0]];
            wire [4:0] terms;
            for(genvar k=0;k<5;k=k+1) begin : inputs
                assign terms[k]=history[p][taps[k*12+:12]];
            end
            assign parity[p]=valid && (^terms);
            assign local_ids[16*p+:16]=valid ? first+{7'd0,entry[23:15]} : 16'd0;
        end
        // Combine random half-checks *before* they take up any queue
        // slots. At a true initial/final boundary the probes are retained.
        wire factory=parity[2] ^ (!handoff && parity[0]);
        wire computer=parity[3] ^ parity[1] ^ (handoff && parity[0]);
        assign sensor[4*s+:4]=align ? {computer,factory,2'b00} : parity;
        assign ids[16*s+:16]=local_ids[{plane,4'd0}+:16];
    end

    always @(posedge clk) begin
        if(rst) begin
            old<=0;
            older<=0;
            fault<=0;
        end else if(advance) begin
            if(|overflow || (align && mismatched)) fault<=1;
            older<=old;
            old<=raw[4095:2048];
        end
    end
endmodule
