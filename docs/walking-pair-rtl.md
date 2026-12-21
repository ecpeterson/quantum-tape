# The two rings under RTL control

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

[Saved RTL outputs](walk-pair-rtl.json) · [Alternate programs](walk-pair-variants.json) · [Hierarchy events](walk-pair-hierarchy.json)

The original program applies a phase of π/4 to odd parity on D0 and D4. The factory and computer share a detector graph, including at the Bell transfer. The two gate lanes form the logical measurements directly from physical readouts. Local registers hold them until the decoder supplies the corrections. The controller chooses the 15 factory branches and accepts or retires F0. The [off-board program](walking-pair-program.md) schedules the outward CNOTs and selects the sense of the computer’s S correction. A single distance-seven instruction issues the physical gates, logical parities, detector comparisons and local geometry for each active strip.

**The live example runs in a closed loop with streaming RTL.** In seed 4024 at active error rate 0.0002, a noisy factory rejects once. Every action after a decision uses the RTL answer. We selected this seed to show a retry. The six original examples and two alternate programs are functional tests and provide no rate estimate.

| Global comparison | What happens in the live run |
|---:|---|
| 296 | The first T decision launches a protected transmission. |
| 3,807 | The first CHECK reads `1100`. Frame corrections give `0100`. The controller rejects. |
| 3,808 | Retire F0 and start CX(0,4). The computer keeps the resulting parity through all 35 extra laps. |
| 4,575 | Two proposed physical faults touch four and three detectors. They share two checks at t = 4,560. Their XOR explains three reports and toggles mask `0x0010` in packet 80. |
| 7,727 | The next CHECK reads `0011`. Its corrected value is `0000`. Release F0 and keep D4 unchanged. |
| 7,824 | Assert ZZ on W6–W0 across the wrap and XX on W5–D5 across the two rings. Seven comparisons later F0–W0 and W5–W6 join. |
| 7,840 | Inject the delivered T at D5. Start a new factory job on the other side. |
| 7,904 | The raw computer parity is 0. Corrections make the installed decision 1. All 98 nodes have valid data by 7,917 in the recorded relay schedule. |
| 7,952 | Install S, launch the return CNOT and route the next factory job concurrently. |
| Finish | The byproduct frame `0x152` and decoder correction `0x155` give the physical output frame `0x007`. After accounting for it the residual frame vanishes and the conditional entanglement fidelity is one. |

Ten revised claims involve canceled checks. Two proposed fault signatures can share endpoints. The decoder only knows their combined syndrome, so its explanation need not match the actual faults.

## The device boundary

**One program wire, plus clock and reset.** On the [streaming machine](../rtl/walk_pair_stream.sv), the first 184 rising edges for the original program after reset sample `din`. For the live run send `d2 2d 0022 4cc0 8000 09 0818191a13343b140b2221201001` as hex bytes, most significant bit first. After that the request needs no program traffic, including on a retry.

| Bits in arrival order | Meaning |
|---|---|
| 0–1 | Maximum attempts, 1 through 3 |
| 2–3 | Guard (0), pairs (1) or defer (2) |
| 4–7 | Complement of bits 0–3. An inconsistency faults the request. |
| 8–15 | Last instruction address and complement |
| 16–63 | Three 16-bit computer instructions in the original program |
| 64–71 | CRC-8 of the length and instructions |
| 72–183 | Off-board compiled CX(0,4) route including CRC. The same packet recirculates for the return route. |

The [loader](../rtl/walk_pair_program.sv) accepts up to sixteen words. The CRC and route follow the last word. The decoder has no geometry commands. It shares the station program counter and consumes the actual T, CHECK and S decisions. The installed computer vocabulary is WAIT, CX04 and the two arms of the combined injection and return. The receiver rejects even a valid packet for a route the decoder lacks. Supporting another route requires a corresponding circuit template and controller support. The initial program size says little about the cost of the internal connections.

## From an instruction to a detector

