# A clocked front end for moving surgery

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

[Source](../rtl/walk_surgery.sv) · [Compiler and replay](../php/walk_surgery_rtl.py) · [Verification data](walk-surgery-rtl.json) · [Fault and decoder study](walking-hooks.md)

The front end keeps its two unresolved detector slices and boundary hints across a merge, a split and a change of partner. It consumes the detector comparisons for one selected CSS sector. The measurements that generate those comparisons, handling the promoted charges in the wider automaton, and committing frame bits to a logical consumer are separate jobs.

## Use the circuit

Generate a stand-alone SystemVerilog file from a schedule. The example uses three live patches at distance five and measures AB, BC, then AB. With the default spacing there is one pitch between starts. Use `--gap 0` for an immediate partner change.

```sh
python -m php.walk_surgery_rtl --carry -d 5 --out build/walk-rtl/front-carry5.sv --emit-only
python -m php.walk_surgery_rtl --carry -d 5 --synth
python -m unittest tests.test_walk_surgery_rtl
```

The generated top module is `walk_surgery`. Each spatial coordinate has a fixed bit index in `events` and `promote`. Use `Layout(g).site[v]` for detector v. Coordinates follow the walking patch. For d = 5 on three patches in Z, the index is 16j + x − 1 in a 96-bit plane. The wrapper masks off unused locations including absent seams. Only the report bits depend on the shot. The entire sequence of masks is compiled from geometry and clock, so a different schedule needs a new wrapper.

1. Pulse synchronous `rst` once to begin a run. A low `en` freezes the state and outputs. Count transactions only on enabled edges.
2. Present one slice when `in_valid && in_ready`. The front end ignores the input bus while busy. Continue through every intervening split. After the final physical slice, accept two further transactions. Their events are forced to zero.
3. On `out_valid`, `gauge_delta` accounts for signs of arriving hits at t. `boundary_delta` reports the correction from terminations at t−2. `correction` is the cumulative XOR including both. Send `promote` to the upper layers on that same output transaction. Advance their clock even during the first two empty promotions. After the last output, `done` stays high until reset.

When result slots are reused, consume **the two deltas** in the frame bank. The front end's cumulative XOR is useful for fixed labels. The external bank supplies the initial frame on slot reuse and adds upper-layer corrections.

## Timing and locality

The three planes A, B and C hold hits at t−2, t−1 and t. A load edge shifts B and C and samples the next slice. One edge freezes neighbor counts at the thresholds two and three. On unit edges, try neighbors with a unique option first, then those with two, then the rest. On double edges, use a shared physical neighbor to reach a second site. Every color is a set of disjoint links. All its matches fire in parallel on a single enabled microclock. Only the oldest slice expires.

| Sector | Unit colors | Two-step colors | Clocks per input |
|---|---:|---:|---:|
| Z | 11 | 31 | 67 |
| X | 8 | 28 | 55 |

The count includes load, count, three unit passes, one double pass and one retirement edge. This makes the clock budget explicit. At a hypothetical 1 µs per incoming slice, Z would need at least 67 MHz for this part alone, with no stalls. There is no placement, routing or clock-frequency result.

A removed unit pair can relay an exit hint through its partner to a surviving neighbor. The circuit remembers which endpoints should relay, then sends all the hints during retirement. This delay works because hints do not change pair selection and removed hits cannot reappear within a tick. A direct two-step hint goes straight to the younger partner. Multiple hints accumulate as separate flags. The smallest active label has priority, including label zero. The absence of a hint has its own representation.

The compiler checks disjointness and offsets before generating code. Occupancy moves over links of at most two physical graph hops. A neighbor count uses unit links only. The clock, configuration, and final sign reductions are shared. Resources for label planes depend on the number of distinct boundary masks in a compiled run. This is a finite implementation. The operation count per slice by itself does not establish scalable control distribution.

## Verification

The testbench drives the compiled circuit in Icarus. It inserts stalls and invalid input cycles and changes the input bus while the decoder is busy. At each retirement it compares the two deltas, cumulative correction, and promotion vector with the Python `Front` on the same shot. Before synthesis it also checks the entire surviving detector and hint state. There is no intermediate reset.

Each saved run includes eight circuit-noise shots with p = 0.001 and idle rate p/10, plus five stress patterns. The latter activate every detector, a repeating spacetime pattern, and independent synthetic hits at 4%, 16% and 50%. These stress patterns exercise competing paths, hints and promotion. These comparisons measure implementation agreement. Logical accuracy requires separate scored shots.

Icarus matched the software reference on **4,693 slice retirements**. This includes zero-gap Z-to-Z, X-to-X and X-to-Z tests at d = 5, the d = 7 live prefix and a five-operation d = 5 run using four cyclic result slots. The latter checks the front end's deltas as result slots wrap. The separate external bank must perform the slot initialization.

| AB, BC, AB at one pitch | RTL retirements | Mapped retirements | Six-input LUTs | Flip-flops | Longest LUT path |
|---|---:|---:|---:|---:|---:|
| d = 5, Z inputs | 728 | 112 | 15,352 | 2,998 | 19 |
| d = 7, Z inputs | 962 | 148 | 25,995 | 5,257 | 22 |

These are generic Yosys 0.72 and ABC mappings of the fixed-label Z front including its schedule. The mapped Verilog agrees at every external output on the first physical stream and the 50% synthetic stream. The first synthesis attempt with automatic ROM inference produced unknown values on the first transaction in the d = 5 gate-level simulation. The checked flow uses `proc -norom` before synthesis to preserve the combinational schedule decoder. No initialization values were forced by the testbench. The measured paths are logic depths. Actual clock frequency and interconnect cost remain open.

To reproduce the [saved runs](walk-surgery-rtl.json), use Icarus and either Yosys or yowasp-yosys with ABC. Each command emits one object in the order of the JSON array.

```sh
python -m php.walk_surgery_rtl --carry -d 5 --synth
python -m php.walk_surgery_rtl --carry -d 7 --synth
python -m php.walk_surgery_rtl --carry --gap 0 --trial ZZ
python -m php.walk_surgery_rtl --carry --gap 0 --trial XX
python -m php.walk_surgery_rtl --carry --gap 0 --trial XZ
python -m php.walk_surgery_rtl --registers
python -m php.walk_surgery_rtl -d 7 --trial live
```
