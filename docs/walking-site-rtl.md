# A smaller readout circuit for the 35-lap factory

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

The [autonomous processor](walking-signed-rtl.md) now connects this receiver to the signed filter and walking hierarchy in RTL. This page records the earlier control-only area and software-assisted replay.

[Controller timing](walking-early-rtl.md) · [RTL results](walk-site-feedback.json) · [Mapping](walk-site-mapped.json)

The original processor numbered readouts in the order they appeared in the circuit simulator. When a patch crossed the end of the tape its reports moved to the front of a sorted list. The meter needed a large switch to find a familiar check in a new place. Triplication paid for that switch three times.

The new circuit takes **one internal input per physical site**. It rotates each row of classical registers to align the measurements with the moving patch. All three controller lanes still have their own aligner, history, meter, packet accumulator, frame, decision latch and detector transmitter. The J tree and pin protection keep their previous repetition counts. The resident program still requires one start pulse and returns four bits.

## Hit 2406

In the high-noise recording, hit 2406 occurs at lap 7, +8.

1. The current Z measurement at (89, 13) is 1. The previous Z measurement at (90, 14) was 0. The current term shifts across four register columns. The earlier term was aligned using its own row's offset.
2. The meter gets 1 for the detector at (90, 14). The new numbering places that result on wire 96. This is word 4, bit 0.
3. With a link inversion on transmitter B and working senders, A and C still deliver 1. The voter returns the correct bit.
4. The software filter changes the partial T correction at +10. The controller captures it at +93, launches J at +95 and uses it at +112. The final frame commit still checks the operation the hardware actually installed.

At lap 8, +31 the work tape registers shift by fifteen columns during a shared route. The two recordings contain 15,017 hits in all.

## What comes out of synthesis

The [original mapping](walk-early-mapped.json) and [physical-site mapping](walk-site-mapped.json) use generic six-input LUTs under Yosys/ABC. Both include verification outputs and fault-injection inputs. Neither includes the optional pin adapters, qubit electronics, or the software decoder. The new design saves 126,303 LUTs (82.2%) and adds 7,409 flip-flops.

| Function | Original LUTs | New LUTs | Original FFs | New FFs |
|---|---:|---:|---:|---:|
| Three alignment rings | 0 | 5,490 | 0 | 5,388 |
| Three meters, including history | 135,768 | 12,777 | 3,405 | 5,412 |
| Three controllers, excluding meters | 13,911 | 4,596 | 1,128 | 1,128 |
| Shared outputs and monitoring | 1,698 | 597 | 1 | 1 |
| Three detector transmitters and receiver | 0 | 670 | 0 | 12 |
| Dock distribution tree | 1,802 | 2,583 | 2,048 | 2,048 |
| Site controls, clock enables and monitoring | 497 | 660 | 161 | 163 |
| **Total** | **153,676** | **27,373** | **6,743** | **14,152** |

The old design already received its data packed into 507 slots. Software unpacking in the new test fixture simply places each recorded bit on its fixed lab wire. The aligners and their control are included in the new count. The local 1,792-bit bus is wider than the former packed bus. Physical wire lengths, routing congestion, clock trees, placement and power are unmeasured. The six-input LUT count compares logic complexity only.

### Where the savings came from

* [Physical alignment](../rtl/walk_report_ring.sv) uses 32 parallel rings of 56 bits per lane. Site (x, y) is at index `56*y + floor(x/2)`. At comparison t the shift is `floor(t/2)` modulo 56. The other bit of t selects the alternating measurement pattern. A coarse hop spans eight columns (16 units in x). A fine hop spans one column. PARK has zero shift. Stationary Y terms use the same lab wires, with their known offsets compiled into each row.
* The [meter compiler](../php/walk_site_meter.py) includes the twelve reachable words. The generic packed compiler still supports the other programs. Each historical tap uses the position of its own source row, including the two-row lookback at the Y source.
* [Output numbering](../php/walk_site_order.py) groups equal parities on the same detector wire across instructions. This reduces the sum of distinct choices at the outputs from 11,900 to 3,736 after alignment. The first and last rows and all PARK rows keep their original order. The fourteen sign bits are unchanged.
* The [controller](../rtl/walk_early_control.sv) knows how the last row splits into checks and carry signs. There are 0, 48, 240 or 288 of each. Fixed slices replace variable shifts. No carry bits leak onto the 400 detector wires.