The [shared sequencer](../rtl/walk_pair_front.sv) reads one 248-bit word addressed by the on-device choice of circuit and the comparison within it. Each live strip gets one word per comparison. At a cut the sequencer can issue two more comparison-only words for the outgoing patches. At the second lap of the consumer only the factory has a cut. All four fields travel together under backpressure.

| Instruction field | How the hardware uses it |
|---|---|
| 40 gate bits | The [gate lane](../rtl/walk_pair_gates.sv) selects an ordered sequence of resets, directed interactions, single-qubit gates and measurements with readout positions. |
| 15 logical bits | A pointer selects [XOR masks](../rtl/walk_pair_logical.sv) for the same M/MX bundles. A stall freezes the index. |
| 139 comparison bits | The [comparator](../rtl/walk_pair_compare.sv) selects four sector lists, a first local ID and readout counts. Each check XORs up to five operands from the current and preceding two rows, including any expected sign. |
| 54 placement bits | Each [geometry engine](../rtl/walk_pair_stencil.sv) binds the issued row to a list of local check positions and rules. A shared prefix can carry two placements for the eventual S or discard frame convention. |

The factory and computer lanes each emit up to eight operations per accepted bundle. A lane waits on its last bundle until both lanes can finish the same layer. Each comparison has six such layers. The lanes transmit site indices local to the strip, with an offset of 1,792 for the computer in the physical array. The Bell gates can reach the computer strip from the factory lane. The [compiler](../php/walk_pair_gates.py) checks every layer for collisions with both the CX and the waiting computer, including occupied idle sites.

**The sensor boundary is now the physical M or MX result.** Of the sixteen internal return wires, bits 0–7 go to the factory and 8–15 to the computer. An asserted lane valid and shared ready accept the current bundle and any associated measurement bits together. The simulation can stall a bundle. A physical implementation would need time for measurement and a buffer or a delayed return handshake. Only the final scoring boundary uses ideal check probes. They reuse the same wires for 64 padded beats.

Hit 2697 in the seam shot gives a concrete example. At comparison 3,904, layer 6, the Z measurement at lab site (67,31) returns 0. In the next round, layer 6, the Z measurement at (66,32) returns 1. The XOR gives a hit in bin (66,30). The [detector equations](../php/walk_pair_terms.py) are reconstructed from the measured record and the compiler after the RTL has reported the hits.

The [quantum peripheral](../php/walk_pair_readouts.py) simulates precompiled Stim circuits in pieces. It restores the absolute outcome signs, including the Y preparation offsets. Independent draws can choose different random stabilizer signs at the same cut. The sampler changes the incoming Pauli coordinates to agree with the outgoing signs while preserving the logical signs. The matching virtual probes then cancel and occupy zero-valued padding. The comparator XORs the two halves before any queue sees them. At the Bell handoff the five computer inputs come first and the factory output becomes the sixth input.

### From physical measurements to a local decision

The second CHECK in the live run shows how a stored result affects a later instruction.

1. At 7,510 the factory finishes four parities, each the XOR of 31 physical X measurements. They read `1110`. Earlier surgery and teleportation results have left a known Z frame of `1101` on F4 through F1. Their XOR gives the raw logical measurement `0011`. The register holds it for 217 comparisons, including the lap boundary.
2. At 7,727 the decoder contributes `0011`. The corrected CHECK is zero. One local bit selects PORT. The first attempt already ran the outward CNOT, so the computer holds its parity.
3. At 7,728 the sequencer checks the stored choice against the controller and selects the next pair of templates. The host sends nothing.

The [flow compiler](../php/walk_pair_logical.py) follows the circuit’s measurement-record operands. Every accepted measurement bundle has up to eight masks. A measured one XORs its mask into the lane accumulator. The fourteen low bits represent the record contributions to the Pauli and instrument signs. Pauli targets on open ports express propagation between pieces. Virtual probes contribute no logical operands. One extra bit keeps the difference between the two possible interpretations of the shared consumer prefix. If S is installed, that difference toggles Z0 and Z4 together. The machine never rereads the prefix.

