# From a serial instruction to physical gates

These timing examples describe an earlier configuration. See the [current
recordings](gallery.md#factory-retry) for the forward-only port.

In **Lab**, open **Physical gates**. Inspect the resets in the [direct injection](gallery.md#direct-injection) at 4,008, layer 0, or pause the [factory retry](gallery.md#factory-retry) at 401,512, layer 2. See the [local controller](walking-lake-rtl.md) and [recorded buses](walk-lake-gates.json).

The [device](../rtl/walk_lake_device.sv) accepts the same serial jobs as before. The host supplies `load` and `din` after reset. The pin panels, local measurement reducers and station solver drive the other inputs. There is no program line per seam, per physical gate or per time within a lap. The compiler selects the installed operations. The resident controller selects a conditional route using the four local bits, launches each permitted layer and waits for the physical and classical acknowledgements.

## What moves and what stays behind

The [physical receiver](walking-lake-seam-control.md) uses three independent command rails. The active endpoints keep a direction and a local phase, and hand the seam to the next physical panel each pitch. A joint launched at $J$ uses bridge resets on row $J$ and bridge measurements on row $J+H-1$. The last gate of this row makes the split at $J+H$. Other patches continue memory rounds. The receiver acknowledges the completed guard at $J+2H$. A missing acknowledgement, a bad trajectory or a gate conflict inhibits the operation. Simultaneous disjoint joins have independent masks.

The [moving array](../rtl/walk_lake_gate_grid.sv) expands a live mask and the per-panel operations into six ordered layers. A [stationary overlay](walking-lake-station-gates.md) adds the complete T, Y+ or destructive Y schedule at its fixed lab coordinates. A site has a five-bit opcode. Its local address determines the wire and each two-qubit instruction includes the direction to the other operand. At distance seven this is 28 panels × 128 sites × 6 layers × 5 bits. These 107,520 bits describe parallel internal choices. They are never sent through the program port.

Read `gates` when `gate_valid` is asserted. The plan is visible **before** any reports are presented. The local sequencer executes the six slices once and presents `in_pins` on `in_valid && in_ready`. Only this acquisition advances the physical receiver. An idle classical clock neither reissues the plan nor advances the tape. A source or MY wait can stop the decoder clock while the physical input continues. The controller derives the comparison and correction addresses from the earlier timestamp of the dequeued row. The separate terminal probe has `probe=1` and `gate_valid=0`.

The physical receiver can finish a layer before the decoder. At that edge `seam_ready` blocks new writes to the [input FIFO](../rtl/walk_lake_reader_input.sv), even when a pop frees space. The decoder can still accept the delayed station result and drain the remaining rows. Once the queue is empty the controller admits the next row directly. The [device test](../tests/walk_lake_device_tb.sv) overdrives the receiver to fill all 64 entries. Use the [service bound](walking-lake-buffer-bound.md) to avoid an unmodelled physical pause during normal operation.

The time to launch the next plan matters, too. In the clean MX followed by WHEN in that test, reports 640 through 655 arrive 100 clocks apart. After report 655, six clocks elapse before `gate_valid` for row 656. At an assumed 100 MHz this leaves 940 ns of a 1 µs period for all six slices and report delivery. The test measures the control interval using the descriptor build. Other programs and a routed implementation need their own timing checks.

## Replacing a consumed patch

For a read with a requested Z+ successor, bit 5 of the 12-bit read operation enables a birth. It was spare in a one-endpoint command. A caller requesting an X, Y+ or T replacement keeps that preparation. Terminal reads and discarded helpers create no unused patches. The helper version of parity restarts D3 immediately. Its D4 read is MZ and the helper is still using V4.

1. At the end of the last walk, $E$, capture the X sample. An X/X pair can use its replacement patches on row $E$. For X/Y, D4 stays in place while the adjoint reader occupies both its site and the path D3 would take. Reserve exactly $P=2d+2$ rows. The Y sample is available and both new patches start at $E+P$. These are different physical acquisitions into one [raw register](../rtl/walk_lake_samples.sv). It retains the reports until the meter consumer is ready.
2. Retain both old CSS histories. For each fresh D patch, use its free neighboring **classical** V bank from the new birth. It tracks the fresh preparation wall and has its own timestamp, charges, ages, messages and signs. The V quantum track stays empty. Old measurement masks only address the old histories.
3. After a full $H$ on the new patch, consume the old signs once, clear the reader correction and copy the whole fresh bank back into D. Discard the temporary bank. A pending comparison at the join between these intervals still belongs to the new lifetime. Tests put faults directly after birth and before the copy, as well as on the old read face. In particular a fresh Y fault can flip **both** the raw final measurement and its correction while leaving the old measurement bit unchanged.
4. Store the program result and run WHEN at the same moving tick. A nonterminal WHEN takes two classical clocks. The known Pauli changes at issue even for the last instruction. Any final decoder correction arrives separately with the diagnostic result.

For [seed 29](walking-lake-parity.md#direct-program-and-local-control) the old X sample is at 3,992, the Y result and first new resets at 4,008, the bank handover at 4,336 and the store plus Z decision at 4,368. The X/X branch starts fresh at 3,992 and hands back at 4,320. Both paths use 39 laps, including 12 for raw delivery. The accounting retains the full preparation guard and the alignment to a program boundary. The extra reset instruction and walking interval for WHEN are gone.

The sample at $E$ is acquired with the reports of row $E-1$. The corresponding Y acquisition is on row $E+P-1$. In the [co-simulator](../tests/walk_lake_cosim.sv), the two raw results travel in the same input packet. The bench presents each bit to the RTL only on its own acquisition edge, inverts it on every other edge and splits long runs of quiet comparisons around both reads. The three [capture replicas](walking-lake-protected.md#protecting-raw-measurements) keep separate counts of accepted rows.

## What was checked

The [integrated device replay](../tests/test_walk_lake_device_replay.py)
sends a noisy raw T program to `walk_lake_device`. Before RTL execution,
an independent Python run with bounded station matching generates the
local instrument inputs and expected results. All three runs use 4,368
uncompressed gate plans and 657 diagnostic rows.

| Seed | Branch | Gate comparison | What the run exercises |
|---:|---|---|---|
| 29 | X/Y | All 93,929,472 site words | The X report arrives one pitch before Y. The two Z+ births share the first free row. |
| 2 | X/X | Plan descriptors | Both raw bits arrive together. The reader stays idle. |
| 3 | X/Y | Plan descriptors | Two flipped reader reports produce a nonzero station correction. A walking fault queues behind the late reader face. |

The [bench](../tests/walk_lake_device_replay.sv) checks that a held gate
plan remains stable. Each raw bit is correct only on its own acquisition
edge. The bench withholds T and MY returns for 40 and 56 accepted rows
respectively. It checks decoder row order, comparison bits, the basis
choice, both frame lanes and local register contents at retirement, then
the final released frame. The input rate stresses backpressure and gives
no clock-frequency estimate.

The following [emission audit](../php/walk_lake_emission.py) uses the accelerated [controller bench](../tests/walk_lake_cosim.sv). That bench instantiates the system, intake, sample storage and physical receiver separately. It can skip quiet comparisons. The long factory job uses this bench.

| Protected run | Moving rounds | Distinct lab plans | Joins | T / Y+ / MY instrument rounds |
|---|---:|---:|---:|---:|
| Direct raw, seed 29 | 4,368 | 593 | 2 | 8 / 0 / 16 |
| Direct factory, seed 1 with a first-batch strike | 419,104 | 3,955 | 360 | 240 / 480 / 16 |

Both use the [bounded station profile](walking-lake-buffer-bound.md). Both return m0 = m1 = 1 with zero residual and no late acquisition. The retry checks are 3 then 0. Gate ordering and addresses are checked independently of the logical result. The [emission audit](../php/walk_lake_emission.py) reconstructs physical locations from lifetime intervals, link endpoints, stationary visits and the actual per-site noise plans. It includes idle and vacant wires, wraparound couplings and both endpoints. Stationary ROM words have separate [circuit and placement tests](../tests/test_walk_lake_station_gates.py).

* The raw job ran the full physical bus for each of 4,368 comparisons. The audit checked 93,929,472 five-bit site words.
* For the retry, the live RTL recorded the physical plan inputs in 44,327 runs of consecutive phases. The [recorder](../php/walk_lake_gate_record.py) expands the phases and evaluates the same stateless `walk_lake_expand` module once per distinct input. It includes absolute bank masks and stationary location. Equality of **all** inputs is required for reuse. This checks the stream representing 9,012,412,416 site words without simulating identical combinational work repeatedly. No expansion, source or gate masks are passed to the controller by this audit.

The direct shots in the viewer keep their original reference matching and queue measurements. **Physical gates** uses the corresponding bounded-profile bus. Both executions have the same serialized job, branch history, physical schedule and result. The timing assumptions for the two profiles differ. Panel and time dictionaries are lossless. Open a layer and tap a site for the instruction and its physical neighbor. Moving the timeline beyond the last physical comparison clears the grid.

The quantum channel remains a software noise simulation. It runs the independently checked circuit model. The gate log is an output, never a source of corrections. RT requests a noisy raw resource. The station solver executes in software with the parallel budget charged at the RTL interface. The triplicated control checks stop at their defined endpoints. RAM integrity, final combinational outputs, physical resource preparation, pulse shaping, timing closure and feedback wire delays are hardware assumptions. Row service clocks measure acquisition and decoding. A target must separately provide sufficient time for the six physical slices and delivery of the preceding reports.

## Reproduction

Use the [walking dependencies](../requirements-walk.txt) and Icarus. The installed Y masks are included. Compile the device top with `WALK_LAKE_PINS`, `WALK_LAKE_PROTECTED` and `WALK_LAKE_SPATIAL`. The fast descriptor and row-skip flags are simulation options. The ROM paths passed to the device must match its distance.

~~~sh
python -m unittest tests.test_walk_lake_interlock tests.test_walk_lake_device_replay
python -m php.walk_lake_view
python -m unittest tests.test_walk_lake_emission tests.test_walk_lake_seam tests.test_walk_lake_gate_grid tests.test_walk_lake_station_gates
npm run test:browser
~~~

See [reproduction](reproduction.md) for browser dependencies. The [archive check](walking-lake-reader-witness.md#what-the-viewer-shows) compares the gate records with the viewer’s trajectories. To replace the saved buses, run `python -m php.walk_lake_gate_record` and rebuild the viewer.

Use `python -m php.walk_lake_emission --full --keep build/live-bus` to keep the raw text stream and both ROMs. Adding `--retry` emits every repeated gate array directly and uses substantially more disk. The regular recorder uses identical-input reuse on the retry.

