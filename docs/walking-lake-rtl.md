# The programmable two-ring RTL

These timing examples describe an earlier configuration. See the [current
recordings](gallery.md#three-x-faults) for the forward-only port.
The [fixed Y B processor](walking-lake-pipeline.md#fixed-y-processor-in-rtl)
implements direct D4 delivery, repeated cultivation and a local H on D2.

The [six-row processor](walking-lake-turnout.md) adds two short loops, two independently clocked exits and physical decoder banks to the continuous circuit. The [fixed-bridge processor](walking-lake-strips.md) uses the same serial program with independent strip clocks. The common lap, physical layout and timing examples below describe the earlier continuous configuration.

[System](../rtl/walk_lake_system.sv) · [Co-simulator](../php/walk_lake_rtl.py) · [69 runs](walk-lake-rtl.json) · [Bell handoff](gallery.md#three-x-faults) at 203,235 with W5 selected in **Live layers**

The serial program and the local measurement inputs now drive the revised Lake machine in Icarus Verilog. One load covers the entire [CCZ](walking-lake-sequence.md). On its first request boundary the decoder still holds a D1 charge and three messages. A D2 detection arrives at the cut. At tick 280896 the next data packet retires both corrections. A separate regression issues an immediate SWAP there and checks that the correction changes from 130 to 68.

The [spatial implementation](walking-lake-spatial.md) runs the same jobs with 56 parallel lanes, pitch transfers and an input FIFO. Use `--spatial` in place of `--rtl` on the program runners. The timings below describe the original shared engine.

## Device boundary

| Device component | Responsibility |
|---|---|
| [Program](../rtl/walk_lake_program.sv) | Validate the complete sequence, store up to 16 requests, evaluate predicates on old locals, issue the bound routes and advance through retry, FIX and tail. |
| [Layers](../rtl/walk_lake_layers.sv) | Merge the installed factory and computer schedules, drive preparations, contacts and reads, then pick out the settled sign columns. |
| [System](../rtl/walk_lake_system.sv) | Time the source runway, guard intervals, turn alignment and single terminal probe. Wait for the local raw meters. Inhibit release on failed load, receiver timeout or exhaustion. |
| [Physical emitter](../rtl/walk_lake_emitter.sv) | Track moving patch lifetimes and contacts at acquisition, issue the six physical gate layers per comparison, and acknowledge the completed interval. |
| [Decoder](../rtl/walk_lake_decoder.sv) | Maintain state for 28 slots in two CSS sectors. Derive the delayed contact and wall geometry from the issued operations. Accumulate entry, exit and chart-change signs locally. |
| [Fine](../rtl/walk_lake_fine.sv) and [upper planes](../rtl/walk_lake_upper.sv) | Execute the live isolated-charge rule, promotions, timed drift and three simultaneous motion passes per plane. |
| [Frames](../rtl/walk_lake_frames.sv) | Propagate the measured signs, T selectors, corrected CHECK and Bell decision, both data frames and prefetched factory state across blocks and requests. |

The host resets once and holds `load` high while presenting complete `pack_sequence` bytes MSB first on `din`. One low edge ends the load. The outer CRC32 covers the request count, ordering and contents. Each original parity-phase request has two CRC8 checks. Each shorter request has one, including `TakeT`. All formats undergo structural validation and the loader checks that any referenced measurement bit has a prior write. A single request uses the same five-byte sequence envelope. The host supplies no branch decisions or new command bytes during execution.

For normal streaming, set `row_count=1`. A `row_valid && row_ready` edge captures a local comparison row. Bit `((2*slot+s)*d+u-1)*h+v` addresses sector `s`, column `u` and compressed row `v`, with `h=(d+1)/2`. Slots run F0–F6, W0–W6, D0–D6, V0–V6. In the seven-panel configuration each column names a physical station. With `WALK_LAKE_TURNOUT`, columns name virtual stations and the decoder routes each queued row to the current physical banks at dispatch. Program operands and output signs still use the moving slot names. The wide row is an internal parallel interface. The bench may compress a run of known zero rows when the hardware reports all fields empty. A skip with live charges, messages or incoming detections faults the machine.

A `layer_start` pulse presents `kind`, `count` and the simultaneous operations. Kind 0 prepares, 1 joins, 2 reads. Low operation first, each 12-bit word has a five-bit first endpoint, five-bit second endpoint and two-bit basis in ZXTY order. On a read, bit 5 takes the place of the unused second endpoint's low bit and requests a Z+ replacement. These same operations feed the geometry registers. On a launch, `source_ready` requests the two source-local correction signs. `meter_ready` requests one raw T bit on blocks 2, 4, …, 30, four raw CHECK bits after WAIT_OUT or one raw ZZ bit during FIX. The dock chooses the suffix after the common prefix. No new issue or program input is needed. Unmeasured blocks retire automatically.

[Basis changes and terminal readout](walking-lake-hadamard.md) reuse the meter input. H4 latches one bit at the end of each join or read, then updates both frames. The terminal packet consumes four bits at layer close and one at retirement. On release with `read_valid` high, use `read_bits`. A successful quantum output instead carries `outframe`. The terminal word is part of the protected command vote.

[Mid-circuit feedback](walking-lake-auto-t.md) uses the same raw shift register. Block 43 (TAKE) latches three data meters, discards the old D4 result and keeps the ZZ and X teleportation bits. Block 44 reads an old lifetime and prepares a new one. At retirement the frame unit corrects the old result and writes one of four persistent bits. Block 45 conditionally updates the known Pauli using classical clocks alone. Later basis selectors and predicates use the committed values. The four bits survive factory retries and are distinct from request-local registers.

The [offline compiler](../php/walk_lake_rom.py) installs one 1024 × 136-bit ROM shared by all jobs. It uses the signed logical flows and layer lists for the fixed factory, all 30 linear routes, walking memory, both dock continuations, H4, a terminal row with programmable read bases, TAKE, a parameterized read-and-replace template and the helper and direct parity continuations. The ROM contains no sampled outcomes, shot-specific geometry history or decoder decisions. The output is a surgery schedule at the physical layer boundary. The simulation still uses Python and Stim for the underlying walking Clifford rounds, folded detector inputs, source-local checked matching, raw meter sampling and quantum scoring. CHECK sampling uses the existing corrected-outcome ordering and undoes the frame to provide a raw four-bit input.

## When a seam opens

The host selects a program, including routes and predicates. No packet carries an absolute tick, a lap offset or a pulse width. Block issue selects an installed schedule. The [sequencer](../rtl/walk_lake_layers.sv) emits a layer of operations on **moving** addresses. Up to eight operations in one layer share a kind and timing. A local counter in each control copy advances on accepted comparison rows. Decoder service clocks and waits for a meter do not advance that counter.

The current three-plane RTL uses $H=328$ rounds and a lap $L=7(2d+2)$. A join issued at comparison $J$ loads $2H$ into `remaining`. It is active while `remaining > H`. The row with `remaining == H+1` closes the connection at $J+H$. Survivors walk apart for the following $H$ rounds. The controller waits for the decoder to finish the interval before it can advance. The next layer can start at $J+2H$. The block as a whole pads to a lap boundary. The guard and active window can both cross that boundary. A CSS preparation takes $H$ and a source launch adds a runway of $H$.

In the [raw direct replay](gallery.md#direct-injection) at 3,008 in **Lab**, open **Serial input** on P3 to jump to these edges. At $d=7$, $L=112$. Offsets are zero-based.

| Layer | Join tick / offset | Split tick / offset | Guard ends / offset |
|---|---:|---:|---:|
| ZZ on D2 and D3 | 2,352 / 0 | 2,680 / 104 | 3,008 / 96 |
| ZZ on D3 and D4 | 3,008 / 96 | 3,336 / 88 | 3,664 / 80 |

The gate array covers the moving seam throughout those rounds. The ROM fixes the permitted pairs and bases. Native pulse placement belongs to the apparatus. For example, simultaneous disjoint contacts in NARROW share the same edges. Adding a new concurrent pattern still requires a legal installed layer and a check of its sign flow.

### What follows the patch

On entry, the [spatial decoder](../rtl/walk_lake_spatial.sv) sets `first` and `second` at the two endpoints, with `vertical` giving their relative direction. These bits shift one position east with the decoder banks at each pitch crossing. They identify the pair through the entire guard. The [lanes](../rtl/walk_lake_lane.sv) use the comparison timestamp minus the layer start to compute different contact windows on each decoder level. The controller closes the layer when the interval has ended and queued work, lane updates and shifts have completed. Other live charges can survive into the next layer.

The [physical receiver](walking-lake-seam-control.md) advances on acquisition, ahead of any decoder queues. Two bits per panel select eastward ZZ or transverse XX. These shift to the east at each pitch boundary and clear immediately after the final joined extraction, even if the split is in the middle of a pitch. The [gate grid](../rtl/walk_lake_gate_grid.sv) selects a rectangle template for each panel and translates all six layers into fixed lab addresses. A separate counter at the physical receiver acknowledges completion after the guard. The protected system checks that acknowledgement before closing a layer, issuing the next one or releasing a result. The [channel](../php/walk_lake_channel.py) simulates quantum evolution in software.

The [device top](../rtl/walk_lake_device.sv) connects the physical receiver, moving gate array, [station ROM](walking-lake-station-gates.md), pin queues and measurement samples to this controller. The [gate audit](walking-lake-emission.md) follows two direct jobs from serial load through the last moving comparison.

## Stationary Y measurement

The [direct program](walking-lake-parity.md#destructive-y-read-without-a-helper) uses block 46 route 1. Block 44 also accepts a standalone Y read at D0. The first $H$ rounds of a Y read end at $E$. The controller keeps the last expansion pending for both CSS sectors. It requests the checked sign over `source_ready` and `source_valid` with `kind=2`. The late contraction uses the physical panel addresses of $E$. The [input adapter](../rtl/walk_lake_reader_input.sv) sits before the protected controller's pin port. A [FIFO](../rtl/walk_lake_reader_fifo.sv) at each of the 28 panels stores both halves of every incoming row, including zeros, while the reader is busy. The returned check mask XORs into the low half of just the oldest row. The controller then sees each row in its original order. Its two-row decoder queue is separate. All these paths are local to the machine.

At $d=7$ the reference co-simulation’s 32 entries occupy 114,688 pin bits plus 1,792 face bits and shared control. The queue and the station matcher are outside the triplicated control copies. The matcher runs in software. The [protected bench](../tests/walk_lake_reader_guard.svh) tests the actual intake and FIFO with a programmable return delay at the pin interface. The optional raw-report reducer is a separate interface. The [bounded configuration](walking-lake-buffer-bound.md) charges all three stationary decodes. Both it and the [integrated device](walking-lake-emission.md) use 64 rows at this distance. Station matching remains a software model with a parallel circuit budget. The stationary gates themselves are emitted by RTL.

## Decoder organization

This implementation shares one pair of tiles across the tape. The state stays in slot and sector banks. A pending-row mask selects each occupied or newly hit sector once. For a contact, the scheduler always takes both endpoints together and only writes after their simultaneous update. Distinct work items have no links to each other on any live plane. The slot guard exceeds all delayed changes, so the pair remains available through the last delayed split. No queue of historical geometries or old syndrome rows is needed inside this engine.

The fine plane scans occupied endpoints in the pair to implement the bounded stencil exactly. It computes readiness from the frozen snapshot, chooses by distance and signed offsets, and combines simultaneous arrivals by parity and youngest age. Empty and singleton passes can complete immediately. There is no separate prefilter. All three upper planes preserve full spatial resolution and retain departing signals. Their timers are 12, 36 and 108, following seven fine ticks. The 328-round guard covers the final receiver delay of 163 and its doubled opening delay. This build covers odd distances 7 through 17. Larger distances need more planes and a new calendar.

The [bench](../tests/walk_lake_cosim.sv) records each nonempty slot-sector word after each pass. For an identity shortcut it repeats the unchanged word for the omitted passes. [SnapshotCheck](../php/walk_lake_rtl.py) compares every charge, directional message and age to the reference, including missing or extra words. It also checks the live signs, chart changes, signed packets, issued gates, local writes, feedback, final frames and release status. The viewer uses the reference event annotations for paths between these verified states. The [archive](walk-lake-traces.json) preserves eight isolated decoder examples as software data.

## Results and limits

All 69 distance-seven jobs matched their reference outcomes and all 2,656,089 nonempty slot-sector snapshots matched. They cover 21,958,021 physical comparisons, 578,220 input detections and 2,991 issued blocks. The 62 signed parities all released with zero residual, as did the two inverse retry runs. The latter produced known frames 448 and 0 for the two dock coins.

| Job | Corrected CHECK values | Highest plane reached | Peak clocks for one row | Residual |
|---|---|---|---:|---:|
| Direct | 0 | L1 | 220 | 0 |
| Retry | 3, 0 | L1 | 218 | 0 |
| Three extra X faults on W5 | 0 | L3 | 220 | 0 |
| Bell stress window | 0 | L3 | 501 | 32 |
| Seven-request CCZ | 0, 3, 0, 0, 0, 0, 0, 0 | L1 | 127 | 0 |

The stress shot really does release an incorrect result. Its recorded zero fidelity and the deep W5 trajectory are useful independent checks. These selected shots give no rate estimate. The [system tests](../tests/test_walk_lake_system.py) also check a saved local bit across a second T measurement, exhaustion during a sequence, an unmatched D0 input that reaches an open receiver, and single-fault runs at distances 9 and 17.

In the [report](walk-lake-rtl.json), `levels` is a bit mask with Fine at bit zero. `snapshots` counts words by level. `outframe` includes the known byproduct and can be nonzero on a correct run. `cycles` includes reset, serial load and controller overhead, adding back one clock for each elided empty comparison. `peak_row_cycles` runs from row acceptance through the last decoder write. It excludes local input stalls and surrounding layer control.

At 100 clocks per comparison the [shared-engine replay](walk-lake-queue.json) found one late geometry boundary and a peak of 33 waiting rows under uninterrupted arrivals. The [spatial RTL](walking-lake-spatial.md) meets all the recorded deadlines with two waiting slots, both unused at that cadence. These are cycle counts. The [protected build](walking-lake-protected.md) adds physical detector inputs and resident controller voting after loading. The source appliance, physical implementation and timing closure remain open.

## Reproduce

Install [the walking dependencies](../requirements-walk.txt) and Icarus Verilog. Run from the project root.

```sh
mkdir -p build
python -m php.walk_lake_rtl_check --jobs 4
python -m php.walk_lake_rtl_check ccz busy burst
python -m php.walk_lake_sequence --rtl --output build/ccz.lake
python -m php.walk_lake_pair --continuous build/ccz.lake --rtl --strike-at 1
python -m php.walk_lake_view
```

The sequence demonstration adds two deliberate memory faults. The generic binary runner only adds the requested seed strike. Use `--write` on the complete checker to refresh the summary. Stim sampling can vary across platforms. The co-simulator builds a private copy of the layer memory. Run `python -m php.walk_lake_rom` to generate `build/walk_lake_layers.hex` for `walk_lake_system`. The [integrated device](walking-lake-emission.md) defaults to `walk_lake_layers.hex` and `walk_lake_station.hex` in its working directory.
