# The 35-lap factory with its decoder in RTL

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

**Theory update.** This page documents the existing hardware experiment. The [fault-tolerance analysis](walking-fault-tolerance.md) identifies two scaling problems in this version. The [revised design and scaling argument](walking-box-decoder.md) use alternate T resets and a multiscale decoder in an offline model.

[Replay results](walk-signed-feedback.json) · [Mapping](walk-signed-mapped.json)

The [resident processor](../rtl/walk_autonomous.sv) now computes the correction to every T decision and both Pauli frames internally. The program still takes one start pulse. Its four serial reply bits are done, accept, X₀ and Z₀. The [test fixture](../php/walk_autonomous_rtl.py) services requests for raw measurements at fixed lab sites from two circuit-level captures. The hardware chooses the branch. Asking Python for a sign or a correction is a protocol error in this mode. Python still compiles static geometry, supplies the simulated plant, and checks the transcript.

Both recordings completed all 35 laps, 15 adaptive dock choices and 35 frame commits without holding the controller at **288 decoder clocks per comparison**. This is the smallest whole number of decoder clocks per master edge that worked on both traces with eight waiting rows. A 1 μs comparison would require a 16 MHz master and a 288 MHz decoder. Synthesis gives logic counts. There is no routed frequency result.

## Latency and handoff

Latency combines the wait after the last word arrives with the work from acceptance through completion. Queue occupancy includes a newly arrived row if it waits and excludes the row in service. The reference rule reconstructs individual moves and is checked against RTL state after each comparison.

* At lap 8, +43 in seed 41271 the row waits 1,810 fast clocks, then needs 747 clocks of work. That gives the longest end-to-end delay of 2,557 clocks, about 8.9 comparisons. The longest single service took 963 clocks at +32 in that lap.
* At lap 27, +70 a hit survives the filter. At +72 it enters the fine grid with mask X₁. At +84 and +108 it reaches the parents. At lap 28, +2 the route maps that label to X₄. The charge, ages, messages and promotions in flight survive the handoff.
* In seed 41071 the filter resolves all 1,505 hits. An empty hierarchy is the expected result in that recording.

## One ordered update

1. The [triplicated meter](walking-site-rtl.md) transmits thirteen voted 32-bit words per comparison. An assembled frame holds 400 detector pins plus a 16-bit count. An eight-row FIFO stores the frame, opcode and comparison number. Idle service bypasses the FIFO. A full FIFO may pop and push together.
2. The [signed filter](../rtl/walk_signed_decoder.sv) maps active pins back to canonical detector indices. It retains two preceding rows, so only three ages coexist. The [compiler](../php/walk_signed_rtl.py) enumerates the circuit graph for every resident opcode and legal handoff. It emits references to vertex addresses within those three rows, signed masks, boundary rules and atlas entries. Shared geometry uses the same ROM page. The lookup key has no seed, future syndrome or predicted branch. At a handoff, the preceding opcode selects the join for the first seven rows.
3. One source at a time, the filter searches the live hit table for each compiled neighbor. It freezes unit degrees at 0, 1, 2 or at least 3. A unit pair belongs to the first pass in which either endpoint has degree below 2, below 3, or any degree. Two-edge pairs come last. Within each pass the priority is geometric color, source, destination. Removing both endpoints never enables a previously ineligible pair. A deferred double generates a boundary hint and advances a priority cursor. Unit pairs touching a boundary can also leave hints on other live neighbors. The smallest unsigned hint wins.
4. Remaining old hits resolve by hint, direct boundary or the aligned atlas. An atlas entry contributes a deterministic correction and, if ambiguous, a grid address and **mask**. The mask is the difference between two possible 14-bit answers. A right exit toggles the whole mask, which can involve several qubits. Two correction banks coexist across surgery. At successor +6 the old packet retires and the upper bank slides down. The compiler checks that hints which can survive this shift have no remaining low-bank term.
5. The [chart bank](../rtl/walk_chart_bank.sv) retags live masks by the incoming operation at +2, before admitting the first successor promotions. When tags coincide, defect parity, inboxes and pipes add by XOR. Message fields keep the younger age. A slot with only messages persists until they expire. The same four-edge [walking engine](../rtl/walk_chart.sv) services every active mask. Empty rows advance the phase too.

