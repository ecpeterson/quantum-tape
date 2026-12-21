# A streaming decoder for the double tape

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

The [four-bank implementation](walking-resident.md) now selects geometry from resident tables on dispatch. The [paired filter experiments](walking-filter.md) compare the pre-stage with bypassing it on the same noisy circuits.

[Measured runs](walk-stream.json) · [Factory RTL](../rtl/walk_stream_factory.sv) · [Decoder generator](../php/walk_stream_rtl.py) · [Reference and checks](../php/walk_stream_check.py) · [Box argument](walking-box-decoder.md)

The distance-seven machine now has one decoder pipeline for the full comparison stream. A new row enters while earlier rows are still being decoded. Neither a lap boundary nor a lattice split clears the decoder. There is no matching fallback. In two 35-lap replays the hardware computed all the corrections, took all 15 early decisions and returned **1101** (valid, accept, X=0, Z=1) without inserting a lap.

Three experiments answer different questions.

* **Live feedback** starts from packed physical reports. The RTL chooses the gates. The recordings and geometry follow an expected accepted path. A different branch fails the test. The bench cannot supply a new trajectory after a divergence.
* **Circuit-level stress** starts from noisy detector rows and has an additional terminal scoring row. Here we hold the sequence of gates fixed so that every candidate sees the same errors. The RTL produces packet corrections. An offline calculation propagates packet discrepancies through the factory.
* **Hardware cost** maps the decoder engine in isolation and tests the geometry memory separately. These give clock counts and resource estimates. There is no placed-and-routed frequency measurement.

## What overlaps

A detector hit is a failed comparison at one place and time. Imagine three hits A, B, C. A small region of spacetime may explain A and B by a path of physical errors. A slightly shifted region may explain B and C. Committing both would use B twice. A rigid partition would never even try some paths that cross a partition boundary.

The [original rule](../rtl/walk_stream_arbiter.sv) considers all these regions. A valid proposal wins if its hit set contains every valid competitor sharing a hit with it. Identical sets use the earliest center. In this example AB and BC both wait for the coarser scale. If a third region can explain ABC, it wins immediately.

