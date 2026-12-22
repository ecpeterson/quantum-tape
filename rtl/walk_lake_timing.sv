// Internal layer timing for the forward-port build. A folded factory
// measurement uses two issues. Its join retains half a slot of separate
// walking and the read uses the other half before the destructive cut.
// Together they retain a full slot from the split to the physical read.
// The read always has a full retirement slot. The optional short-split
// profile also halves the post-split interval for other ordinary joins.
// Neither option changes the Bell pair's one-pitch join and full guard.
module walk_lake_timing (
    input wire [1:0] kind,
    input wire [3:0] count,
    input wire [95:0] ops,
    output wire compact
);
    wire bell=count==1 && ops[11:0]=={2'd1,5'd19,5'd12};
    // Never interpret a basis bit in a full eight-operation issue as
    // timing metadata. The two marked factory layers have 1 or 2 ops.
    wire folded=count<=2 && ops[95];
`ifdef WALK_LAKE_SHORT_SPLIT
    wire short_guard=1;
`else
    wire short_guard=folded;
`endif
    assign compact=(kind==1 && !bell && short_guard) || (kind==2 && folded);
endmodule
