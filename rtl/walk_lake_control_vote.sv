// One endpoint of the triplicated control network. Vote whole words so
// unrelated fields cannot be spliced together on loss of a second path.
// A pair is usable only when both members are still trusted. Match returns
// false for an unknown word in four-state simulation, even against itself.
module walk_lake_control_vote #(parameter integer WIDTH=1) (
    input wire [WIDTH-1:0] a,b,c,
    input wire [2:0] bad,
    output wire [2:0] pairs,    // [0] AB, [1] AC, [2] BC
    output wire [WIDTH-1:0] word
);
    function automatic same(input [WIDTH-1:0] lhs, rhs);
        begin
            if(lhs==rhs) same=1'b1;
            else same=1'b0;
        end
    endfunction
    assign pairs[0]=!bad[0] && !bad[1] && same(a,b);
    assign pairs[1]=!bad[0] && !bad[2] && same(a,c);
    assign pairs[2]=!bad[1] && !bad[2] && same(b,c);
    assign word=|pairs[1:0] ? a : pairs[2] ? b : {WIDTH{1'b0}};
endmodule