The [byproduct tracker](../rtl/walk_pair_byproducts.sv) carries five X and five Z signs for each strip plus the factory Y sign. These signs include random outcomes even at zero noise. They propagate through the gates actually selected, including S before the next route, the nominal X converting T† to T, both CNOTs and the Bell transfer. Rejection resets only the factory on its next INIT. The independent decoder accumulates the inferred changes to these signs from faults. The two contributions meet at the controller.

| Local observation | Current readout XOR | Earlier sign to include |
|---|---|---|
| Factory T | 60 Z measurements | X on F4 |
| CHECK | 31 X measurements per output | Z on F1 through F4 |
| Computer ZZ | 32 Z measurements | X on D4 and the delivered state on D5 |

The shared top sets `need_meter` low and ignores `meter` and `meter_valid`. Those ports remain only for the older detector replay. The final `out_frame` preserves the decoder correction used by the logical scorer. The `physical_frame` includes the measured byproducts and any known Z0 Z4 from the inverse branch and is the frame to carry with the outgoing physical register on successful completion. Frame bits 0–4 are X and 5–9 are Z. A nonzero frame can describe a perfectly correct output.

**Simulation boundary.** The quantum peripheral still factors the non-Clifford instrument from the open Clifford pieces. It samples the head projections, correlated CHECK and dock outcome in logical coordinates. It then selects compatible physical records by propagating a conjugate Pauli on the input being measured. [Tests](../tests/test_walk_pair_conditioning.py) verify that this changes only the desired record parity and preserves all detectors, boundary signs and fault discrepancies. Both dock continuations share their physical prefix. The discarded X read on a rejected F0 retains its open-piece distribution and is unused. This model tests adaptive control and scoring for the specified experiment. It does not simulate a complete joint Born sample of every discarded bit or gate pulses in an analog device.

### How the geometry is generated

The [microcode compiler](../php/walk_pair_micro.py) works off board for one distance and one gate vocabulary. The [Clifford pass](../php/walk_pair_stencils.py) follows the effect of X and Z at each operand of a physical gate back from the measurement equations and frame definitions. It numbers the checks around a site locally, including silent endpoints. For the 15 pieces, at most 25 local positions are necessary, including the center. The compiler interns repeated patterns, chooses physical witnesses in the decoder's tie order and preserves the separate elementary arcs for box routing.

When the filter asks for a possible fault, RTL fetches up to four elementary columns of **one gate**, XORs their check and sign bits, enumerates the surviving checks, and adds relative offsets to the current local ID. The same ordered list answers both the inverse query at any endpoint and the subset whose last endpoint is here. The directory resolves shared check IDs and clips future inverse candidates. A lookup into an unissued layout faults. For the S decision, the previously issued common prefix provides the alternate frame mapping without requiring a fresh acquisition.

This is generation from reusable compiled rules. Deriving those rules for a previously unseen circuit, selecting logical representatives and computing the upper graph's elementary arcs still happen off board. There is no runtime download of per-shot rules or expanded fault pages.

## Streaming and locality

### Report lifetimes

A report belongs to the original physical measurement even when the patch later moves or retires. FY and DY are the stationary Y sources.

| Report | Effect on the frame |
|---|---|
| Seam pair, #2697 and #2698 | Both fire at 3,905 during XX on W5–D5. At 3,919 W5 has retired. The filter toggles packet 68 by `0x0003`, changing both transfer signs. The controller reads the packet at 3,976. |
| D5, #2699 | The same comparison produces a third report. This one is forwarded at 3,919. A radius-2 box clears it at 3,967 after D5 is gone. No frame bit changes. |
| F0, #1158 | A radius-4 claim and a radius-2 claim each toggle `0x0020` in packet 24 at 1,503. Their XOR vanishes. The packet stays at `0x0108`. |

The comparison indices in `stream.forwarded` and `stream.commits` identify forwarding and retirement. Several radii can run during a single comparison stall. A one-bit tap can become available before the complete packet. The controller beats are in `rtl.passes`. For example, in the live retry the sweep at 7,743 accumulates two masks into packet 137, changing `0x0008` to `0x0118`. The controller reads the full packet at 7,904.

