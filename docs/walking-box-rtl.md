# The revised walking decoder in hardware

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

The [streaming implementation](walking-stream.md) supersedes these fixed input regions. It accepts full comparison rows, arbitrates across time windows and measures the cost of the backlog.

[Factory RTL](../rtl/walk_box_factory.sv) · [Factory replay](walk-box-feedback.json) · [Tile results](walk-box-rtl.json) · [T station](walking-wedge-rtl.md) · [Fault-tolerance argument](walking-box-decoder.md)

**The revised decoder can drive the 35-lap controller through actual faults.** The first hardware build covers selected detector inputs on the distance-seven tape. Every comparison passes through a guard. A hit outside the implemented regions or a residual syndrome after the largest box invalidates the job and suppresses the serial reply. The clock continues running. A consumer must discard the job on fault, even if frame_done is high. The guard cannot identify a silent error or a bad choice of lift.

This is a way to bring up the hardware incrementally. With general circuit noise the uncovered area will cause many discards. The earlier [full recordings](walking-machine.md) still show the previous decoder and resets.

## A job with six faults

[The replay](../php/walk_box_feedback.py) supplies one start bit, the clock and reset, and the measured bits from the device. The RTL computes its own corrections, decisions, seam requests and frame. The 507-bit packed report bus is internal to this model of the machine. There are no host correction words or per-lap program inputs. We use the existing three control lanes and protected multicast, with a shared, trusted decoder feeding the lanes. The new decoder and its guard have no independent classical fault protection.

The [physical fixture](../php/walk_box_job.py) follows all five patches, the revised diagonal resets and the Y circuit. Stim supplies the Clifford measurement trajectory and a separate 32-amplitude calculation supplies the distillation phases at CHECK. To replay an adaptive circuit we precompute reports assuming the ideal corrected branch. The verifier checks every selected template and all 15 early decisions against that continuation. It checks all 35 raw and corrected packets, both frames at every commit, the 3,360 seam requests and the reply. A wrong branch makes the replay fail. It would require a different continuation to model what happened afterward.

In the combined run we disturb three locations during the first NARROW, one selector report at the first T, then two reports straddling the final Y and S. Lap numbers here start at one. Comparison and bit numbers start at zero.

| Lap | Active operation | Raw packet | XOR from RTL | Committed | Frame (X, Z) |
|---:|---|---:|---:|---:|---|
| 2 | NARROW | 817 | 32 | 785 | (17, 18) |
| 3 | T+Y | 777 | 1024 | 1801 | (24, 10) |
| 31 | T+Y | 9869 | 8192 | 1677 | (14, 0) |
| 32 | S | 1119 | 1024 | 95 | (17, 2) |

* **Promotion.** The [routing faults](../php/walk_box_route_fault.py) give detectors 1496, 2088 and 2663. All 144 nonempty proposals at radius 2 can route their own hits. None contains all the hits of all overlapping valid competitors. They commit zero and forward all three cells. At radius 4 the center (6, 8, −2) wins, erases the group and commits bit 5. A fourth fault adds 3537. All four cells then survive both scales and the guard suppresses the answer.
* **Feedback.** The first T selector report is bit 279 at comparison 8. Its two hits are 2289 and 2568. With X frame 17, uncorrected packet 777 would choose S. The decoded packet 1801 chooses DUMP+NARROW. The correction is available before the decision at comparison 93.
* **Across a lap cut.** The Y readout at comparison 111 and the S readout at comparison 0 produce three hits jointly. A single 28-bit result, 16,785,408, supplies bit 13 of the old packet and bit 10 of the new one. The Y result arrives after the T selector has been used. These signs affect different operations.

Seed 42 produced the S continuation in this build. Different Stim builds can sample a final DUMP, in which case the script omits the two S-join faults. The separate joint tile test always exercises them. The clean, selector-only, combined, top-reset and retirement runs all returned **1101**, meaning valid, accept, X=0, Z=1. No scoring probe is fed to the job.

Two other checks help distinguish a working frame from an accidentally correct reply.

* A Z immediately after reset at physical wire 101 changes 85 reports. The revised first measurement sees detector 243. The RTL applies 512 to the first T packet. This particular fault is repaired. Other physical faults can produce the same hit with a different sign. The raw seed itself remains exposed.
* An old MX and a fresh RX at wire 88 on successive layers give distinct hits 8598 and 8752. The hardware applies 192 to raw 849. The resulting Z frame is 22 instead of 18 because a real Z remains on outgoing wire 72. At the next T the extra 128 in the raw packet cancels it. The two trajectories agree from that commit onward.

The second negative control flips one report at the last stationary extraction. This is outside all three implemented regions. It suppresses the response even this late.

## Timing and interfaces

The [factory wrapper](../rtl/walk_box_factory.sv) advances the [T station](../rtl/walk_wedge.sv) on phases 0 through 5 of each eight-edge comparison. It drives reset, four interaction layers and measurement in that order. The packed meter and the station sample reports on the rising edge ending phase 5. Phase 6 reads the voted comparisons. At the first T row it retains the 240 incoming comparisons and replaces the old preparation suffix with 21 actual wedge checks. The next seven parked comparisons and the first moving contraction are also monitored. The dock advances four times per comparison. The earlier four-clock packed and sixteen-clock site builds retain their original defaults.

