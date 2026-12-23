// Fixed-Y B profile. These names describe full intervals of quantum time.
// BASE and RETIRE are explicit local barriers and do not move either tape.
`ifndef WALK_LAKE_PIPELINE_STAGES_SVH
`define WALK_LAKE_PIPELINE_STAGES_SVH
`define BP_SUPPLY         6'd1
`define BP_PREP           6'd2
`define BP_WZZ            6'd3
`define BP_BIRTH          6'd4
`define BP_WAIT           6'd5
`define BP_BELL           6'd6
`define BP_BELL_GUARD     6'd7
`define BP_D23            6'd8
`define BP_D23_GUARD      6'd9
`define BP_D34            6'd10
`define BP_D34_GUARD      6'd11
`define BP_BASE           6'd12
`define BP_READ           6'd13
`define BP_MY             6'd14
`define BP_RESET          6'd15
`define BP_PAD            6'd16
`define BP_RETIRE         6'd17
`define BP_H_CLEAR        6'd18
`define BP_H_CLEAR_GUARD  6'd19
`define BP_H_WAIT         6'd20
`define BP_H_LAUNCH       6'd21
`define BP_H_BIRTH        6'd22
`define BP_H_JOIN         6'd23
`define BP_H_SPLIT        6'd24
`define BP_H_READ         6'd25
`define BP_H_DRAIN        6'd26
`define BP_H_RESET        6'd27
`endif