The hierarchy trace distinguishes a solver win from a committed correction. A win may be provisional or already paid. The first visit to a component starts from a hit’s current root. At cell reduction or after a winning vote the solver traverses again from the minimum vertex. The correction is the symmetric difference of the second-pass predecessor paths, plus the one-ended boundary edge at the chosen exit when needed. Shared edges can cancel. These paths update packets without adding physical Pauli gates to the circuit.

### Why #1158 reaches radius 4

In the earlier retry, call #1158, #1161, #1164 and #1165 **A, B, C and D**. A and B fire at comparison 1,444, C and D at 1,445. A sits at x = 0, just across the wrap from the others. **A can reach a boundary at radius 2. It advances because of a split vote.**

The hierarchy first solves this group at 1,455. That sweep can charge only groups whose earliest hit falls between 1,385 and 1,400 inclusive, so both wins are provisional. The sweep at 1,503 owns comparisons 1,433 through 1,448 and solves the group again. The clocks below count from that sweep’s `SEAL`. Centers use (comparison, lab x, lab y).

| Clock | What the RTL does |
|---:|---|
| +32,378 | Start radius 2. Four slots each try 64 centers. Skipping 94 duplicates leaves 162 boxes, of which 146 make valid offers. All 64 boxes containing A are valid. |
| +34,266 | ABD at (1444, 110, 0) displaces the earlier AB offer. Each hit prefers a larger group, then the lexicographically smaller center. |
| +45,628 | BCD at (1444, 106, 0) ties ABD on size and wins on x. B and D switch sides. C also chooses BCD. A still votes for ABD, which now lacks unanimity. |
| +60,422 to +60,665 | Forward A, then close BCD. The second breadth-first search connects B to D via (1444, 108, 0). C uses a one-ended edge to the boundary, contributing `0x0020`. |
| +91,438 to +120,763 | At radius 4 only A remains. All 64 offers are valid. The winning box at (1442, 0, −4) visits just A on each pass. Its boundary edge contributes `0x0020` too. |
| +120,781 and +120,789 | The window reports the radius-2 and radius-4 masks for packet 24. They cancel under XOR, leaving the packet at `0x0108`. |

One of the three largest radius-4 trials visits 168 vertices, yet loses to the earlier choice. The winning exit is directly at A. The radius describes the search region. The resulting path can be much shorter.

### Storage and processing

1. At a lap boundary each [local directory](../rtl/walk_pair_grid.sv) selects its next template. The comparator scans 256 slots per sector using the issued instructions. Only nonzero results enter the sector queues. Each sector verifies the time and position of a new report.
2. Sectors S0 through S3 own lab columns 0–13, 14–27, 28–41 and 42–55. Each new hit stays at home and goes at most one hop in each direction, including the wrap. Each [physical filter](../rtl/walk_pair_window_filter.sv) needs 12 extra columns per side for pairs, four for guard. On a sweep the four sectors vote concurrently over their rolling histories. A group's earliest member in time, x, y and detector order selects its unique owner. Copies can vote but cannot charge the frame twice.
3. The filters sweep every 16 comparisons and at all feedback deadlines. With the paired rule a sweep through t commits groups whose first member arrived through t−12. The next sweep still needs up to 12 rows of past context, including earlier winners that can veto another proposal. The machine retains those rows where they were measured. Occupancy includes this context and the neighboring copies, so it can exceed the number of open hits.
4. Each home sector forwards its unclaimed hits once. The [rolling hierarchy](../rtl/walk_pair_window_boxes.sv) runs radii 2, 4 and 8 together. The combined lookahead is 7 + 14 + 30 = 51 rows after filtering. Past context extends equally far. At this distance that much horizontal overlap reaches the whole 56-column ring, so there is **one shared hierarchy**. It uses sector zero's geometry ports while the filters are idle. The archive records forwards and commits, including the final scoring drain.
5. Every winning mask goes to a packet accumulator once. An adaptive cut reads those accumulators directly. Before the S decision the two consumer circuits share detector equations and selector signs. The machine initially uses the discard convention. If S is chosen it reloads the descriptor directory and converts the already committed consumer mask. In the output frame the required update is Z0 Z4 precisely when X0 XOR X4 is set. [Tests](../tests/test_walk_pair_stream.py) check every physical, inverse and directed graph row through offset 80 and exercise a nonzero update.