The decoder receives new wire labels. The [software receiver](../php/walk_dual_live.py) looks up active indices and preserves the original tie order. An independent audit reconstructs the full packed row. A hardware implementation could lay out the adjacency tables in this order. A separate inverse table would need 17,443 nine-bit entries after sharing identical maps and omitting identities, about 19.2 KiB plus addressing. The mapped circuit stops at the receiver vote. It excludes the graph tables and any hardware to preserve tie order.

## One frame every 16 edges

There is a single master clock. The testbench supplies a trusted comparison enable every 16 edges. Four of them, phases 0, 4, 8 and 12, also clock the dock by a synchronous enable. The start and reply adapters use that slower sampling schedule. No clock frequency is assumed by the simulations.

| Master phase | Measurements | Decoder link |
|---|---|---|
| 0 | Sample the aligned row, update history, form detectors and signs | Publish one frame in each lane |
| 1 | Load the next row from the lab | Receive word 1 |
| 2–7 | Up to six shifts of eight columns | Receive words 2–7 |
| 8–13 | Begin up to seven one-column shifts | Receive words 8–13 |
| 14–15 | Finish any last shift and hold | The complete frame is available |

The [link](../rtl/walk_event_link.sv) has three independent 32-bit senders and a majority at the decoder end. A row always takes 13 transfers. The first 400 bits carry a zero-padded detector bitmap. The final 16 give the count, even on an empty REJECT row. The interface has no data-dependent stall. The meter may load the next physical row before the previous event frame finishes transmission. The co-simulation queues at most those two rows and exposes only delivered events to the decoder.

The job takes 4,148 comparison intervals, 16,592 dock ticks or 66,368 master edges, plus two optional start samples. A 1 µs comparison would require 16 MHz for this schedule. **The system timing question is still open.** The model needs a report ready at the load edge. The last detector word arrives three master periods before the next comparison, including the +93 decision deadline. The software hierarchy is allowed to finish between simulated edges. No wall-clock bound for decoding follows from this test.

## Fault experiments

The [two complete jobs](walk-site-feedback.json) use the same raw circuit-level captures as the original controller. On the stressed RTL pass, lane B's entire alignment output is held at zero throughout the job. The test also inverts all 32 bits on link B on every occupied transfer, including the count. At each T, it corrupts B's correction input, flips A's J latch one comparison later, and flips the first three symbols on one dock branch. The start and four reply bits each lose one of their three pin samples.

| Seed | Detector rows | Voted words | Hits | Reply |
|---|---:|---:|---:|---|
| 41071 | 3,927 | 51,051 | 1,505 | 1111, accepted |
| 41271 | 3,920 | 50,960 | 13,512 | 1000, rejected |

The clean and stressed passes delivered identical frames, decisions, gate masks and replies. Both agreed with the original packed controller. The branch tests compare 15 decisions and all 3,360 physical site selections per job. The [link test](../tests/test_walk_event_link.py) also shows how two faulty transmitters defeat the vote.

Both [post-synthesis replays](walk-site-mapped.json) matched all detector rows and all 35 frame commits. The accepted job used clean control. The rejected job included the continuous link inversion, the +93 and +94 faults, the dock symbol flips and the optional pin tests. The internal aligner clamp ran only in the RTL simulation. The pin receivers ran outside the mapped core. An explicit synchronous reset on every ring makes the first load deterministic in gate simulation, where a lookup table index can otherwise include unknown old neighbor bits.

Protection is conditional on the fault locations. In particular the failed meter and the continuously inverted link belong to the **same lane**. The +93 correction is voted before the +94 source fault. Two independently wrong copies of the same datum can fail. Common measurements, reset, clock, launch and phase timing, the final receiver voter, the software decoder and physical actuators remain shared dependencies. The two recordings are functional checks. They do not estimate a logical failure rate or establish a threshold.

## Reproduce

Use the [factory dependencies](walking-factory.md#reproduce-the-machine), Icarus Verilog and Yosys with ABC. The commands below build the protected core and check its readout circuit. Add `--reuse-captures` to the first command to reuse existing `build/early-{low,noisy}7.json` reports.

~~~sh
python -m php.walk_early_rtl --site
python -m php.walk_early_rtl --site --mapped
python -m unittest tests.test_walk_site_meter tests.test_walk_report_ring tests.test_walk_event_link tests.test_walk_early_control tests.test_walk_early_actuator
~~~

The [driver](../php/walk_early_rtl.py) defines `WALK_SITE` when compiling the shared top level, writes the generated meter into `build/walk-rtl/site`, and checks that synthesis retains the three lanes, three rings, three meters and three detector transmitters.
