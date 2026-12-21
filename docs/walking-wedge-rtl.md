# The diagonal T station in RTL

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

[SystemVerilog](../rtl/walk_wedge.sv) · [Circuit differential](../php/walk_wedge_rtl.py) · [Results](walk-wedge-rtl.json) · [Tests](../tests/test_walk_wedge_rtl.py) · [Preparation argument](walking-tip-audit.md)

A phase error on any of the six nonseed top resets at distance seven used to flip packet bit 9 silently. In the revised station, each produces a first-round detector. The raw seed remains exposed. The experiment below runs the parked station of a T+Y lap of the [revised factory](walking-box-decoder.md) through its first moving comparison. Existing recordings of the row preparation retain their original meaning.

## Physical interface

Use an odd `D` at least three. Every vector uses the full two-tape site numbering. Wire `y*7*(D+1) + floor(x/2)` addresses physical position `(x,y)` in doubled lab coordinates. The station starts half a slot east of dock five at `(11*(D+1), 0)`. At distance seven the raw T is at (89,1), wire 100.

* Sample synchronous `rst` before use. The bench holds reset for two clocks before inspecting outputs, then checks another reset edge. This lets the mapped LUT simulation clear the initially unknown busy bit and then the state that depends on it.
* Assert `ce`, `start` and `t_lap` together on the first reset edge. While busy each enabled rising edge advances one elementary layer. Stalls suppress all gate strobes. A second start while busy is ignored.
* Read the drive masks **before** each edge. Layer 0 asserts `seed` once and prepares every other data site in X on or above the diagonal and Z below. It also resets the check ancillas. Later stationary resets touch only those ancillas. Layers 1 through 4 assert `cx_se`, `cx_sw`, `cx_ne` or `cx_nw` at the check, pointing toward the data. The static `check_x` bit selects the check as control, otherwise the data controls. Layer 5 asserts `meas_x` and `meas_z`.
* Supply raw `reports` on layer 5. For one clock **after** that edge, `valid` marks the comparison, `mask` identifies every enabled check and `hits` contains its discrepancy. The first comparison enables X centers with column greater than row and Z centers with row greater than column. These inequalities apply to the check lattice. Every stationary measurement is retained for the next XOR, including the random first outcomes.
* The moving driver takes over at comparison D+1, counting from zero. This block keeps its gate strobes low and consumes one final set of reports. Top Z checks read in place and all others read one physical hop northwest. The layer-5 result remains indexed by the old centers and pulses `handoff` with `valid` as `busy` falls.

For packed reports, `report_taps(d,t)` pairs each consumed physical wire with the corresponding row-local input index, including the moving contraction. For the first row, `packed_taps(d)` gives triples of detector ID, wire and packed index. At distance seven the 240 incoming comparisons precede the 21 wedge comparisons. For example detector 243 reads physical wire 158, packed bit 141. The caller owns the incoming comparisons, moving gates, Y source and all subsequent measurements. The station uses local report taps and shared timing enables. Routing those enables and distributing the start pulse are outside the area estimate.

## Checks and cost

The driver inspects the physical [T+Y circuit](../php/walk_tip_audit.py) for gate targets and record order. It verifies seed placement against the physical RT instruction. Stim uses an annotated Clifford input at that site for Pauli propagation. The hardware emits a distinct raw-T strobe. Stim measurement records include the actual random check signs and the incoming reference probes. Only the physical M and MX reports go to Icarus. The driver compares every drive, mask and hit bit and their timing, including stalls, a mid-window reset and consecutive launches.

Each distance has one clean control, one forced Z per top site, one trial per check with its first and moving readouts inverted, and 15 noisy laps using gate rate 0.001 and idle rate 0.0001. Every forced Z, including the seed fault, flips only sign bit 9 over the full lap. All are silent in the old circuit. In the revised RTL at distance seven columns 1 and 2 hit 243, columns 3 and 4 hit 249, and columns 5 and 6 hit 255. The seed at column 0 remains silent. These IDs are available from `record(7, column)` for a decoder test.

| Distance | Trials | First checks | Comparisons per trial | LUT6 | Flip-flops | Longest LUT path |
|---|---:|---:|---:|---:|---:|---:|
| 3 | 27 | 3 | 35 | 50 | 27 | 4 |
| 5 | 45 | 10 | 154 | 75 | 59 | 4 |
| 7 | 71 | 21 | 405 | 115 | 108 | 4 |

Yosys 0.72 and ABC mapped the standalone station. All 143 mapped traces matched the RTL. The counts exclude the rest of the factory, qubit electronics and placement. These tests establish functional agreement for the sampled circuits. They give no routed clock rate or logical failure estimate.

Use the [walk dependencies](../requirements-walk.txt), Icarus and Yosys with ABC. Omit `--synth` for RTL-only replay.

~~~sh
python -m php.walk_wedge_rtl --synth > docs/walk-wedge-rtl.json
python -m unittest tests.test_walk_wedge_rtl tests.test_walk_tip_audit
~~~