The paired correction at t = 3,487 illustrates the distinction between eligibility and retirement. The first hit arrives at 3,464. The filter has enough information at 3,476. The next sweep ends at 3,487. Under the original rule the two-hit claim retires at 3,471. The third hit goes to the hierarchy and exits at the wrong boundary at 3,535.

## Measured work and remaining costs

| Recording | Reports | Neighbor copies | Peak in one sector (128 slots) | Forwarded | Upper peak (64 slots) | Total clocks |
|---|---:|---:|---:|---:|---:|---:|
| Live retry | 11,243 | 19,084 | 95 | 38 | 5 | 14,247,206 |
| Seam | 2,918 | 1,669 | 30 | 41 | 6 | 3,048,747 |
| Earlier retry | 5,802 | 3,310 | 29 | 55 | 7 | 5,831,671 |
| No inserted fault | 2,916 | 1,669 | 30 | 41 | 6 | 3,048,637 |
| Memory failure | 883 | 494 | 15 | 4 | 2 | 2,199,124 |
| Same hits, repaired | 883 | 1,518 | 23 | 0 | 0 | 2,595,258 |

These are simulated clocks including gate issue, measurement, the comparison scan, filter work, hierarchy, control and drain. Input advances under backpressure. The live shot uses 536 sweeps. Its slowest sweep takes 103,940 clocks. The earlier retry has a 152,194-clock sweep. No physical time passes in the quantum model while the comparison enable is low. This run demonstrates bounded history and functional equivalence. It leaves continuous real-time service, queue sizing, extra noise while waiting and physical routing open. Overflow faults the job.

The live run issued **23,350,585 physical operations** including **4,499,048 M/MX readouts**. It spent 1,885,491 clocks fetching instructions and issuing gates through the last accepted bundle of each round. The final 480 ideal probes are counted separately. Decoder sweeps and issue are serialized in this prototype.

| Fixed memory | Bytes for one copy |
|---|---:|
| Shared instruction memory | 126,976 |
| Logical mask indices and vectors | 44,544 |
| Gate sequences and vectors | 338,944 |
| Comparison slots and parity logic tables | 648,264 |
| Local placements, fault rules, timing and elementary arcs | 6,309,022 |
| Total unique payload | 7,467,750 |

The last line is **7.12 MiB**. With both gate lanes and four geometry engines instantiated, the declared arrays total about **25.54 MiB** before any replication for multiple reads. This excludes writable state, including the issued-row cache, correction banks and queues. The previous [geometry image](../php/walk_pair_grid_image.py) alone took 688,092,784 bytes plus 8 MiB of wiring. Yosys checked the elaborated design structurally. The current combinational path through several table reads and the 16 parallel comparison lookups still need physical banking and pipelining. These numbers are simulation and storage costs, with no demonstrated FPGA placement or clock rate.

## Reference implementation

The [full-history machine](../rtl/walk_pair_machine.sv) and the streaming top with `SHARED=0` retain the original expanded image for differential testing. The old [detector input file](walk-pair-inputs/live.txt) belongs to that reference. The default shared top uses neither it nor the 8 MiB wiring table.

The [online sampler](../php/walk_pair_online.py) sends physical readout rows through the next cut to a persistent RTL simulator. It observes the branch to sample the next piece of the simulated quantum system. The hardware has already made the choice and takes no reply from the host. A software decoder independently checks every response. The full historical audit also runs the prior RTL implementation. Only the sampler and scorer see the hidden Pauli truth.

## Feedback and time

