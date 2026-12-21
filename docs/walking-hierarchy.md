# A decoder that moves with the patch

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

**Theory update.** There is now a [computer-assisted threshold argument](walking-threshold.md) for this ten-update closed memory, including [local Clifford flow identities](walking-memory-locality.md). The [factory analysis](walking-fault-tolerance.md) explains the extra conditions needed at surgery.

The [factory study](walking-machine.md) describes how a pending charge moves through a CNOT and how the projected grids differ from the memory below.

[RTL generator](../php/walk_hierarchy_rtl.py) · [Clocked tests](walk-hierarchy-rtl.json) · [Physical link costs](walking-slide.md) · [Paired circuit trials](walk-hierarchy-trials.json)

**The distance-nine circuit accepts a new plane of detector bits every 69 clocks, even while a defect from an earlier plane is still moving.** The local update schedule repeats independently of the data. A closed memory can take dozens more updates to finish after its last measurement. Both statements describe the same decoder.

This is one Z-check sector of a walking memory with a destructive Z readout. The input is the stream of detection events and the output is a running correction to one logical sign. The [all-RTL 15-to-1 processor](walking-service.md) uses its shared decoder. The [surgery and factory extension](walking-hierarchy-factory.md) connects a software version of the hierarchy to the RTL controller.

## Variable work per input row

The [factory service study](walking-service.md) shows variable amounts of hardware work per input row. The previous RTL starts from hits whose decision window is closing. It fetches candidates, follows reciprocal links, votes on partners and sometimes evaluates a whole small group. One engine visits the vertices in sequence. It can skip most phases for an easy row. That is why the same distance-seven job has a mean of 199.27 clocks per row and a peak of 2,056. The decision horizon in the decoder's own time is fixed at seven later comparisons. The variable cost comes from implementing that rule on shared hardware.

The input FIFO absorbs periods when service falls behind. Its 64 slots hold 38,144 bits across the entire job interface. It lives beside the shared engine. The physical qubits move and the graph coordinates follow them, while these stored rows stay put.

## A different schedule

