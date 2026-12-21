// Resolve a geometry request using the row actually issued by the sequencer.
// Externally this presents the two synchronous ports used by walk_pair_grid.
// The pointers on those ports are virtual addresses. No expanded grid exists.
// Point requests use the first port, page-directory and time-range requests
// use both, and a gate/neighbor/arc query uses the first port alone.
module walk_pair_stencil(
    input wire clk,rst,bind_row,
    input wire [11:0] instruction,
    input wire [53:0] layout_word,
    input wire [31:0] addr_a,addr_b,
    output reg [127:0] data_a,data_b,
    output reg fault
);
    reg [127:0] shape [0:15];
    reg [18:0] origin [0:15];
    reg [15:0] starts [0:4095];
    reg [7:0] times [0:410999];
    reg [39:0] checks [0:262143];
    reg [274:0] offsets [0:32767];
    reg [63:0] rules [0:16383];
    reg [47:0] choices [0:524287];
    reg [38:0] legs [0:4095];
    reg [18:0] arcs [0:65535];
`ifdef SYNTHESIS
    initial begin
        $readmemh("shape.hex",shape);
        $readmemh("origin.hex",origin);
        $readmemh("prefix.hex",starts);
        $readmemh("times.hex",times);
        $readmemh("checks.hex",checks);
        $readmemh("offsets.hex",offsets);
        $readmemh("rules.hex",rules);
        $readmemh("choices.hex",choices);
        $readmemh("legs.hex",legs);
        $readmemh("arcs.hex",arcs);
    end
`else
    string path;
    initial begin
        if(!$value$plusargs("MICRO=%s",path)) $fatal(1,"missing gate stencils");
        $readmemh({path,"/shape.hex"},shape);
        $readmemh({path,"/origin.hex"},origin);
        $readmemh({path,"/prefix.hex"},starts);
        $readmemh({path,"/times.hex"},times);
        $readmemh({path,"/checks.hex"},checks);
        $readmemh({path,"/offsets.hex"},offsets);
        $readmemh({path,"/rules.hex"},rules);
        $readmemh({path,"/choices.hex"},choices);
        $readmemh({path,"/legs.hex"},legs);
        $readmemh({path,"/arcs.hex"},arcs);
    end
`endif

    // A previously issued row can be reused across different attempts.
    // FIX1 entered after selection also needs the already executed FIX0
    // prefix. That instruction carries both logical frame conventions.
    reg [53:0] issued [0:4095];
    reg [4095:0] seen;
    wire page=addr_a[31];
    wire lookup=page || addr_a[22];
    wire [1:0] kind=addr_a[30:29];
    wire [3:0] code=page ? addr_a[28:25] : addr_a[21:18];
    wire [17:0] quotient=addr_a[17:0]/3;
    wire [15:0] v=page ? addr_a[24:9] : quotient[15:0]+1'b1;
    wire [18:0] time_index=origin[code]+{3'b0,v}-1;
    wire [7:0] dt=times[time_index];
    wire alt=code==6 && dt<=64 && !seen[{code,dt}];
    wire [11:0] rid={alt ? 4'd5 : code,dt};
    wire [53:0] row=issued[rid];
    wire [18:0] start=alt ? row[53:35] : row[34:16];
    wire [18:0] index=start+{3'b0,v}-{3'b0,row[15:0]};
    wire [39:0] site=checks[index[17:0]];
    wire [274:0] steps=offsets[site[25:11]];
    wire [63:0] rule=rules[site[39:26]];
    wire [6:0] j=addr_a[6:0];
    wire [18:0] pick=rule[18:0]+{12'd0,j}+(kind==0 ? {12'd0,rule[32:26]} : 0);
    wire [47:0] operands=choices[pick];
    // XOR the X/Z columns of a single physical gate. Low bits select
    // relative check positions. High bits flip the associated frame.
    wire [38:0] effect=legs[operands[11:0]]^legs[operands[23:12]]^
                       legs[operands[35:24]]^legs[operands[47:36]];
    wire [18:0] arc=arcs[rule[60:45]+{9'b0,j}];
    function automatic [15:0] endpoint(input [4:0] k);
        reg [10:0] delta;
        begin
            delta=steps[k*11+:11];
            endpoint=k==31 ? 0 : v+{{5{delta[10]}},delta};
        end
    endfunction
    // Drop the low set bit after each output. This preserves local ID
    // order even for checks whose sensor slots straddle a sector.
    wire [24:0] live [0:4];
    wire [15:0] stop [0:4];
    wire [79:0] support;
    assign live[0]=effect[24:0];
    assign stop[0]=0;
    for(genvar h=0;h<4;h=h+1) begin : emit
        reg [4:0] k;
        integer b;
        always @* begin
            k=31;
            for(b=24;b>=0;b=b-1) if(live[h][b]) k=b[4:0];
        end
        wire [15:0] id=endpoint(k);
        assign live[h+1]=live[h]&(live[h]-1'b1);
        assign support[20*h+:20]={4'b0,id};
        assign stop[h+1]=id!=0 ? id : stop[h];
    end
    wire [7:0] latest=times[origin[code]+{3'd0,stop[4]}-1];

    always @(posedge clk) begin
        data_a<=0; data_b<=0;
        if(rst) begin
            seen<=0; fault<=0;
        end else begin
            if(bind_row) begin
                issued[instruction]<=layout_word;
                seen[instruction]<=1;
                if(!instruction || !layout_word[15:0]) fault<=1;
            end
            if(lookup && (!seen[rid] || v<row[15:0] || index[18])) fault<=1;
            if(page) case(kind)
                0,1: begin
                    if(!effect[24:0] || |live[4]) fault<=1;
                    data_a<={26'd0,latest,effect[38:25],support};
                end
                2: data_a<={112'd0,endpoint(j[4:0])};
                3: data_a<={94'd0,arc[18:5],4'd0,endpoint(arc[4:0])};
            endcase
            else if(lookup) begin
                if(addr_b==0)
                    data_a<={97'd0,site[10:6],4'd0,site[5:0],8'd0,dt};
                else begin
                    data_a<={3'b111,code,v,9'd0,3'b110,code,v,9'd0,
                             3'b101,code,v,9'd0,3'b100,code,v,9'd0};
                    data_b<={64'd0,13'd0,rule[63:61],11'd0,rule[44:40],
                             9'd0,rule[25:19],9'd0,rule[39:33]};
                end
            end else if(addr_a[16]) begin
                data_a<={112'd0,starts[addr_a[11:0]]};
                data_b<={112'd0,starts[addr_b[11:0]]};
            end else if(addr_a!=0) data_a<=shape[addr_a[3:0]];
        end
    end
endmodule