One pending result suffices at a time for this factory and dock cadence. The register holds four data bits, an eight-bit source identifier and a valid bit. The corrected choice goes into the existing on-device plan, whose history also lets the directory rebuild after a change of consumer arm. A valid bit and an eight-bit destination identifier protect against reuse across attempts. Missing or stale choices and disagreements with the voted controller or fresh relay values stop issue. The computer also has four program-visible bits, separate from the pending measurement register. Its [instructions](walking-pair-program.md) can condition on those bits, the latest corrected T result or the CHECK verdict.

| Live event | Store | Decide | Use at next template | Clocks from decision to setup |
|---|---:|---:|---:|---:|
| First T | 232 | 296 | 336 | 55,068 |
| First CHECK | 3,590 | 3,807 | 3,808 | 4 |
| Second CHECK | 7,510 | 7,727 | 7,728 | 4 |
| Computer S | 7,840 | 7,904 | 7,952 | 73,423 |

**The tight path is CHECK.** All eight verdicts in the original six runs have just four enabled controller clocks before the next template lookup. Those are the four WALK edges at the end of the decision comparison. The many earlier clocks while the result is held are needed for outstanding decoder work and cannot be counted as slack after the verdict. The 30 T decisions in the live run have 40 comparisons to use, spanning 32,021–107,595 simulation clocks. The dock decision has 48 comparisons. The guard policy gives T and dock eight additional comparisons each. The relay tree uses 14 comparison windows for either broadcast. CHECK stays local.

These intervals are measured from the controller’s valid output to the next conditional lap’s SETUP. The S choice also selects the interpretation of the common prefix locally during the intervening comparisons. Gate issue and decoding can stall the simulated tape. The clock counts include those stalls and do not set a physical host latency budget.

The controller consumes correction packets in chronological order. At a T or injection decision it gets only the early parity bit of the next packet. Arrival of a contradictory complete packet is a fault. Every later prefix must agree with all previously retired beats. Remaining measurements, including the last two consumer laps, determine the final return frame. A rejected attempt clears the factory state while preserving the data register. Exhausting the selected attempt limit terminates the request without a consumer.

The [transaction format](../php/walk_pair_control.py) separates the off-board program from internal decoder traffic. The streaming receiver reads the eight configuration bits, the computer instructions with their length and CRC, then the 112-bit CX(0,4) packet including its checksum. The frame controller uses the CX choice saved at issue for each lap. Each internal beat carries a six-bit index, a 14-bit factory or consumer correction, a ten-bit computer correction, four raw measurement bits and one early ZZ correction. With valid low, the frame holds. The ten-bit output packs X0 through X4 in bits 0–4 and Z0 through Z4 in bits 5–9.

| Beat, starting at zero | Additional input or effect |
|---|---|
| 0–31 | Retire factory and computer corrections. Odd beats 1 through 29 also decide the next T branch. |
| 32 | Take the four CHECK taps, with F1 in the low bit. The next PORT can condition the CNOT on this verdict. |
| 33–34 | Finish the wait and release or retire F0. After a rejection restart at index 0 or report exhaustion. On delivery, consume the dock parity and decide S. |
| 35 | Retire the combined two-lap consumer correction and return the five-wire frame. |

The trace samples every fourth enabled edge of a 56-edge tree transmission. The 98 nodes include 80 active physical taps. The station sequencer checks agreement before using the value. The recorded wave is actual relay state, with an illustrative ratio of relay clocks to comparisons. The frame controller has voted storage and the serial program has a CRC. The instruction memory, program counter and four program bits have no runtime redundancy. The new parity accumulators and byproduct registers share the same reliability assumption as the sequencer, corrections, geometry and clock. The validity checks cannot detect every common input error. Physical replication, memory implementation, uninterrupted measurement service and queue sizing remain separate hardware work. No frequency, FPGA fit, sustainable throughput or fault-tolerance claim follows from these tests.

## Equivalence checks