| Tile | Inputs accepted | Issue edge | Result sampled | First use |
|---|---|---|---|---|
| NARROW | 12 comparisons in the first routing lap | 29, phase 6 | 31, phase 0 | Next lap at 49 |
| T head | 21 first checks and two selector checks per T | 9, phase 6 | 11, phase 0 | Same lap at 93 |
| Y and S | Four comparisons across a T+Y → S cut | S 1, phase 6 | S 3, phase 0 | S 49, then CHECK 49 |

Each factory tile has two scales and consumes ten enabled clocks after issue. No extra lap was needed on successful replays. The head result arrives before comparison 11 of 112. Later hits outside this tile either belong to the joint tile or invalidate the run. **This timing does not bound the latency of a full decoder.** Gathering all needed competitors, physical communication and the final sign reduction remain to be implemented for general traffic. Eight clocks here describe the interface and simulation schedule. There is no placed-and-routed frequency claim.

## Inside a tile

The [compiler](../php/walk_box_rtl.py) takes positions, signed incidence columns, allowed detector IDs, widths and radii. It never receives fault examples or desired outcomes. Each input can take either value. Vertices with no input pin still participate in paths. The compiler builds the full induced forests with halos, excludes clipped two-ended columns, and keeps genuine one-ended exits. It reduces the static connectivity and signs to parity tests and XOR wiring. Centers with identical coverage and identical tests compete on precisely the same hit sets. Only the earliest such center can win, so later copies can be removed even when their paths would differ.

The [pipeline](../rtl/walk_box_stage.sv) spends five enabled clocks per scale.

1. Form each cell's live OR, parity at each representative and tentative path label. Keep a live cell even if every parity cancels.
2. Mark pairs of live cells that occur together in a feasible proposal.
3. Reject a proposal if any marked pair connects its inside to its outside. Such a pair certifies an overlapping competitor with a hit outside the proposal.
4. Break remaining ties by earliest center. Each live cell grants the same winner as its peers in the winning proposal.
5. XOR the winning path labels and the erased cells' tentative labels into the packet. Clear just those cells. Surviving summaries enter the next scale.

The [arbiter](../rtl/walk_box_arbiter.sv) implements steps 2 through 4. A tile can accept a complete input vector every enabled clock. A blocked output freezes every stage including valid tokens. This is backpressure on **complete windows**. The factory keeps the sink ready. Pending cells at the last scale cause failure, with no matching fallback. The three-level test at radii 2, 32, 512 checks that a solved child never reappears when its parent also contains surviving children.

## Area and scope

The [test driver](../php/walk_box_check.py) checks the exact winning centers at each scale against the traced Python solver, then replays the packet words, surviving cell masks, handshake and latency after mapping. All 404 vectors across ten configurations agreed. Yosys and ABC mapped the tiles separately to generic six-input LUTs.

| Block | Input bits | LUT6 | Flip-flops | Longest path in LUTs |
|---|---:|---:|---:|---:|
| T head | 23 | 1,858 | 1,055 | 5 |
| NARROW | 12 | 486 | 430 | 5 |
| Y and S | 4 | 89 | 130 | 2 |
| Complete distance-3 PARK graph | 32 | 4,874 | 1,478 | 7 |
| Three-level synthetic chain | 7 | 115 | 195 | 2 |

The three factory tiles total 2,433 LUT6s and 1,615 flip-flops in isolation. The [T station](walking-wedge-rtl.md) adds 115 LUT6s and 108 flip-flops in a separate mapping. These figures exclude the meter, control lanes, guard, collectors, routing and replication. The 35-lap run uses RTL simulation. Only the individual tiles and station have been replayed after mapping here.

The complete small receiver is useful for checking cost and decoder mistakes. It includes the mathematical terminal port. The larger-distance receiver sweep runs in software on each distinct signed elementary column separately. It assigns no probabilities and says nothing about general gate fault combinations.

| PARK distance | Signed columns | Unresolved | Wrong sign |
|---:|---:|---:|---:|
| 3 | 66 | 0 | 9 |
| 5 | 330 | 0 | 25 |
| 7 | 938 | 0 | 0 |
| 9 | 2,034 | 0 | 0 |

For example, at d=3 detector 10 can exit with label zero. The earliest winning center (0, 0, 1) instead sends it along a path with label 32. Both paths reproduce the detector, and their difference changes the logical sign. The [asymptotic proof](walking-box-decoder.md) only makes path choices interchangeable inside sufficiently small correctable regions. The small physical tests use radii 2 and 4 in the unstretched lab bins. They are engineering examples outside the proof's quantitative regime.

The 32-input receiver illustrates the area problem. A separate copy of this parallel circuit for every spacetime window would be expensive. The [streaming build](walking-stream.md) reuses proposal logic and arbitrates with neighbors across window boundaries. Independent tiles accepting arbitrary disjoint pieces of the same noisy stream could give the wrong winners.

## Reproduction

Use the [walking dependencies](../requirements-walk.txt), Icarus, and Yosys with ABC for mapping. Generated Verilog, test vectors and logs go under build/walk-rtl/boxes. Omitting the synthesis switch runs the functional tile tests only.

~~~sh
python -m php.walk_box_check --synth > docs/walk-box-rtl.json
python -m php.walk_wedge_rtl --synth > docs/walk-wedge-rtl.json
python -m php.walk_box_feedback > docs/walk-box-feedback.json
python -m unittest tests.test_walk_box_rtl tests.test_walk_box_arbiter \
  tests.test_walk_box_cases tests.test_walk_box_job tests.test_walk_wedge_rtl \
  tests.test_walk_box_decoder tests.test_walk_box_differential \
  tests.test_walk_early_actuator tests.test_walk_early_control
~~~