Each of the eight slots holds a 594-bit context plus tag and admission state. A context contains the 6 × 4, 4 × 2 and 2 × 1 grids, their inboxes and two-stage promotion pipes. They fire every 1, 2 and 4 rows. The fine and middle levels have promotion timers. The last level has no further cutoff. A modulo-80 phase aligns movements and timer events. Each update rotates all fields into compact lab-column order, including the state of sleeping levels. The physical gaps between occupied columns are omitted. The current implementation shares a chart engine and sparse filter. Laying out one processor per patch with short local links remains a separate engineering question. The FIFO stays at the receiver.

## Why the T sign can leave before +92

The controller still captures the sign at +93, launches the protected bit at +95 and uses it at +112. Only the time of delivery to its holding register changes.

The compiler scans direct terms, edge labels, hint generators and possible grid inputs for bit 10. The last source in a T lap is at +16. Two additional completed rows retire any remaining hint from such a source. The compiler also checks each of the four successor joins for fresh contributions to the retiring T sign. From +18 onward, if the entire bank is empty, the current sign can be sent. This conservative check counts even message-only grids. Otherwise the hardware keeps testing until the original [five-phase deadline](walking-hierarchy-factory.md#how-far-apart-do-the-stations-have-to-be) at +92. The decoder continues operating and checks the forwarded value through retirement. A late contradiction invalidates the job. A completed surgery cannot be undone by that alarm.

Across both recordings 29 signs left at +18. The eighth sign of the noisier recording left at +30. In the two deliberately perturbed detector streams, 21 of 30 signs used the +92 fallback. This difference matters for extrapolation to larger codes and heavier noise.

## Service and pressure

All counts below are fast decoder edges. The low-noise job uses p = 0.0001 and the high-noise job p = 0.001. The idle rate is p/10 and the seed error setting is 0.001. The high-noise RTL run also applies the [lane, link, dock and pin faults](walking-site-rtl.md#fault-experiments). These do not inject faults into the shared decoder.

| Measured at 288 clocks per comparison | 41071 | 41271 |
|---|---:|---:|
| Physical rows plus local drain | 3,927 + 0 | 3,920 + 7 |
| Hits | 1,505 | 13,512 |
| Filter promotions | 0 | 12 |
| Grid entries L0 / L1 / L2 | 0 / 0 / 0 | 12 / 8 / 3 |
| Right exits | 0 | 2 |
| Total service | 73,436 | 687,024 |
| Median / p95 / p99 service | 5 / 95 / 156 | 167 / 406 / 533 |
| Longest service | 270 | 963 |
| Longest delay including queue | 270 | 2,557 |
| Peak waiting rows | 0 | 8 |
| Reply | 1111, accepted | 1000, rejected |

One job spans 4,148 comparisons including startup and reply. Each takes 16 master edges. A frame arrives after phase 13. Three master periods remain before the next comparison. Waiting for the +92 row on every T would expose that short deadline even if its hits are unrelated to the sign. The observed service times imply stall-free ratios of 75 and 141 fast clocks per master edge under that policy. Early forwarding reduces those trace-specific minima to 4 and 18.

At 128 clocks per comparison and eight waiting rows the low-noise job finished without waiting. The high-noise job added 220,145 fast clocks to 530,944 nominal clocks, about 41.5%. All the holds came from the full FIFO. At that rate the 687,024 clocks of work alone exceed the entire nominal job. More storage by itself cannot solve sustained overload. At 256 clocks per comparison the eight-row scheduling model predicts just 1,336 extra clocks. The [pressure sweep](../php/walk_signed_pressure.py) reuses each measured service time, changes admission and deadline timing and checks the model against the observed RTL runs.

A second RTL configuration doubles FIFO depth to 16 rows and runs at **240 decoder clocks per comparison**. Neither job held the controller. The low and high runs used one and fourteen waiting slots respectively. The longest high-noise latency increased to 3,421 fast edges. This is a useful trade if frequency is more expensive than buffering. The deeper FIFO adds 3,440 payload bits and its own address logic. The area table below is for the original eight-row FIFO.

## Area and limits

The [Yosys/ABC script](../php/walk_signed_map.py) reads all eight initialized memories, checks their size, and maps the remaining processor to generic six-input LUTs and flip-flops. The memory macro includes its registered read ports. The ordinary mutable memories are charged as logic and registers. The pin adapters remain outside the mapping.

| Block | LUT6 | Flip-flops |
|---|---:|---:|
| Existing three lanes, site meters, links and dock | 27,175 | 14,152 |
| FIFO, phase handling and response latches | 1,818 | 3,896 |
| Signed filter and packet banks | 18,057 | 12,953 |
| Chart storage, retagging and merges | 6,240 | 5,708 |
| Shared walking engine | 8,608 | 646 |
| **Total, plus 6,883,607 ROM bits** | **61,898** | **37,355** |

The earlier standalone controller mapping gave 27,373 LUTs. The table uses one mapping of the integrated hierarchy. The ROM requires about 840 KiB before physical memory rounding. The largest table stores 254,378 references to shared arc descriptions. The wide priority encoders, parallel hit search and chart updates are plausible timing constraints. No place-and-route, power or clock-margin claim follows.

* The hit table fits 40 entries across three rows, the candidate list 128 edges, and the chart bank eight masks. Measured peaks were 9 / 7 / 0 and 32 / 25 / 1. An overflow is a sticky job fault. A stalled input queue can wait for service. A single unrepresentable update cannot be repaired by waiting.
* This is a distance-seven implementation of the resident factory. The sparse capacities, chart geometry and graph compiler need a scaling rule before an asymptotic fault-tolerance argument. The decoder, its memory, the assembled frame, the final votes, clocks and reset remain shared dependencies. Replicating a decoder output into three lanes cannot correct a mistake inside that decoder.
* The two clocks are phase-related. On hold the harness freezes the master and continues decoder clocks. A quantum plant needs a policy for continued syndrome acquisition, elapsed-time errors and delayed gates. The slowed replay reuses the same reports and models no added physical errors.
* ACCEPT consumes seven physical PARK rows. REJECT consumes seven local empty rows. The reply closes the factory packet. No perfect scoring measurement enters the hardware. A general receiver would need an interface for carrying any residual decoder state onward. Two captured jobs and two synthetic streams test implementation agreement and give no threshold estimate.

## Verification and reproduction

Use the [factory environment](walking-factory.md#reproduce-the-machine), Icarus Verilog and Yosys with ABC. Run from the project root. The first command creates the independent site reference and circuit captures. Existing captures can be reused with `--reuse-captures`. The static compiler takes no job data.

~~~sh
python -m php.walk_early_rtl --site
python -m php.walk_signed_rtl
python -m php.walk_signed_check
python -m php.walk_signed_check --extra-hits
python -m php.walk_autonomous_rtl --ratio 18
python -m php.walk_autonomous_rtl --reuse-sim --ratio 8 --out build/walk-rtl/signed/slow
python -m php.walk_autonomous_rtl --ratio 15 --depth 16 --out build/walk-rtl/signed/deep
python -m php.walk_signed_pressure --also build/walk-rtl/signed/slow --also build/walk-rtl/signed/deep
python -m php.walk_signed_map
python -m unittest tests.test_walk_chart tests.test_walk_chart_bank tests.test_walk_autonomous tests.test_walk_signed
~~~

The [decoder scoreboard](../tests/walk_signed_tb.sv) consumes independent [reference vectors](../php/walk_signed_check.py). It compares the pre-retirement answer, both retained banks, every surviving detector and its effective hint, phase, chart tags and every bit of each retained chart. Across four runs this gives 15,708 row checks, 20,251 chart comparisons, 60 T decisions and 140 retirements. The two synthetic runs flip 547 and 534 detector pins at fixed recorded opcodes. Both reach seven simultaneous chart slots. They exercise internal decoder state independently of the physical feedback experiment. Directed tests fill the candidate memory exactly, exceed it and overflow the hit store. Other tests exercise all ordinary handoff masks, non-injective merges and the expiry of message-only contexts.

The [integrated testbench](../tests/walk_autonomous_tb.sv) checks arrival order, service and completion. The audit compares every detector frame and controller commit with the earlier physical-site replay, and every intermediate correction and service time with the standalone decoder. The reference counts in the JSON distinguish physical rows from local drain updates. The software REJECT replay steps the seven local rows explicitly, outside its normal last retire call. Its internal packet counter therefore stops at 34. The scoreboard and hardware check all 35 retirements.

The files under `build/walk-rtl/signed` include the ROMs, per-job `timing.json`, complete detector frames, signed vectors, coverage, mapping and pressure reports. To force delivery at +92 on every T, use `--no-eager` with a separate `--out` path.