The [sampling pass](../php/walk_pair_rtl.py) runs the RTL decoder and controller at each decision while Python simulates the quantum circuit. The five earlier shots fix the original branch-conditioned noise and reconstruct compatible physical records in that convention. These are **matched replays**. The seed-4024 experiment instead samples raw factory head measurements, contracts the raw four-check distribution and asks the controller which continuation to sample. The computer uses the common prefix of the two consumer branches. The simulator keeps the hidden Pauli truth for sampling and scoring. The hardware receives neither that truth nor ideal measurement outcomes.

| Recording | Filter | Laps | Hits | Filter claims | Radius 2 / 4 wins | Corrected checks | Final F |
|---|---|---:|---:|---:|---:|---|---:|
| Live | Pairs | 72 | 11,243 | 4,657 | 22 / 0 | 0100 → 0000 | 1 |
| Seam fault | Guard | 37 | 2,918 | 1,218 | 21 / 0 | 0000 | 1 |
| Earlier retry | Guard | 72 | 5,802 | 2,409 | 32 / 1 | 1011 → 0000 | 1 |
| No inserted fault | Guard | 37 | 2,916 | 1,217 | 21 / 0 | 0000 | 1 |
| Memory failure | Guard | 37 | 883 | 369 | 3 / 0 | 0000 | 0 |
| Same hits, repaired | Pairs | 37 | 883 | 369 | 0 / 0 | 0000 | 1 |

The [gate test](../tests/test_walk_pair_gates.py) checks all 2,440,208 emitted operations in the vocabulary under stalls. The [comparator test](../tests/test_walk_pair_parities.py) covers 1,919 rows including exit checks. The [stencil differential test](../tests/test_walk_pair_stencil.py) compares all 410,910 positions and 41,771,119 ordered entries against the independent expanded image. These include 7,561,138 anchored signatures, 24,456,663 inverse entries, 7,724,978 neighbors and 2,028,340 directed arcs. It also exercises the late S remap and a rejected lookup beyond the issued prefix.

A [signed flow test](../tests/test_walk_pair_logical.py) checks all 15 templates against their Clifford gates with the injected T leg left open. It includes the minus sign from pulling X back through S on both affected output equations. At every lap end an independent Stim measurement converter [checks both accumulated words](../php/walk_pair_terms.py) against the serialized physical records. The [stream test](../tests/test_walk_pair_stream.py) changes the first T projection and supplies just three laps. The detector stream stays identical while the RTL maps the other surgery arm. A [separate byproduct test](../tests/test_walk_pair_byproducts.py) checks 2,592 randomized laps including retries, both S arms and stalls.

Across 292 laps the [co-simulator](../php/walk_pair_cosim.py) checks 140 decoder passes, including 134 adaptive decisions, against the software solver. The [streaming replay](../php/walk_pair_stream.py) checks each retired beat against that run, matches all 24,645 hits and 10,339 final claims and checks the [station outputs](../php/walk_pair_issue.py) at all 32,704 comparisons. Patch names and surgery footprints come from the compiler. Claim times and slot occupancy come from streaming RTL. The original lookahead estimates remain in the archive for comparison. The fresh closed-loop execution matches the saved replay on every sweep, occupancy sample and commit. Independent contraction of the [five-qubit operation](walking-pair-consumer.md) using the RTL output frame reproduces each original score, including the logical Z on D0 in the known failing shot. All six runs end with zero pending syndrome.

[Machine tests](../tests/test_walk_pair_machine.py) exercise exhaustion, retries, raw ID permutation, cancellation across a template boundary and an extra detector present only in the later S arm. That report must leave all earlier decisions unchanged. The [port tests](../tests/test_walk_pair_grid_directory.py) compare shared vertices across direct delivery and retries.

No recorded run needs a radius-8 winner. A [separate test](../tests/test_walk_pair_boxes.py) forces a signed path to that level and checks a permanently unmatched detector. The [filter tests](../tests/test_walk_pair_filter_rtl.py) include a shared check absent from the syndrome. The [control tests](../tests/test_walk_pair_control.py) include stalls, single-lane corruption, inconsistent early signs and exhaustion. The [integration tests](../tests/test_walk_pair_rtl.py) also corrupt the serial packet and suppress a decision. Both stop the station simulation.

## Reproduce locally

