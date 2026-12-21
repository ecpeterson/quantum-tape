# How long can a correction wait?

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

[Factory study](walking-machine.md) · [Three ZZ measurements](walking-hierarchy-carry.md)

**The time that matters is the last change to a bit somebody needs.** Each new comparison gets a turn while earlier defects are still moving. A physical report is immutable. We can accumulate terms of a correlator in separate registers and delay publishing the XOR. An earlier gate's Pauli correction can also be propagated through a later Clifford. When a choice of physical operation depends on the XOR, the answer has to reach the controller before dispatch.

## Start with the failure on a stationary code

[Physical injections and controls](walking-timer-origin.md) reproduce the bad four-update schedule with no rotation or motion. In the simplest version, bypass the filter and leave one isolated endpoint a step from each open boundary. At local time 6 the next push is five ticks away. Promotion takes four ticks. After two more ticks of travel to a half-speed parent, the local time is 6 again. Eventually the endpoints become close on a small grid, pair across the patch and give the wrong logical sign. With our filter it takes two adjacent data errors at each end to leave the corresponding survivors.

The practical lesson from [Selub, Bhardwaj and Lake §§7.3–7.4](https://arxiv.org/pdf/2609.11457v2#page=90) is to arrange local erasure before promotion and to keep independent clusters separated over that time span. The argument allows sufficiently large scale factors and residence times. Our factor of two and ten-update timer combine spatial coarsening with the numerical movement rule. Ten eliminates the mechanism of missing every outward push. Increasing to twenty helps isolated endpoints leave the fine grid at d = 33, but worsens the count of wrong phases at d = 17. Neither the paper's numerical parameters nor our small grids come with a guarantee for these circuits.

For the specific isolated top-row pair, [a two-level argument](walking-timer-origin.md#why-this-particular-family-stops-failing) explains why ten updates work at all odd distances from 33 onward, independent of launch phase.

## A delayed correction in two experiments

**Moving surgery.** The [three-patch experiment](walking-hierarchy-carry.md) explicitly changes the seam geometry on each scale. AB, BC and AB launch at ticks 16, 32 and 48, and results are final at 57, 73 and 89. An endpoint created on B at tick 29 survives two releases. Its exit at tick 84 changes the still-open second AB and A's running frame. The first AB and BC can never receive this term, because this level has advanced beyond their incoming boundaries. The three operations are independent at issue.

The release experiment tested raw records against a second calculation that retained a separate parity bit for every surgery through the end. There were no disagreements in 40,960 shots. Both calculations use the same decoding rule. On the one-pitch d = 7 schedule at p = 0.001, 61 of 4,096 shots had at least one wrong ZZ compared with the actual input signs. Correct bookkeeping and reliable decoding are separate tests.

**The adaptive T gate.** The [factory implementation](../php/walk_hierarchy_factory.py) handles both Pauli axes, CNOT, SWAP, Y preparation, injection and retirement. It uses the same timed grids with a different way to represent the boundaries, described below. Here is [an isolated fault probe](../php/walk_hierarchy_decision.py) using the live clock phase at the first T. Two X faults on occupied idles at sites (63, 1) and (65, 1) after comparison 110 of SWAP3 leave one detection at vertex 28156 and an X₄ on the output. All other locations are quiet. Times are relative to T's first comparison.

| Offset | What happens |
|---:|---|
| −2 | The SWAP3 detector fires. |
| 0 | The filter passes its remaining endpoint to the fine grid. Its possible correction is X₄. |
| +2 | The first T row reaches the grid. If the endpoint exits on the right it must now toggle both outgoing X₄ and T's measured parity a. |
| +7 | The SWAP3 packet closes with no change. The unresolved term lives in T. |
| +12 | The parent takes the endpoint. |
| +30 | Its right exit toggles bits 4 and 10 of the T correction, word 1040. |
| +119 | The T packet closes after seven comparisons of the following lap. |

FIX consumes **incoming X₄ XOR corrected a**. The X₄ change in the T packet is outgoing. It cannot cancel the change to a in this decision. Omitting the unresolved term would exchange S and DUMP. All fifteen T phases give the same correction, with exit offsets 14, 18, 22, 26 or 30. The probe holds the prefix quiet and tests the sign change conditional on the same raw parity. It is separate from the five noisy tours.

## How far apart do the stations have to be?

[Decision support and phase table](walk-hierarchy-decision.json) · [Timing calculation](../php/walk_hierarchy_decision.py) · [Actual XORs and earlier service measurements](walking-dependencies.md)

There are fifteen T choices and one CHECK choice. The 75 routing gates have no sign-dependent trigger. Their frame contributions can propagate. A handoff also needs a convention for the survivor's frame and any corrections in flight. The Y sign can change an S byproduct, while the physical Y patch must be ready at the dock.

For the specific factory decoder every remaining choice carries a bit mask. New charges that can toggle a particular decision stop arriving early even as unrelated charges keep coming. For T the last possible detector row with such a choice is 14, and for CHECK it is 6. Transfers into those masks occur at +2. The calculation also checks the labels on direct edges, two-hop hints and the deterministic part of a promoted correction. Those contributions end by +13 and +10, respectively.

Each mask has its own hierarchy. After its last input the [closed-grid deadline](walking-hierarchy.md) applies to that mask. Add the two filter ticks, expiry and transit at each timed scale, align to the next parent firing, and take the first final-grid push strictly after the last intake. At d = 7 the possible last update bounds for T across the tour are **+60, +68, +76, +84 and +92**. CHECK has bound **+52**. These are deadlines for this rule's output to stop changing. A wrong answer can be perfectly punctual.

One pitch is 16 comparisons and a lap W is 112. If G comparisons separate the starts of T and FIX, the current broadcast needs 62 comparisons of lead and the frame path needs two edges before dispatch. An update at the end of tick u is available for capture at u + 1. Thus G must be at least u + 65, plus any unbudgeted communication delay.

| d = 7 schedule | Capture | Dispatch | Action starts | Margin from the latest bounded T answer |
|---|---:|---:|---:|---:|
| One lap, hypothetical | 48 | 50 | 112 | −45 |
| Ten pitches, hypothetical | 96 | 98 | 160 | 3 |
| Two-lap tour | 160 | 162 | 224 | 67 |

A separate decision wire could use this margin. The present implementation delivers the whole packet at +119, leaving **41** comparison periods to capture. The current 124 laps already include one protected wait with Y production after each T and another wait after CHECK. No further wait was needed in the comparison model. The shorter spacings illustrate the deadline with the same phases and lead. They do not implement a shorter quantum circuit or an earlier Y launch.

There is a second, independent cause of backpressure. A shared engine may accumulate unprocessed measurement rows faster than it can empty its FIFO. Replaying the [old variable service costs](walking-dependencies.md#what-generated-the-previous-holds) at 250 fast clocks per comparison and 64 waiting rows, 36 of 500 jobs missed the old schedule. Checking only real dependencies and capacity leaves seven affected jobs. Three miss a T decision and four overflow the FIFO. That counterfactual uses the old decoder. The spatial rule has a fixed input cadence in comparison units. Its complete physical clock rate and routing costs remain unknown. Extra walking still produces syndrome and adds noise.

## How the factory interprets an unfinished correction

The [signed graph](../php/walk_dual.py) comes from the circuit detector model. Ambiguous edges use a representative label. The filter checks one- and two-edge pairs and direct boundary exits, with signed hints, on a rolling three-row neighborhood. The upper layers have no fixed-radius search and no matching fallback.

1. The [static compiler](../php/walk_parity_atlas.py) works inside each gate template. It assigns a potential φ to each detector, verifying φ(u) XOR φ(v) equals the correction on each internal edge. A boundary edge out of v with correction m has label φ(v) XOR m. Reaching any boundary with that label gives the same correction for a fixed starting detector.
2. From a detector v, keep the nearest two distinct labels A and B by graph distance. Apply φ(v) XOR A and carry M = A XOR B. A single possible label is final. Where there are more than two, this projection deliberately loses alternatives. Static distances set the grid column in proportion to distance from each side. A compressed transverse coordinate comes from the walking patch. Only configuration uses the distance searches.
3. Equal masks share a grid. Collocated charges combine by XOR. A left exit adds zero, a right exit adds M. The three grids per active mask at d = 7 are 6 × 4, 4 × 2 and 2 × 1, with strides 1, 2 and 4. The last grid has no promotion timer. This is a projection of an irregular signed graph. Its distances and transverse neighborhoods need not preserve the physical geometry.
4. At the first successor row to leave the filter, the entire outstanding correction changes its meaning under the next gate. The grid retains its messages, ages, charges, promotion pipes and inbox. An X₂ pending at lap 99 gains an X₁ through CNOT at +2. A right exit toggles both at +28. A Y sign becomes Z₄ if consumed by S and disappears on DUMP. If two masks become identical, their charges and pending arrivals combine by XOR and the younger messages take precedence.
5. The decoder rotates two 14-bit packet registers after d successor comparisons. Earlier reports never need replay. A comparison can simultaneously finish terms for the retiring packet and add terms to its successor. Pending grids travel logically with the state. Physical placement, routing between grids and local reductions for this mixed geometry are open.

The [handoff audit](walking-atlas-align.md) caught a reversal of the two boundary choices between CNOTs. Aligning the charts repairs a known three-fault route at d = 5 and 7. At d = 7 both choices agree on 9,592 comparable edges. All 10,968 examined edges allow at least one common controller outcome. This last count includes 33 edges where the packets themselves differ. During S, bit 9 and bit 10 both toggle outgoing Z₄. During T, bit 10 decides the next operation. The [tests](../tests/test_walk_hierarchy_factory.py) exercise that distinction in software and check the S identity in the frame RTL. The existence of a consistent completion leaves open whether the decoder selects it.

The explicit ZZ seams and this two-choice projection are two adaptations. [Selub, Bhardwaj and Lake §8.3](https://arxiv.org/pdf/2609.11457v2#page=103) describe a hierarchical surgery construction with staged changes of geometry and separate parity terms. The mixed factory projection does not implement all those rules. Its performance and the locality of the interconnect need independent tests.

## What ran

[Five RTL transcripts](walk-hierarchy-demo.json) · [Adaptive trials](walk-hierarchy-factory-trials.json) · [Noise and state model](walking-noise.md)

One high DIN sample launches the resident program. The simulated RTL issues each command, takes the physical reports, constructs the detector rows, applies corrections, updates both frames, chooses S or DUMP and returns four bits for done, accept, X₀ and Z₀. The [Python decoder](../php/walk_hierarchy_factory.py) supplies corrections to [Icarus](../php/walk_frame_trace.py) one packet at a time from that stream. The simulator pauses to do that work. Only the closed single-sector memory has [connected spatial decoder RTL](walking-hierarchy.md). The earlier [all-RTL factory](walking-service.md) uses a different decoder.

Each recording comes from an adaptive simulation taking its own decoded branches. Raw replay checks the physical detector bits, all signs, frame states, instructions, hierarchy events through handoff and the serial response. A released patch has seven noisy receiver comparisons before handoff. The extra ideal closing comparison used for scoring stays outside control.

| Selected recording | Gate p | Detector hits | Filter promotions | Nonempty top updates | DOUT |
|---|---:|---:|---:|---:|---|
| 41271, CNOT | 0.001 | 48,339 | 56 | 16 | 1000 |
| 821, acceptance | 0.0001 | 4,950 | 0 | 0 | 1111 |
| 41270, SWAP | 0.001 | 48,573 | 51 | 6 | 1000 |
| 41272 | 0.00035 | 17,284 | 9 | 1 | 1000 |
| 41273, accepted with a pending X₂ crossing SWAP | 0.0003 | 14,603 | 4 | 0 | 1100 |

The five recordings illustrate particular behaviors. Both accepted recordings have unit simulated fidelity. For rates use the separate **96 attempts per row** below. Occupied idle depolarization is p/10 per layer. Each raw T has an additional independent Z probability of 0.001. Classical operations are noiseless. Quantum samples retain correlated circuit faults. The [logical simulator](../php/walk_logical.py) follows the actual chosen path and scores the released state, including partial fidelity, after correcting the receiver.

| Gate p | Accepted | Unit fidelity | Mean accepted infidelity | Filter promotions | Top updates | Live grid at packet closure |
|---|---:|---:|---:|---:|---:|---:|
| 0.0001 | 90 / 96 | 90 / 90 | 0 | 35 | 0 | 6 / 11,904 |
| 0.001 | 2 / 96 | 1 / 2 | 0.25 | 4,925 | 1,390 | 1,158 / 11,904 |

The low-rate row barely exercises the hierarchy. The high-rate row gives poor yield and one accepted state with fidelity 0.5. These are small operational tests. They do not demonstrate a threshold, output error suppression or a hardware clock frequency.

## Reproduce

Use the [walking environment](walking-factory.md#reproduce-the-machine), the [Y circuits](walking-inline.md#reproduce), a C++17 compiler and Icarus Verilog. From the project root run

~~~sh
python -m php.walk_timer_origin > docs/walk-timer-origin.json
python -m php.walk_hierarchy_carry
python -m php.walk_atlas_align > docs/walk-atlas-align.json
python -m php.walk_hierarchy_decision
python -m php.walk_hierarchy_trials_factory
python -m php.walk_hierarchy_demo
python -m unittest tests.test_walk_hierarchy_factory tests.test_walk_hierarchy_carry tests.test_walk_hierarchy tests.test_walk_dependencies tests.test_walk_timer_origin tests.test_walk_atlas_align
~~~

To try a fresh recording separately, run

~~~sh
python -m php.walk_noisy --decoder hierarchy -d 7 --shots 1 --seed 41273 --p 0.0003 --raw --save build/my-run.json
python -m php.walk_blind build/my-run.json
python -m php.walk_frame_trace build/my-run.json
~~~
