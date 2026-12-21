# Three merges with one running decoder

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

The [next experiment](walking-dual.md) carries both Pauli frames through moving CNOTs, SWAPs and the full adaptive 15-to-1 job.

[Physical circuit](../php/walk_sequence.py) · [Decoder](../php/walk_carry.py) · [SystemVerilog](../rtl/walk_carry.sv.in) · [Previous hook study](walking-hooks.md)

**B can change partners while a decoder charge from the previous operation is still moving.** We measured AB, BC, then AB again on three resident patches. Each letter denotes one logical qubit. Each measurement is a product of two logical Zs. The data patches keep walking. Only bridge data and syndrome ancillas are initialized and retired during the run.

The running implementation turns raw measurements into irrevocable ZZ bits, carries the patch corrections through the splits, and reuses the result registers. It also drives a [GHZ preparation](#an-algorithm-with-random-branches) with four possible measurement branches. The circuit still has a precompiled schedule. Its data-dependent outputs are Pauli frames. The [factory extension](walking-dual.md) adds adaptive gates and continuous distillation.

## One surviving charge

The [recorded example](walk-carry-trace.json) uses d = 7. Bit 1 denotes eigenvalue −1. Time is the comparison round index, starting at zero.

| t | What happens |
|---:|---|
| 10 | One idle X fault hits B. |
| 16 | The first AB merge begins. |
| 29 | Three adjacent idle X faults in B cancel all but one detector endpoint. |
| 31 | The two-tick front promotes that charge to the upper automaton. |
| 32 | BC begins. The charge in B survives. |
| 46 | An idle X fault hits A. |
| 48 | AB begins again. Its new correction starts from the two previous patch bits, 0 ⊕ 1. The old hit from round 46 retires on this clock and changes the provisional correction to 0. All three results are pending. |
| 49 | The first AB commits to 1. |
| 61 | The charge from B finally exits. It changes the **third** correction to 1. The first decision stays fixed. |
| 65, 81 | BC and the repeated AB both commit to 1. |
| 87 | Terminal Z readout. The corrected outputs are 0, 1, 0, agreeing with the hidden input signs. |

This is a deliberately chosen five-fault example. The [trace generator](../php/walk_carry_demo.py) injects physical Xs during the preceding measurement layers and samples actual Stim reports. The decoder receives no fault locations, labels or future measurements. The demonstration includes enough ordinary walking after the last merge for all three decisions to precede the readout.

## Where does the surgery happen?

One pitch takes 2d+2 comparison rounds. The circumference is four pitches. The three resident patches and one empty slot advance by half a data-qubit spacing horizontally each round. The vertical step alternates. The bridge between slots i and i+1 starts at horizontal coordinate

    x = (i × pitch + 2d + 1 + start) mod circumference.

For d = 7 the following are distinct programs. The first two need multiple launch positions.

| Program | Merge starts | Bridge x at launch | Decision clocks |
|---|---|---|---|
| Immediate handoff | 16, 23, 30 | 31, 54, 45 | 49, 56, 63 |
| One pitch apart | 16, 32, 48 | 31, 63, 63 | 49, 65, 81 |
| One fixed station | 16, 64, 80 | 31, 31, 31 | 49, 97, 113 |

**One station is sufficient.** The wait for the next pair is three pitches going from AB to BC and one pitch coming back. The [fixed-station test](../tests/test_walk_sequence.py) compares the three complete merged gate blocks at d = 5, including the physical wire identities. Each bridge walks for d rounds from the same launch point. A station here includes the region swept out by those rounds. No continuing data patch is read out at the handoff.

### Quantum checks

The [distance report](walk-sequence-distance.json) covers all three spacings at d = 3, 5, 7, 9. The ideal circuit body passes seven signed Pauli flow checks per case after removing preparation and terminal readout. These check the three measured products, transport of each individual Z and transport of the surviving product XₐXᵦX𝒸.

Every one of 192 tested sign distances equals d, including the six signs at the three progressively longer cuts (one, two, then three), the Z-to-Z readout trial, the X product and three random-result consistency signs. Each minimum uses the [physical projection and witness replay](walking-hooks.md#why-these-minima-are-sharp-for-the-tested-circuits) from the hook study. There is no assertion about arbitrary spacings or all distances. The long AB₁ ⊕ AB₂ relation is available for scoring. We did not supply it as an extra nonlocal detector.

## How to carry a correction

The [raw meter](../php/walk_carry_meter.py) keeps one previous physical report vector. The new vector and the previous one suffice to compute the comparisons. A separate running XOR per patch captures the transport of the logical Z representative. At launch the meter reads the two old patch values, adds the left patch's facing-edge adjustment from the preceding checks and the new seam readings, then updates the patch registers for the current round. The compiler checks that each launch adjustment needs at most those two rounds.

The [local decoder](../php/walk_carry.py) uses the circuit edges and hints from the previous two-tick rule. A promoted Z charge enters a strip of three patches. The two staggered columns at each seam fold into one only at promotion. The four upper layers see the geometry with delays 4, 10, 18 and 34 at d = 7. In each layer an outgoing seam is retired before the new partner takes over. Its charges reach the post-split boundary and its attraction messages are cleared. All other messages, ages, charges and clock phases persist.

### Finite result storage

For clarity, the compiler first labels each detector and boundary with the complete list of observables it affects. The gauge has a useful property. An exit at interface i, counting the left exterior as zero, flips the terminal corrections for patches strictly to its left. It also affects the still relevant parity measurements at i. Taking the XOR of the two terminal correction bits on either side isolates that interface.

* **Before a merge**, the correction of its future parity is the XOR of its two patch corrections. There is no need to allocate a new register until launch.
* **On launch**, copy that XOR before processing the new round. Accumulate later changes to the pending parity and to the evolving patch frames separately.
* **After the deadline**, every layer has stopped using the old inner boundary. An exit or a delayed hint cannot change that sign. Emit it and reuse the slot.

If the maximum layer delay is L and the shortest interval between launches is T, the implementation reserves ⌈(L+4)/T⌉ parity slots, with three extra clocks inside the ceiling at d = 5. The margin covers a label carried in a two-step hint. At d = 5 two different labels for the same seam can compete for one retiring hit. A stress test found that simply wrapping bit positions reversed their priority. The compiler now aligns their windows of future labels so the post-split label still wins.

The [register audit](walk-carry-audit.json) checks 183,837 mask cases including 7,455 hint competitions on three- and ten-operation schedules. It checks all allowed contributions before launch, while a result is live and after commitment, including every upper boundary. The rolling decoder also agrees with the full set of independently labeled signs on 120,000 noisy Z-input runs. Hardware register counts depend on spacing, distance and patch count. The compiled control sequence still depends on program length.

The first parity at d = 7 is available after round 49, having started at 16. This design uses later **ordinary walking reports** up to the deadline, including reports from subsequent merges. It makes one pass. It does not rerun a frozen prefix. The short distance and noise benchmarks use one pitch of walking after the last merge, so their last decision can include terminal readout. The interactive trace, six-operation experiment and GHZ run have longer tails, with every decision made before terminal readout.

## An algorithm with random branches

Start from three logical plus states. Measuring ZₐZᵦ and ZᵦZ𝒸 leaves the product XₐXᵦX𝒸 intact. Let the first two decoded bits be a and b. Track X on A if a = 1 and X on C if b = 1. This gives the three positive stabilizers of the GHZ state (|000⟩ + |111⟩)/√2. The third measurement repeats AB, so its decoded bit XOR a should be zero. C's frame update commutes with that repeat, and both frame updates commute with the X-product test.

[Preparation and physical trials](../php/walk_carry_ghz.py) · [Branch statistics](walk-carry-ghz.json) · [Frame controller](../rtl/walk_ghz.sv.in) · [RTL replays](walk-carry-ghz-rtl.json)

The first Z checks on plus inputs are random. The decoder omits those comparisons and allows an initial free time boundary. We assign the individual sign frames so they project onto the three deterministic checks ZZ ⊕ left Z ⊕ right Z. The choice of initial signs is conventional. The code checks the projection at every detector, direct boundary and short exit.

At one fixed station, the first AB decision is ready before the repeat starts. All three commitments precede readout. A separate run measures the X product because the individual Z outputs and the X product cannot be measured simultaneously. The following are failures per 5,000 trials **per basis**, counting an unfinished cleanup as a failure. The Z column includes the repeated AB check.

| d | Gate error probability | Z or repeat | X product |
|---:|---:|---:|---:|
| 5 | 0 | 0 | 0 |
| 7 | 0 | 0 | 0 |
| 5 | 0.0001 | 0 | 0 |
| 7 | 0.0001 | 0 | 0 |
| 5 | 0.001 | 86 | 127 |
| 7 | 0.001 | 207 | 243 |

At d = 7 with no faults the four branch populations were 1,214, 1,278, 1,257 and 1,251. The hardware replay selects one real raw record from each branch at each distance and tests the corrected Z outputs. It also checks that the first decoded bit arrives before the third launch. The X-product decoder in this experiment runs in software. No hardware port receives a branch label. The two stabilizer tests do not give a per-shot joint logical error rate.

## How far does the evidence go?

### Low fault counts

[Enumeration and signed-mask checks](../php/walk_carry_audit.py) · [Counts](walk-carry-audit.json)

Across the three input/readout experiments at each spacing, every projected single and every pair clears in the local front with the correct signs. No case needs an upper-layer promotion. The audit includes repeated signatures. A single clears with no retained state in three ticks, so starts at least three ticks apart are independent. We explicitly replay all closer starts. Counts below add the separate signature spaces. They are not independent physical shots.

| d | One pitch | Immediate | One station |
|---:|---:|---:|---:|
| 5 | 11,897,190 | 8,936,602 | 16,983,558 |
| 7 | 71,942,298 | 54,449,738 | 103,063,578 |

### Ordinary circuit noise

[Blinded input trials](walk-carry-trials.json) · [Sampling and matching reference](../php/walk_carry_trials.py)

Random computational-basis signs are hidden in external reference bits for scoring. Each preparation and readout has an independent flip probability p. Each CX has probability p of a uniformly random nonidentity two-qubit Pauli. Occupied idles have depolarizing probability p/10 per layer. Classical circuitry is ideal. Counts below are out of 10,000 per row at p = 0.001. A commit failure means any of the three ZZ decisions is wrong. The total also counts a wrong terminal Z or a timeout. These categories can overlap. Matching is an independent full-record reference with access to later reports.

| d | Program | Wrong commit | Unfinished | Total | Matching total |
|---:|---|---:|---:|---:|---:|
| 5 | One pitch | 86 | 0 | 136 | 60 |
| 5 | Immediate | 75 | 0 | 109 | 31 |
| 5 | Fixed station | 162 | 0 | 219 | 86 |
| 7 | One pitch | 147 | 73 | 255 | 6 |
| 7 | Immediate | 124 | 43 | 204 | 8 |
| 7 | Fixed station | 267 | 116 | 383 | 10 |

At p = 0.0001 the six Z-input rows each had zero failures in 10,000 shots. This is limited sampling. At p = 0.001 there is no observed suppression with increasing distance. The longer schedules expose more noisy locations. The evidence here is for continuous operation, exact tested circuit distances, and low-weight correction. It does not establish fault tolerance for the decoder family.

### Force register reuse at a single station

[Six-operation data](walk-carry-live.json) · [Experiment](../php/walk_carry_live.py)

The longer trial alternates AB and BC six times. At d = 7 the bridge starts at x = 31 on rounds 16, 64, 80, 128, 144 and 192. Three slots suffice. Decisions leave on 49, 97, 113, 161, 177 and 225. The final physical readout occurs on round 247. Every commitment uses only reports received by that time.

At p = 0.0001 there were zero failures in 2,500 runs per distance at d = 5 and 7. At p = 0.001 there were 117 and 215 failures, respectively. At d = 7 there were 142 trials with a wrong commitment and 75 with unfinished cleanup. Matching failed on 5 trials. The rolling and full-register versions of the same local rule agreed throughout. Reuse is working, and the local decoding rule itself still needs improvement.

## Clocked implementation

[Top-level template](../rtl/walk_carry.sv.in) · [RTL generator and testbench](../php/walk_carry_rtl.py) · [Front end](walking-surgery-rtl.md) · [Delayed automaton](walking-stack-rtl.md) · [Integrated simulations](walk-carry-rtl.json)

The generated `walk_carry` has no external matching service. It receives a parallel row of physical measurement bits, pads unused positions, and derives the detector and raw sign XORs internally. Each accepted row takes **81 enabled clocks** in the serial implementation. The front consumes 67, the upper array takes 13 and one clock commits the new frame. At a hypothetical one microsecond between measurements this would require at least 81 MHz sustained, before stalls. The first two empty promotions are real updates. After two front flushes the remaining upper-only clocks take 14 cycles each. A timeout sets `pending`.

| Signal | Meaning |
|---|---|
| `clk, rst, en` | Synchronous reset once per whole job. An inactive enable freezes state. |
| `in_valid, in_ready, reports` | Transfer when all three control conditions en, in_valid and in_ready hold. Bit 0 is the first raw measurement of this round in circuit order. |
| `zz_valid, zz` | One committed parity in program order. Consume on enabled cycles only. |
| `done, pending, z` | Terminal status and output mask in bit order A, B, C. Discard unfinished outputs. |
| `raw, frame, promoted, occupied, retired` | Observation taps used by the equivalence testbench. |

The 96-bit d = 5 and 177-bit d = 7 report buses in these instances are internal readout wiring. The program is compiled into the decoder. Those widths do not represent the number of external instruction pins. The GHZ wrapper adds a pair of frame latches and an AB repeat flag.

The integrated RTL matched all **1,660 round retirements** on 14 records, including the promoted five-fault trace, six launches with register reuse, immediate partner changes, stalled clocks, invalid inputs and a deliberately dense input that reached the cleanup deadline. Stim and the classical reference run outside the circuit. The test compares raw and correction registers, promotions, occupancy, emitted bits, terminal outputs and enabled-clock counts. The separate upper-layer tests also compare every retained charge and message age.

### Synthesis

The mapped top includes raw-report taps, the channel wiring, frame storage, four upper layers and control. It excludes the quantum device, physical routing and the small GHZ consumer. These are generic six-input LUT mappings. The longest combinational path is measured in LUT levels and does not predict a placed device's clock period.

| Instance | LUT6 | Flip-flops | Longest path |
|---|---:|---:|---:|
| [d = 5](walk-carry-synth.json) | 38,079 | 7,498 | 34 |
| [d = 7, trace schedule](walk-carry-synth-7.json) | 71,373 | 14,041 | 36 |

The first mapping produced unknown simulator values at reset. The verified recipe disables automatic ROM conversion and FSM recoding so the exported netlist preserves the explicit reset. It runs Yosys checks and replays two complete raw streams per distance through the mapped Verilog. All these results assume reliable classical logic. No placement, routing or physical timing closure was attempted.

## Reproduction

From the project root install the walk dependencies. Icarus Verilog runs the simulations. Yosys with ABC or YoWASP Yosys is required only for mapping. The generated self-contained designs have top modules `walk_carry` and `walk_ghz`.

```sh
python -m php.walk_sequence > docs/walk-sequence-distance.json
python -m php.walk_carry_demo > docs/walk-carry-trace.json
python -m php.walk_carry_audit > docs/walk-carry-audit.json
python -m php.walk_carry_trials > docs/walk-carry-trials.json
python -m php.walk_carry_live > docs/walk-carry-live.json
python -m php.walk_carry_ghz > docs/walk-carry-ghz.json
python -m php.walk_carry_ghz_rtl > docs/walk-carry-ghz-rtl.json
python -m php.walk_carry_rtl --case all > docs/walk-carry-rtl.json
python -m php.walk_carry_rtl --case base5 --synth > docs/walk-carry-synth.json
python -m php.walk_carry_rtl --case trace7 --synth > docs/walk-carry-synth-7.json
python -m unittest tests.test_walk_sequence tests.test_walk_carry tests.test_walk_carry_ghz tests.test_walk_carry_records tests.test_walk_surgery_rtl tests.test_walk_stack_rtl
```

For just the generated RTL use `python -m php.walk_carry_rtl --case all --emit-only`. Output goes under `build/walk-rtl/carry`. The GHZ simulation separately emits `build/walk-rtl/ghz5.sv` and `build/walk-rtl/ghz7.sv`.
