// Merge one installed factory schedule and one data schedule. The directory
// and layer words are generated offline by php.walk_lake_rom. Hold the block
// inputs stable from begin_block to finished, except dock which is registered
// by the frame unit on the next_layer edge at early.
module walk_lake_layers #(
    parameter ROM_FILE="build/walk_lake_layers.hex"
)(
    input wire clk, rst, begin_block, next_layer,
    input wire [5:0] block_index,
    input wire [4:0] route,
    input wire head,
    input wire [3:0] checks,
    input wire prefetched, dock, inverse, cultivated,
    input wire [83:0] signs,
    output reg [3:0] factory_id,
    output wire valid, early, finished,
    output wire [1:0] kind,
    output wire [3:0] count,
    output wire [95:0] ops,
    output reg [13:0] factory_signs,
    output reg [10:0] data_signs,
    output reg [83:0] clear_mask
);
    localparam [3:0] INIT=0, NARROW=1, TY=2, S_NARROW=3, DUMP_NARROW=4, S=5,
                     DUMP=6, CHECK=7, WAIT_OUT=8, PORT=9, REJECT=10, HOLD=11,
                     INIT_NARROW=12;
    always @* begin
        case(block_index)
            0: factory_id=prefetched ? HOLD : INIT;
`ifdef WALK_LAKE_FAST
            // The first route fixes the five X+ inputs. Even a cold
            // attempt starts in post-route coordinates. The fast ROM
            // uses INIT alone at address 12, retaining both live signs.
            1: factory_id=HOLD;
`else
            1: factory_id=prefetched ? HOLD : NARROW;