Recreate the [alternate program records](walk-pair-variants.json) with `python -m php.walk_pair_variants`.

For machine replay, use the [walking prerequisites](walking-pair.md#checks-and-reproduction), including `GIDNEY_Y_ZIP` for the first image build. Install a C++17 compiler and Verilator or Icarus Verilog with `vvp` and `iverilog-vpi`. The machine uses Verilator when available. Set `PAIR_SIM=iverilog` to select Icarus. The full sampler and test suite also use Icarus independently.

~~~sh
python -m php.walk_pair_micro
python -m php.walk_pair_stream repair
python -m php.walk_pair_stream live --command
python -m php.walk_pair_online
~~~

The first command builds the reusable instruction memory and tables. The second checks the repair with the streaming top. The third prints a standalone command for a raw measurement replay without Python. The fourth runs fresh circuit-level noise through a persistent streaming device, then checks the archived station outputs, corrections, memory occupancy and sweep clocks. Use Verilator for long streaming runs. The reference implementation is available separately via `python -m php.walk_pair_machine repair`.

Run `python -m php.walk_pair_hierarchy` to regenerate the hierarchy archive. The [exporter](../php/walk_pair_hierarchy.py) replays all eight sensor streams with `+TRACE_BOXES`, checks their input hashes and validates ordinary outputs including sweep clocks and station pins. The [tests](../tests/test_walk_pair_hierarchy.py) independently check the search, window ownership and final masks. The passive monitor lives in the simulation bench and adds no program wire or synthesized storage.

The optional Z lines give the comparison, clock offset and a typed payload. JOB records local slots and packet owners. CELL and ROOT bound each reduction. TRY includes duplicates. VIS records each popped vertex, predecessor, path mask, pass and matching roots. EXIT records improvements to the minimum open endpoint. END closes a component. OFFER includes the rank improvement mask and provisional agreement. VOTE selects retirement or promotion, WIN queues the correction, and REPORT tests window ownership. The archive stores these events across 213 jobs and 424,972 visits. Idle clocks, individual unsuccessful adjacency checks and filter-internal cycles are outside this trace.

The [testbench](../tests/walk_pair_stream_tb.sv) prints K for [each computer instruction issue](walking-pair-program.md#wire-format), G for a completed gate lane with its operation counts and fingerprint, R for occupancy at a comparison boundary, Q for sweep timing, H for a unique detector, E for a physical claim or forward and W for a box win. A reports the two measurement accumulators at a lap end. O gives capture and decision comparisons, bare parity, incoming sign, raw result and register holding time. U gives the decision and use comparisons, destination and dispatch clocks. Y gives the byproduct and physical return frames. The final D line gives comparisons, unresolved cells, clocks, detector reports, neighbor copies, peak sector slots and peak hierarchy slots. In `walk-pair-rtl.json`, `rtl.stream.logical.meters` follows the controller events in order. The array entry `rtl.stream.commits[i]` gives the retirement comparison for `boxes[i]`. Each `issue.rounds` entry contains the factory gate and measurement counts, the same two counts for the computer, then elapsed issue clocks. Each `terms` entry gives a hit’s operands in time, layer, basis, physical x, physical y and bit order. Each `resident` entry lists sectors 0 through 3 followed by the upper engine. A `sweeps` entry contains the cutoff, total clocks, four concurrent filter times and box time.

For fresh quantum draws, the comparison shots use the original [software fixtures](walk-pair-traces.json). Stim sampling can depend on vector width and version. Regeneration stops on a mismatch.

~~~sh
python -m php.walk_pair_rtl
python -m unittest discover -s tests -p 'test_walk_pair*.py'
~~~

`python -m php.walk_pair_rtl --only live` stages one trace and its unstitched input log in `build/pair/rtl`. With all six staged, `python -m php.walk_pair_rtl --publish` runs the integrated top on each, checks the results, checks the online trace against the physical readout replay, writes the inputs and archive. To rerun only the six streaming replays against the existing archive, use `python -m php.walk_pair_stream --publish`.
