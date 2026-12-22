# Walking decoder banks and backpressure

The [current decoder](forward-port.md#which-connections-persist) uses 34 panels and two sectors per panel. For the [six-row Bell port](walking-lake-turnout.md#rtl-and-the-decoder) the same engines occupy 36 physical panels, with 72 sector banks and 199,584 persistent grid bits at distance seven. The comparison FIFO uses virtual addresses and routes each row at dispatch. The numbers below describe the earlier seven-panel layout.

The [forward-only port](forward-port.md) uses the same serial program on
eight- and nine-panel modules. Exact ticks and viewing instructions below
refer to the earlier continuous layout. See the [gallery](gallery.md) for
the current replay cues.

[Watch W5 change banks](gallery.md#three-x-faults) · [Bell stress window](gallery.md#high-noise) · [All runs](walk-lake-spatial.json) · [RTL](../rtl/walk_lake_spatial.sv)

At 100 MHz, a 1 µs cycle gives the decoder 100 clocks per comparison. **No input waited or stalled** in 69 distance-seven RTL co-simulations. The slowest comparison used 37 clocks. The smallest gap from readiness for a new geometry or memory interval to the next scheduled arrival was 64 clocks. The smallest gap after a raw meter handshake was 67 clocks. The two minima occur at different control points.

These are cycle counts, conditional on a 10 ns clock and timely local inputs. They do not establish a routed clock rate. The workload includes the long guard intervals of the present surgery calendar. Shortening them would require rechecking the decoder argument and the workload.

## What moves

There are seven physical positions on each of F, W, D and V. At each position the [spatial decoder](../rtl/walk_lake_spatial.sv) has an X and a Z [lane](../rtl/walk_lake_lane.sv), for 56 in all. At comparison `t` the detector bits for slot `rj` go to physical column `(j + floor(t / (2d+2))) mod 7` in row `r`. The internal detector bus has the [same layout](walking-lake-rtl.md) as before with physical columns in place of logical ones. Program operands and the signs sent to the frame unit still use logical slots.

* During a pitch, coordinates within the local bank follow the patch. After the last comparison of a pitch, the banks shift their actual contents east, including the wrap. At d = 7 this happens every 16 comparisons. A half-step of the quantum walk does not entail a physical shift of the entire decoder. The final ideal probe and its drain are stationary.
* Each sector stores `d(d+1)/2` sites. A site carries three fine age bits, then a charge byte and three message bytes on **each** of L1, L2 and L3. A full shift transfers `99(d+1)/2` bits over each sector link per clock for `d` clocks. Empty banks can skip data transfers. When the whole array is empty only the one-clock metadata rotation remains. Slot signs, odd charge parities, occupancy and contact flags move with the state.
* Disjoint lanes run together. On a horizontal or vertical contact the west or north endpoint runs both tiles as one, then writes the two results simultaneously. The other input comes from its east or south neighbor. W6–W0 uses the ring wrap and W5–D5 uses a vertical link. The wider neighbor reads and writes for joint operations are separate from the serial pitch shift.
* The [parallel fine plane](../rtl/walk_lake_fine_parallel.sv) examines a distance shell for every site together. Its three passes use the same snapshot, tie order, parity and age rules as the [shared decoder](walking-lake-rtl.md). Each timed plane keeps its existing [message and drift rule](../rtl/walk_lake_upper.sv). A lane may retire an empty suffix. The next comparison starts when the slowest lane and any shift finish. A charge that lives for many comparisons does not hold the input port for its lifetime.

At d = 7, the persistent grid state occupies 155,232 bits, or 2,772 per sector. Each east link carries 396 data bits per sector per transfer clock, 3,168 across all four rows and both sectors at a column boundary. These numbers exclude working registers, metadata, frame logic, comparators and wiring for surgery. The geometry and frame paths, clock, FIFO pointers and completion barrier still have shared control. This is spatial distribution at patch granularity. Floorplanning, reducing fanout and verifying intra-pitch detector wiring remain hardware tasks.

## Input and deadlines

The [system](../rtl/walk_lake_system.sv) can accept one in-service row plus two waiting rows by default. Each waiting row consists of a timestamp and a fixed stripe of detector bits at every station. At d = 7 both waiting rows together contain 3,136 detector bits. **Queued rows stay at their destination.** The queue head is already addressed for the physical position the decoder will have when it processes that row. A shared read pointer preserves order. The stored comparison time controls the drift phase and delayed geometry. The controller drains pending work before changing geometry, consuming corrections or opening a new layer. Neither the program format nor the external input wire count changes.

The [source bench](../tests/walk_lake_spatial_interval.svh) offers the first row when the job is ready, then advances one continuous deadline across the job. It accounts for controller gaps, including meter handshakes and geometry changes. A row accepted into the FIFO can wait internally. A full FIFO or a blocked interval that delays **acceptance** counts as backpressure. A same-edge pop frees a waiting slot. A late acceptance shifts subsequent deadlines by the measured delay. Throughput loss is `stall_clocks / (rows × period + stall_clocks)`. No slack from a long earlier idle period pays for a late geometry change.

The fast bench skips idle self-loops. It compresses only runs of empty inputs with no outstanding work or live state and clocks every pitch transition. The [directed test](../tests/test_walk_lake_spatial.py) compares the compressed result to clocking every edge. It also forces the two-entry queue full, crossing pitches with a live charge on its way to the receiver. The same 535 nonempty state words are checked against the reference even at two clocks per comparison.

## Measurements

| Experiment | Physical comparisons | Mean decoder clocks | Peak clocks | Shifts with live grids | Stalled rows |
|---|---:|---:|---:|---:|---:|
| Continuous CCZ | 2,107,168 | 1.276 | 29 | 2,628 | 0 |
| Reject and retry | 448,896 | 3.993 | 33 | 7,422 | 0 |
| Direct handoff | 247,632 | 3.973 | 33 | 4,059 | 0 |
| Three faults on W5 | 247,632 | 3.980 | 33 | 4,065 | 0 |
| Bell stress window | 247,632 | 4.046 | 37 | 4,107 | 0 |
| **All 69 jobs** | **21,912,688** | **1.419** | **37** | **43,874** | **0** |

The final row includes both inverse outcomes and the 62 signed phase programs. The mean weights all physical rows, including idle rows, and includes transfers. It measures how long the array is busy per row, with concurrent lanes counted once. It excludes the controller between rows and one ideal probe plus 656 drain comparisons per job. The deadline and peak counters cover all 21,958,021 rows, including that probe and drain. Of 1,369,543 shifts, 195,649 crossed the wrap of the reference slot. The largest simultaneous issue observed was 13 lanes.

For an unqueued, single comparison in the current three-upper-plane build, set `R = min(5, floor((d−1)/2))`. The fine passes take at most `16+R` clocks, each timed plane takes four and lane retirement takes one. Dispatch and commit add two, and a live transfer costs `d`. The service bound is therefore **`31 + R + d`** clocks, including a shift. That is 41 at d = 7 and 53 at d = 17. This count excludes controller work, input latency and any queue wait. The [all-lanes test](../tests/walk_lake_spatial_tb.sv) reaches 41 clocks, checks all 56 banks across ten shifts and exercises all four levels. Unit tests compare the lane and fine update at odd distances 7–17. The full program measurements here are at d = 7.

The reference checks cover 2,656,089 nonempty words after individual motion passes as well as issued layers, live signs, feedback, retry and final frames. The [stress shot](../php/walk_lake_busy.py) still releases the known wrong result (residual 32). The noise rate rises from 3×10⁻⁵ to 6×10⁻⁴ for 984 comparisons during the Bell transfer. Agreement here checks fidelity to the decoder algorithm. These selected runs do not estimate logical error rates.

### Why distribute if the average is so low?

The [shared-engine service replay](walk-lake-queue.json) gives a mean of 1.377 clocks including inter-row control. Its busiest row needs 501 clocks. With uninterrupted arrivals an unlimited queue peaks at 33 waiting rows and the next geometry at tick 201240 is 691 clocks late. Modeling a two-row FIFO with interval barriers gives 176 delayed rows, 12,138 extra clocks and 5.53 parts per million throughput loss over all jobs. With no waiting slots the corresponding loss is 13.69 parts per million. The new design spends extra clocks on pitch transfers but removes the bursts caused by serial work on unrelated patches. At [tick 201436](gallery.md#high-noise), pass 3 in **Live layers**, the old 501-clock comparison takes 26 clocks.


### Buffer sensitivity

The [extra RTL runs](walk-lake-buffer.json) use exactly the same Bell stress input with shorter arrival periods. At a 1 µs cycle the clock budget in the first column is also the hypothetical frequency in MHz.

| Clocks per row | Waiting slots | Rows queued | Rows stalled | Extra clocks | Worst delay at next interval | Throughput loss |
|---:|---:|---:|---:|---:|---:|---:|
| 100 | 2 | 0 | 0 | 0 | 0 | 0 |
| 40 | 2 | 0 | 0 | 0 | 0 | 0 |
| 20 | 2 | 22,500 | 596 | 2,732 | 33 clocks | 0.0550% |
| 20 | 8 | 22,513 | 520 | 2,579 | 165 clocks | 0.0519% |

At 40 clocks, only four clocks remain before the tightest interval deadline on this shot. At 20, accepting more rows before throttling the source leaves more work to drain at a boundary. Two slots seem sufficient for the current 100-clock design. The 20-clock results are overload diagnostics. A physical implementation would need to keep measuring during a long wait and account for any extra noisy memory rounds. These runs only stretch the arrival schedule. They cannot establish fault tolerance under overload.

## Replay and reproduce

The viewer's **Physical decoder banks** strip shows fixed stations, the moving slot assignment and the highest active level of each slot on the selected pass. The columns are reconstructed from the comparison index. The bench independently checks the offset on dispatch, logs it after service, and checks the contents after each motion pass. The strip compares the two measured service counts for that comparison. FIFO peak is the largest number of waiting rows across the selected recording. At [tick 203183, pass 3](gallery.md#three-x-faults) with W5 selected in **Live layers**, press the right arrow once. W5's L3 state moves from bank 5 to 6.

Use [the walking dependencies](../requirements-walk.txt) and Icarus Verilog. Run from the repository root. The summary reads the saved counters. To replace the reports, add `--write` to the full spatial run at the default cadence and depth and to the queue experiment. `python -m php.walk_lake_stations --jobs 3` regenerates the archived service traces.

```sh
python -m php.walk_lake_rtl_check --summary
python -m php.walk_lake_rtl_check --spatial --jobs 4
python -m php.walk_lake_rtl_check --spatial --period 40 busy
python -m php.walk_lake_rtl_check --spatial --period 20 --depth 2 busy
python -m php.walk_lake_rtl_check --spatial --period 20 --depth 8 busy
python -m php.walk_lake_queue --jobs 3
python -m php.walk_lake_view
python -m unittest tests.test_walk_lake_fine_parallel tests.test_walk_lake_lane \
  tests.test_walk_lake_spatial tests.test_walk_lake_queue
```

After building the [gallery](gallery.md), use `python -m php.walk_lake_pair --continuous build/programs/direct-raw.lake --spatial --seed 29` to try a short program. The continuous example runs with `python -m php.walk_lake_sequence --spatial`. The original shared implementation is still available as `--rtl`. For direct Verilog builds, define `WALK_LAKE_SPATIAL` on the [system](../rtl/walk_lake_system.sv) and set `DEPTH` to a positive integer. Detector mapping is a local input contract. The bench converts slot-indexed events into physical stripes independently of the decoder's offset. The [protected build](walking-lake-protected.md) moves detector formation and delivery into RTL and adds redundant controllers. Use `--protected` for that configuration.

The [co-simulator](../php/walk_lake_rtl.py) still uses the circuit-noise simulator, source-local matching for T and Y, raw meter generation and final quantum scoring in software. The serial program, conditional instructions, geometry, decoder, signs and frame feedback are in RTL. The performance result assumes error-free classical logic and source signs and raw meters available on request. It excludes startup and gives no clock, latency or protection guarantee for those external functions.