`endif
            31: factory_id=head ? S : DUMP;
            32: factory_id=CHECK;
            33: factory_id=WAIT_OUT;
            34: factory_id=checks==0 ? PORT : REJECT;
            35: factory_id=INIT_NARROW;
            43: factory_id=cultivated ? HOLD : INIT_NARROW;
            default: factory_id=block_index>35 ? HOLD : !block_index[0] ? TY :
                                head ? S_NARROW : DUMP_NARROW;
        endcase
    end

    reg [135:0] rom[0:1023];
    initial $readmemh(ROM_FILE,rom);
    reg active, second, dock_ready;
    reg [5:0] index;
    wire fix_block=block_index==35;
    wire parity_block=block_index==46;
    wire direct_read=parity_block && route[0];
    wire read_block=block_index==42;
    wire measure_block=block_index==44;
    // TAKE (43) has a fixed schedule. The conditional Pauli (45)
    // changes only the frame and takes no physical walking interval.
    wire [5:0] data_id=direct_read ? (dock_ready && dock ? 6'd53 : 6'd52) :
                       parity_block ? (dock_ready && dock ? 6'd51 : 6'd50) :
                       fix_block ? (dock_ready && dock ? 6'd45 : 6'd44) :
                       block_index==43 ? 6'd48 : measure_block ? 6'd49 :
                       block_index==45 ? 6'd13 :
                       read_block ? 6'd47 : route==31 ? 6'd46 : 6'd13+{1'b0,route};
    wire [15:0] fdir=rom[{6'b0,factory_id}][15:0];
    wire [15:0] ddir=rom[{4'b0,data_id}][15:0];
    wire f_live=index<fdir[15:10], d_live=index<ddir[15:10];
    wire [135:0] frow=f_live ? rom[fdir[9:0]+{4'b0,index}] : 136'd0;
    wire [135:0] data_template=d_live ? rom[ddir[9:0]+{4'b0,index}] : 136'd0;
    // The final read uses route as a basis mask, including 31 for all X.
    // Patch the five Z bases before both operation issue and sign selection.
    reg [135:0] drow;
    // A read's unused second address now carries a Z birth flag.
    // The read signs still refer to the old lifetime until FOLD.
    wire early_reset=measure_block && !inverse && !route[4] &&
                      (route[3] || route[2:0]==7);
    integer i_basis;
    always @* begin
        drow=data_template;
        if(read_block && d_live)
            for(i_basis=0;i_basis<5;i_basis=i_basis+1)
                drow[15+12*i_basis]=route[i_basis];
        // The mid-circuit template first reads one wire and then
        // prepares a new patch in its slot. Translate the request's
        // Z,X,Y,T order to the physical Z,X,T,Y operation encoding.
        if(measure_block && d_live) begin
            drow[9:5]=route[2:0]==7 ? 5'd14 : 5'd14+{2'b0,route[2:0]};
            drow[16:15]=data_template[4:3]==0 ?
                {inverse,inverse ^ route[4]} : route[2:0]==7 ? 2'b11 : {1'b0,route[3]};
            if(early_reset && data_template[4:3]==2) drow[10]=1;
        end
        if(parity_block && d_live && data_template[4:3]==2) begin
            drow[10]=1;                    // D3
            if(direct_read) drow[22]=1;    // D4, with V4 vacant
        end
        if(parity_block && !direct_read && index==5) begin
            drow[2:0]=1;                  // D4 only, D3 already restarted
            drow[64:5]={48'd0,data_template[28:17]};
        end
    end

    // At the same index, combine like kinds in factory-first order.
    // Unlike kinds run in separate layers, ordered prep, join, read.
    wire [1:0] fk=frow[4:3], dk=drow[4:3];
    wire split=frow[2:0]!=0 && drow[2:0]!=0 && fk!=dk;
    assign finished=active && !f_live && !d_live;
    assign early=active && (fix_block || parity_block) && index==(direct_read ? 2 : 3) && !dock_ready;
    assign valid=active && !finished && !early;
    wire emit_f=valid && frow[2:0]!=0 && (!split || (fk<dk)!=second);
    wire data_selected=valid && drow[2:0]!=0 && (!split || (dk<fk)!=second);
`ifdef WALK_LAKE_FLYBY
    // The installed PORT row is ZZ W6,W0 followed by XX W5,D5.
    // Hold its ROM index until both have folded. Any simultaneous data
    // joins travel with the first operation. A different kind still
    // precedes/follows the pair according to the ordinary split rule.
    reg port_second;
    wire port_row=factory_id==PORT && index==1;
    wire emit_d=data_selected && !port_second;
    // Slice the meter column together with the operation. Each FOLD
    // consumes exactly the first endpoint of the join just completed.
    // At the accepted cut F0 inherits an existing CSS lifetime. Append
    // a fifth entry to the four PORT preparations. The reserved b=1 on
    // a T prep means attach the input, with no reset or source runway.
    wire attach=cultivated && factory_id==PORT && index==0;
    wire [135:0] issued_f=attach ?
        {frow[135:65],12'h820,frow[52:3],3'd5} : port_row ?
        {57'd0, (port_second ? frow[92:79] : frow[78:65]),
         48'd0, (port_second ? frow[28:17] : frow[16:5]), fk, 3'd1} : frow;
`else
    wire emit_d=data_selected;
    wire [135:0] issued_f=frow;
`endif
    wire [2:0] nf=emit_f ? issued_f[2:0] : 3'd0;
    wire [2:0] nd=emit_d ? drow[2:0] : 3'd0;
    assign count={1'b0,nf}+{1'b0,nd};
    assign kind=emit_f ? fk : emit_d ? dk : 2'd0;
`ifdef WALK_LAKE_FAST
    // Disjoint CSS reads can finish on the last row of the preceding
    // split guard. Keep two issues and their separate meter columns.
    // Bit 95 is available only in a short layer. Neither a data route
    // nor a PORT joint may participate, even on the same ROM index.
    wire fold_css=block_index>=2 && block_index<=31 && route==0 &&
        emit_f && !d_live && count<=2 && frow[135];
`else
    wire fold_css=0;