[Selub, Bhardwaj and Lake §6.8](https://arxiv.org/pdf/2609.11457v2#page=76) used full-resolution layers for their numerical memory benchmark. Our [reproduction](walking-lake.md) and our earlier [moving ZZ stack](walking-carry.md) also used full-resolution arrays. The spatial hierarchy in [§7.2](https://arxiv.org/pdf/2609.11457v2#page=83) gives a parent a larger area and a slower clock. This experiment combines that organization with the numerical movement rule and our walking filter. It is an adaptation. The paper's proof does not cover these parameter choices, rotated circuit noise, or moving layout.

A hit is an unexpected change in a check. One physical fault can leave two hits separated in space, in time, or both. To correct the logical sign the decoder has to decide which endpoints meet and which end on the physical boundaries. In this memory's coordinate convention an odd number of exits through the logical right boundary changes the answer. That boundary is on the physical left because the [circuit adapter](../php/walk_bridge.py) reflects x.

* The [filter](../php/walk_hierarchy_front.py) keeps two old slices alongside each new input. A fixed sequence of groups of disjoint links tries one- and two-edge cancellations, using the actual walking geometry. A hit about to expire may also leave at a boundary. We keep the earlier two-step boundary evidence and test two choices for unmarked hits. The connected circuit sends only the first column directly out on each side. A survivor enters level 0.
* A site holds a defect and three directional messages with ages. Growth spreads messages. Local votes erase unsupported messages. A defect can follow a neighboring message one step, with younger signals winning ties between axes and x winning equal ages. Arrivals combine by XOR. Each firing has one growth and movement pass plus two movement and erasure passes. Every tenth local update also pushes the two half-patches apart by one column. This algorithmic push is separate from moving the entire patch through the lab.
* A timed level promotes a surviving defect after ten of its own updates. The promotion spends two child firings in transit. A parent receives up to four children in a 2 × 2 block. A single inbox bit accumulates their parity even between parent firings. A pair can therefore cancel before either starts moving on the parent grid. Odd parity creates an ordinary fresh defect. A lone defect on the final two-column grid has no timer. The next outward push takes it to an exit.
* The transport step advances **every** persistent field by one lab column on **every** comparison, including a parent's state on a clock when it does no arithmetic. It moves local history, pending promotions and the inbox along with the defects. No earlier report needs to be fetched from where the qubits used to be. Pairings already removed by the filter are final. The hierarchy only receives surviving parity.

At distance nine the successive grids are 8 × 5, 4 × 3 and 2 × 2. They update every 1, 2 and 4 comparisons. Distance seventeen adds a scale and a period of 8. The [software](../php/walk_hierarchy.py) groups from the central cut outward, keeping partial blocks at the edges. The [RTL generator](../php/walk_hierarchy_rtl.py) uses aligned widths where d − 1 is a power of two.

A synthetic hit enters at tick 4, appears on level 0 at 6, on level 1 at 18 and on level 2 at 44. At 45 the level 2 update clock skips a tick, yet its state moves with the patch. At 84 the outward push removes the charge. The filter continues accepting input throughout.

## How much work and wiring?

There are two hardware experiments. Their clock counts should be kept separate.

| Circuit | What is exercised | Cost |
|---|---|---|
| Connected decoder (`build/walk-hierarchy9.sv`) | Local inputs through filter, timers, messages, parent deliveries, running parity and physical one-column shifts on a ring of length 20 | 64 clocks in the filter and 5 more for all upper levels together, including a parallel shift |
| [Serial transport](walking-slide.md) | Exact lab placement on 10 tracks of circumference 140, carrying software-computed state | One load and six shifts with four wires per outgoing link |

The connected design uses compressed rows, separate tracks for each scale, and a shared schedule. The upper clocks are intake with outward drift, an ordinary pass, two extra passes and translation. The filter translates its own history on its retirement edge. In the [Icarus run](walk-hierarchy-rtl.json), all 2,180 comparisons came back on the same clock. Every stored hit, boundary hint, message, defect, promotion register, inbox and cumulative cut agreed with the software at the comparison boundary. This includes dense synthetic inputs, a physical string replay and seven noisy 140-round walking memories. The first five consecutive noisy records decoded correctly. Two more were selected for reaching the deadline, with one wrong sign and one correct. The larger accuracy study below uses software.

The **useful persistent payload** is 22 bits per fine site, 19 per intermediate site and 5 per last-level site. At d = 9 this totals 40 × 22 + 12 × 19 + 4 × 5 = **1,128 bits** plus the cut and control. On a fine site, four bits hold the two detector histories and their boundary hints, sixteen encode the four ages including absence, and two hold outgoing promotions. The [transport test](walking-slide.md) shows the additional cost of padding and covering empty physical positions. Transport volume scales with the area. All independent links operate concurrently.

Yosys 0.72 with six-input LUT mapping estimated **48,421 LUTs and 4,904 flip-flops** for the connected single-sector prototype, including control, spare positions and transient arithmetic. The single cell with timer ten alone maps to 166 LUTs. This is a substantial cost for a small sector. At a one-microsecond comparison interval 69 clocks require 69 MHz. We have no placed or routed timing result. The current circuit uses a mask ROM, some long same-level taps and a parity reduction. It budgets a child-to-parent delay but stores its transit bits at the child until delivery. It does not implement bounded-speed routes for every tap or a local readout network. The [bounded-density layout in §7.5](https://arxiv.org/pdf/2609.11457v2#page=91) motivates a further implementation with relays along the coarser streets. Those relays will also need to move.

## When is the answer ready?

In the [paired trials](walk-hierarchy-trials.json), the distance-nine single-sector memory ran 140 rounds at gate rate 0.001, with occupied idles at 0.0001 per layer, then a perfect closing comparison. The decoder got no more hits. In the version with ten-update timers and direct exits one column deep, the following counts include promotions and pending inboxes. A lingering message alone cannot create another defect.

| Extra updates since the last input | Records still containing unresolved defects out of 8,192 |
|---:|---:|
| 0 | 2,840 |
| 1 | 898 |
| 2 | 179 |
| 22 | 52 |
| 24 | 21 |
| 64 | 0 |

An early finish and the longest wait have the same clock schedule up to closure. The hardware can continue clocking zeros to a predetermined deadline, with no global emptiness test.

For this **closed** experiment the deadline follows directly from the schedule. Let L be the last input tick. Start at L + 2 for the last possible delivery out of the filter. For each timed level of stride s, add 10s for expiry and 2s for travel, then round up to a multiple of 2s. The surviving charge after a collision is at most as young as the youngest input. It cannot gain more lifetime than this calculation allows. At the top take the next outward push strictly after that tick. There are only two columns, so this push empties the level. With top stride S the overall delay is at most 2 + 13(S − 1) + 10S, linear in d. The [deadline function](../php/walk_hierarchy.py) uses the exact phase.

Here L = 140. The last possible deliveries are at ticks 142, 154 and 180. The top pushes at 4 modulo 40, giving 204. All 21 longest records attain that bound. In record 725, the last exit at tick 204 changes the sign from 0 to 1, which is correct. Record 46 clears just as late with a wrong answer. These 64 ticks measure a configured sequence of input periods, not 64 additional logic clocks. An implementation that clocks the closed decoder faster after readout could run 64 × 69 clocks without waiting for more quantum measurements.

The live machine must instead keep ingesting data. It needs a rule for the last correction that can affect a particular surgery result. Waiting for the entire decoder to become empty could block an unrelated logical instruction indefinitely. A delayed instruction also needs noisy protected waits. Nothing here measures the backpressure of a hierarchical factory.

## A timer choice that fails at large distance

[Stationary controls, phase sweeps and relation to the paper](walking-timer-origin.md)

[Physical injections and phase scan](walk-hierarchy-phase.json) · [Probe code](../php/walk_hierarchy_probe.py) · [Four-update trial control](walk-hierarchy-four.json)

Inject an X on each of the outer two occupied idles at both ends of the top data row after round four. The true sign is 1. The two surviving endpoints are each two steps from their own boundary. With the one-column exit policy they both enter level 0 at tick 6.

With **four-update timers**, an isolated defect arriving on local tick 6 promotes on tick 10. Travel adds two more ticks, so its parent sees it on local tick 6 again. Each level pushes outward at local phase 1 modulo 10. The defect can miss that push on every scale. Opposite endpoints eventually see each other on a tiny grid and cancel, giving the wrong sign. This is a concrete failure of a hierarchical rule with unbounded reach.

With ten updates each isolated survivor has at least one outward push before or at expiry. The following counts sweep all even starting phases of the two-endpoint input. The four physical idle injections were also checked directly at the original time in Stim at distances 9, 17 and 33. Larger cases use just the identified endpoint pattern and the upper update equations.

| Distance | Even phases | Wrong with four updates | Wrong with ten |
|---:|---:|---:|---:|
| 9 | 20 | 16 | 20 |
| 17 | 40 | 16 | 16 |
| 33 | 80 | 24 | 0 |
| 65 | 160 | 36 | 0 |
| 129 | 320 | 52 | 0 |
| 257 | 640 | 76 | 0 |
| 513 | 1,280 | 112 | 0 |

The distance-nine failure persists. All five [earlier interior string examples](walking-service.md#what-scales-with-distance) now clear correctly across their even phases. On the distance-nine interior string the old two-column exit policy threw away one endpoint too soon. The one-column variant keeps both. It helps that example and leaves more defects for higher levels.

## Accuracy on the moving circuit

Each row uses 8,192 independent one-sector walking laps. The two exit policies see the same circuit records. The label gives the depth of unconditional exits for unmarked hits in the bottom filter. Both use the same hierarchy and ten-update timers. The last column counts records where the untimed level actually consumed a nonzero input with the one-column policy.

| d | Rounds | Wrong, two columns | Wrong, one column | Reached top, one column |
|---:|---:|---:|---:|---:|
| 7 | 112 | 105 | 93 | 103 |
| 9 | 140 | 128 | 97 | 141 |
| 13 | 196 | 35 | 38 | 59 |
| 17 | 252 | 10 | 20 | 13 |

All trials completed. At rate 0.0001 both policies recorded zero errors in 8,192 laps per distance. A separate d-round stress test at rate 0.002 gave 34, 40, 21, 18, 15 and 22 wrong signs for the one-column rule at d = 7, 9, 13, 17, 25 and 33. The trend is mixed. Neither a threshold nor a growing minimum failure weight follows from these numbers. The timer example is one reason to keep testing aligned faults alongside random noise.

## Reproduce

Use the walking Python environment, Icarus Verilog and vvp. The last command optionally uses Yosys.

~~~sh
python -m php.walk_hierarchy_trials
python -m php.walk_hierarchy_trials --timer 4 --save docs/walk-hierarchy-four.json
python -m php.walk_hierarchy_probe
python -m php.walk_hierarchy_rtl --out build/walk-hierarchy9.sv --check > docs/walk-hierarchy-rtl.json
python -m unittest tests.test_walk_hierarchy tests.test_walk_hierarchy_front tests.test_walk_lake_cell tests.test_walk_slide tests.test_walk_bottom tests.test_walk_stack_rtl tests.test_walk_lake
yosys -p 'read_verilog -sv build/walk-hierarchy9.sv; synth -noabc -top walk_hierarchy; abc -lut 6; clean; check -assert; stat'
~~~