I also implemented a [count rule](../rtl/walk_stream_priority.sv). Each hit votes for the largest valid proposal covering it, breaking ties by a fixed key. A proposal needs every one of its votes. Even a losing proposal still competes for votes. Thus AB can win a tie and C goes forward. A valid proposal containing every hit of an isolated component still beats all its proper subsets, the property used in the [component removal argument](walking-box-decoder.md#deterministic-proof). Counting original detector IDs requires additional state. The constant-storage argument for OR and parity summaries does not directly supply those counts.

The largest improvement came from **preserving the correlations within a gate fault**. A single two-qubit error can generate three or four hits. A graph that splits it into paths can find a valid repair with the wrong sign. The [first stage](../rtl/walk_stream_channels.sv) looks up intact, nonempty fault signatures from the actual circuit. Each signature includes its packet correction. This stage uses the count rule on sets of one to four detector IDs. It has no knowledge of which fault was actually sampled. Indistinguishable signatures use a deterministic physical order. Errors with no hits are invisible.

## One row through the hardware

1. The [meter and controller](../rtl/walk_early_control.sv) compare reports. A cut check is the XOR of the previous outgoing and next incoming terms. At the first T row we retain the 240 incoming checks and use the 21 [diagonal preparation comparisons](../php/walk_wedge_rtl.py). This build takes packed measurement bits, with the first-row taps wired directly. The separate [wedge build](walking-wedge-rtl.md) tests the physical drive masks.
2. An [eight-row FIFO](../rtl/walk_stream_ingress.sv) accepts up to 400 comparisons at once. It emits the IDs of the set bits in order, then an end marker even for a quiet row. A synchronous lookup supplies lab coordinates. Two comparisons occupying the same bin remain distinct.
3. The physical stage reads the possible faults anchored at each hit's largest ID and checks that every member is present. The largest time span in the [distance-seven inventory](../php/walk_stream_channels.py) is two comparisons. A candidate touching row r can include r+2. Its last competitor can include r+4. Five rows of live slots suffice in time, subject to the slot capacity. This stage emits the undecided IDs and an end marker.
4. Each [box stage](../rtl/walk_stream_stage.sv) groups time in intervals of width b. Here b is 1 and then 2, for radii 2 and 4. A box covers four intervals in each of time, x and y. The horizontal axis wraps. A hit participates in 64 centers. On finishing interval n, hardware scans the centers with time n−1, using intervals n−3 through n. It computes a shared center only once. The last competitor of a proposal containing interval r arrives by r+6. The stage then retires r and forwards its survivors. The end of the stream flushes the tail, including a partial last interval.
5. A [geometry word](../php/walk_stream_rom.py) gives the path's XOR contribution and a component tag. Tag zero reaches a free boundary. Every other tag must occur evenly within that proposal. The [forest compiler](../php/walk_stream_forest.py) includes the tentative paths through earlier scales in each word. Only a winning proposal contributes its label, exactly once. The hardware needs no online graph traversal.
6. The [receiver](../rtl/walk_stream_receiver.sv) accumulates three rotating 14-bit packet slots. These represent adjacent laps. It copies the selected correction to the three redundant controller lanes. The decoder itself is shared. An early read takes only the T selector and leaves the packet intact for later Y and transport signs.

Each level advertises the last interval released, even for rows having zero correction. The early T read at comparison 93 requires all levels through comparison 18. Bit 10 of T+Y has no incident detector after comparison 9 in the physical or graph tables. The largest box spans eight comparisons, with no integer halo here. The full packet at comparison 49 of the next lap requires release through that lap's comparison 8 because a sign can touch the shared cut. The final cutoff is capped at real PARK comparison 6. These cutoffs are specific to these tables and scales. The bench also checks actual correction arrival against each use.

FIFO pressure and exhausted hit slots are distinct. The standalone row interface permits a producer to wait for ready. The live factory keeps measuring. A missed transfer, overflow, surviving top-level hit or late correction invalidates that job and inhibits the reply. This receiver targets the accepted path with seven PARK reports. A terminating REJECT path needs its own flush and cutoff.

## Live feedback

The [test bench](../tests/walk_stream_factory_tb.sv) drives one start pulse and 3,927 real report rows. There is no terminal probe or correction input. The [replay checker](../php/walk_stream_feedback.py) compares detector IDs and times, templates, early corrections, branch launches, all 35 raw and corrected packets, both frame components at every commit, 3,360 dock requests and the reply. The dock advances four symbols per comparison, with the controller sampling at phase 5 and the decoder accepting the row at phase 6 of 64.

The first run repeats the [six physical faults](walking-box-rtl.md#a-job-with-six-faults) of the earlier restricted decoder. All eight hits entered the same pipeline. The physical stage handled seven. One S hit went to the first box stage. The four changed packets were as follows, with laps numbered from one.

| Lap | Operation | Raw | XOR | Committed | Frame X, Z |
|---:|---|---:|---:|---:|---|
| 2 | NARROW | 817 | 32 | 785 | 17, 18 |
| 3 | T+Y | 777 | 1024 | 1801 | 24, 10 |
| 31 | T+Y | 9869 | 8192 | 1677 | 14, 0 |
| 32 | S | 1119 | 1024 | 95 | 17, 2 |

The first selector correction changes the choice from S to DUMP. The final Y correction arrives after the early T read. The second run uses [independent readout flips](../php/walk_stream_reports.py) with probability 0.0001 before PARK. Its 127 flipped reports give 217 hits. The physical stage resolves all of them. A shared check gives two equivalent placements of Z on D4. The decoder puts bit 9 on lap 31, one lap earlier than the sampled error. The intermediate Z frame differs by 16. The discrepancy cancels on lap 32. The verifier checks that intermediate frame against the batch prediction and requires the propagated selector, check and output discrepancies to vanish.

## Circuit-level stress and deadlines

[Stim inputs](../php/walk_stream_inputs.py) use independent gate draws on each slab of a prescribed 35-lap continuation, followed by PARK. Rates are p for active operations and p/10 for occupied idles. There is no extra raw-seed channel. Adjacent ideal stabilizer probes cancel at shared cuts. The terminal probe remains for scoring. The resulting stream has 3,928 rows and 956,088 possible detector IDs. Each rate uses **one** seed-42 draw.

| Gate p | Clocks per row | Input hits | After physical | After radius 2 | After radius 4 | Stall clocks | Laps with differing packets | T decisions differing after frame propagation |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0.0001 | 64 | 1,418 | 8 | 0 | 0 | 0 | 0 | None |
| 0.001 | 128 | 13,596 | 774 | 19 | 0 | 0 | 15 | 9, 10, 12, 13 |

These are the **trim_low** and **trim_high** runs using unanimity by count. The low trace has 593 winning physical proposals, with 75 singletons, 345 pairs, 47 triples and 126 quadruples. The high trace reaches all three stages. The [signature calculation](../php/walk_stream_signature.py) keeps all signed packets distinct, then propagates the discrepancies. At high noise the discrepancy at rotation 9 already calls the continuation into question. The other three numbers diagnose that same prescribed path. They cannot predict the sequence after changing the first decision. Neither row supplies an adaptive yield estimate.

Two controls isolate the role of the first stage.

* **Boxes alone, low trace.** The original containment rule left 219 hits after radius 2 and 66 hits in 53 cells after radius 4. It stalled for 16,004 clocks. Counting cleared every hit, stalled for 8,446 clocks and disagreed on 14 packets and seven T decisions. An empty syndrome can hide a sign error.
* **Physical proposals then containment.** This reproduced the successful low trace. At high noise 61 hits reached radius 4 and all cleared, with a peak of 10 slots there. I allocated 16 slots at that level. There were 13 differing packets and four selector discrepancies at rotations 9, 12, 13 and 15. This is insufficient evidence to rank the rules by accuracy. Keeping containment above the physical layer is attractive because its summary does not require an exact count.

For the two count runs the smallest margins from release to the early selector were **3,317 and 6,457 clocks**. The smallest margins to a full packet commit were **1,010 and 1,433 clocks**. This includes the one clock from measurement to row input. No extra laps were needed at those service rates.

Every dense physical page has up to 48 records. Stopping at the first padding record, with one more read in flight, reduced the high trace from 652,608 to 297,153 physical reads. At 128 clocks per row this removed all 223,204 measured stall clocks while preserving every decision. The [event model](../php/walk_stream_pressure.py) matches RTL row acceptance times, per-level releases and final drain times on the tested schedules. Its sweep holds the error sample fixed and assumes the producer can pause. These are model estimates of **input stall clocks**, excluding any new noise incurred by waiting.

| Clocks per row | 32 | 48 | 64 | 80 | 96 | 128 |
|---|---:|---:|---:|---:|---:|---:|
| Low trace | 74 | 0 | 0 | 0 | 0 | 0 |
| High trace | 228,111 | 170,101 | 112,570 | 57,552 | 15,588 | 0 |

## Cost and limits

| Count engine | Slots by stage | Peak used | LUT6 | Flip-flops | Longest LUT path |
|---|---|---|---:|---:|---:|
| Low | 20, 8, 4 | 15, 2, 0 | 12,934 | 8,117 | 22 |
| High | 56, 16, 8 | 45, 11, 3 | 33,485 | 16,897 | 22 |

I sized the stages using these workloads. The larger build was used with the standalone stress bench. The live controller uses the smaller one. At one comparison per microsecond the tested schedules would require 64 and 128 MHz. These generic Yosys/ABC mappings exclude geometry ROMs, receiver, meter, controller and routing. A 22-LUT path warrants a timing study. A separate mapped two-scale containment engine without the physical stage replayed one whole NARROW slab and reproduced packet mask 8, 37 input hits, 4 forwarded to radius 4 and none pending. Its gate-level bench initializes unused registers to concrete zeros before reset to avoid pessimistic unknown propagation through simulated LUTs.

Memory is still a significant part of this machine.

* For two individual slabs we built [actual three-read dictionary RTL](../rtl/walk_stream_dictionary.sv). It stores a pin-to-page table, 16 quartet indices per distinct page, and the words of the distinct quartets. The [exhaustive check](walk-stream-dictionary.json) compared all 7,566,336 returned words against the dense program. NARROW takes 2,119,840 payload bits in place of 118,886,400 dense bits. T+Y takes 1,127,088 in place of 108,103,680. Those tables have 14-bit labels and cover the individual slab boundaries.
* Across the distance-seven accept templates and legal joins, the physical tables have 4,094,067 records and 220,752 anchor addresses. There are 9,442 distinct pages. Relative detector addresses and local packet signs give a fixed-page estimate of 487,420,416 bits or a two-dictionary estimate of 7,716,733 bits. The compressed physical lookup and its timing remain to be implemented.
* For full jobs the simulator backs the external geometry ports sparsely. It loads all offsets at every scale and all physical candidates for each touched ID, including proposals which lose. Any unmapped read aborts. This saves simulation memory. It does not demonstrate a resident all-branch program. The physical stage currently assumes one synchronous read of a 131-bit word in one clock. Box words use a three-clock return path. The generated memories contain geometry, with no shot-dependent winner or correction bits.

This is a centralized sparse implementation. Live information has a finite time horizon, but each stage compares slots across the tape. It does not yet slide local state alongside each patch. The fixed capacities can fail as traffic grows. The [asymptotic construction](walking-box-decoder.md) uses different spacings, scales and distributed storage. Neither its proof nor these experiments establish a threshold for this particular first stage, arbitration policy and capacity. The decoder and its memory remain trusted classical circuitry ahead of the protected controller. A useful next hardware step is to implement a banked physical dictionary selected by the installed templates, then remeasure service and deadlines with that memory. Splitting this engine spatially will require agreement at boundaries before a hit can retire.

## Reproduction

Use the [factory dependencies](walking-factory.md#reproduce-the-machine), the Y archive via [GIDNEY_Y_ZIP](walking-inline.md#reproduce), Icarus Verilog and optionally Yosys with ABC. Run from the repository root. Generated sources, ROMs and logs go under build/walk-rtl/stream. The full check rebuilds the slab circuits and geometry and can take several minutes. The live fixture uses the seed-42 accepted trajectory ending in S. Different Stim builds or SIMD widths can change the random samples. The replay checks the branch list explicitly.

~~~sh
python -m unittest discover -s tests -p 'test_walk_stream_*.py'
python -m php.walk_stream_check --live-only
python -m php.walk_stream_check --synth > docs/walk-stream.json
python -m tests.test_walk_stream_dictionary build/walk-rtl/stream > docs/walk-stream-dictionary.json
~~~

The differential checks compare the complete batch solver with the rolling engine at each scale, including winner keys, surviving detector IDs, XOR labels and read counts. The mapped test uses observable ports only. Directed tests cover co-located detectors, a wrapped seam, incomplete groups, a third scale, stalled output, overflow, same-edge corrections and missed deadlines.