`endif
    // Each operation is {basis[1:0], b[4:0], a[4:0]}, first in low bits.
    assign ops={fold_css,95'd0} |
               (emit_f ? {36'd0,issued_f[64:5]} : 96'd0) |
               (emit_d ? ({36'd0,drow[64:5]} << (nf*12)) : 96'd0);
    always @(posedge clk) begin
        if(rst || begin_block) begin
            active<=!rst;
            index<=0; second<=0; dock_ready<=0;
`ifdef WALK_LAKE_FLYBY
            port_second<=0;
`endif
        end else if(next_layer) begin
            if(early) dock_ready<=1;
            else if(valid) begin
`ifdef WALK_LAKE_FLYBY
                port_second<=port_row && emit_f && !port_second;
                if(!(port_row && emit_f && !port_second))
`endif
                if(split && !second) second<=1;
                else begin
                    index<=index+((direct_read || early_reset) && dk==2 ? 2 : 1);
                    second<=0;
                end
            end
        end
    end

    // A join consumes the meter at its first endpoint. A read consumes
    // the X or Z sign that anticommutes with the measured Z or X basis.
    // Even a zero packet column must clear its sign.
    function automatic [97:0] readings(input [135:0] row, input [83:0] bits);
        integer i;
        reg [6:0] pos;
        reg [83:0] used;
        reg [13:0] delta;
        begin
            used=0; delta=0;
            for(i=0;i<5;i=i+1) begin
                if(i<row[2:0] && row[4:3]!=0) begin
                    pos=3*row[5+12*i+:5];
                    // A logical Y anticommutes with either Pauli frame
                    // component. Consume both, even when they cancel.
                    if(row[4:3]==2 && row[15+12*i+:2]==3) begin
                        used[pos+:2]=2'b11;
                        if(^bits[pos+:2]) delta=delta^row[65+14*i+:14];
                    end else begin
                        pos=pos+(row[4:3]==1 ? 2 : row[15+12*i]);
                        used[pos]=1;
                        if(bits[pos]) delta=delta^row[65+14*i+:14];
                    end
                end
            end
            readings={used,delta};
        end
    endfunction
    wire [97:0] fdelta=emit_f ? readings(issued_f,signs) : 98'd0;
    wire [97:0] ddelta=emit_d ? readings(drow,signs) : 98'd0;
    integer q;
    always @* begin
        factory_signs=fdelta[13:0];
        data_signs=ddelta[10:0];
        clear_mask=fdelta[97:14] | ddelta[97:14];
        if(finished) begin
            // PORT's extra D5 belongs to the factory packet. Consume only
            // surviving data signs. Destructive readout already took the
            // anticommuting sign of each D patch in its meter layer.
            if(!read_block) begin
                clear_mask[42+:15]={5{3'b011}};
                for(q=0;q<5;q=q+1) begin
                    data_signs[q]=signs[42+3*q];
                    data_signs[q+5]=signs[43+3*q];
                end
            end
            case(factory_id)
                CHECK,WAIT_OUT: begin
                    clear_mask[1:0]=2'b11;
                    factory_signs[0]=signs[0];
                    factory_signs[5]=signs[1];
                end
                PORT: begin
                    clear_mask[57+:2]=2'b11;
                    factory_signs[1:0]=signs[57+:2];
                    // No following INIT overwrites F0 on a cultivated
                    // request. Consume its unused readout sign too, so
                    // the empty lane cannot leak it into a later HOLD.
                    if(cultivated) clear_mask[1:0]=2'b11;
                end
                REJECT: begin end
                default: begin
                    clear_mask[14:0]={5{3'b011}};
                    for(q=0;q<5;q=q+1) begin
                        factory_signs[q]=(factory_id!=INIT) && signs[3*q];
                        factory_signs[q+5]=signs[3*q+1];
                    end
                    if(factory_id==TY) begin
                        clear_mask[16:15]=2'b11;
                        factory_signs[13]=signs[15]^signs[16];
                    end
                end
            endcase
        end
    end
endmodule
