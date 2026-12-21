# Hooks and moving ZZ surgery

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

[Earlier memory tests](walking-bottom.md) · [Moving head](walking-ring.md) · [Raw meter](../php/walk_surgery_meter.py)

The [continuous surgery experiment](walking-carry.md) carries this state
through changes of partner and tests the clocked hardware implementation.

**Keep the walking CNOT order. Spend the full d rounds on the merge.** In the tested circuits every native logical channel retained distance d. An exchange of two commuting CNOT layers preserved the noiseless computation and almost halved the ZZ distance. This makes gate order a property to check whenever the quantum schedule changes.

The modified decoder now follows a moving pair through separate operation, merge, split and separate operation again. It can also commit to ZZ using only reports available at the end of the merge. Every tested one- and two-fault input decodes correctly for d = 5, 7, 9. There are still three-fault failures, including examples involving only preparation errors. The evidence supports keeping this quantum gadget and continuing work on its decoder. It does **not** establish a threshold.

## What counts as a hook?

In a conventional X check, the auxiliary qubit controls several CNOTs. An X on that control after the second gate can copy to the two remaining data targets. The dual example is a Z on a target. Each costs one fault. A sequence of such pairs along the logical direction can take only about half as many faults as the corresponding data-error string. Changing the order of the checks' interactions can make the pairs harmless for distance.

There are general scheduling proposals for regular surface-code tiles. [Hirai et al.](https://arxiv.org/abs/2603.01628) interleave Z and X checks in four CNOT layers. [Kishony and Fowler](https://arxiv.org/abs/2602.09099) orient the hooks diagonally. The moving circuit has different input and output checks, site roles and sign transport. Applying a regular-tile schedule here would require rechecking those constraints. [McEwen, Bacon and Gidney, §5](https://arxiv.org/pdf/2302.02192#page=28) already considered graph distance and hooks in designing the moving boundaries.

[Beverland, Huang and Kliuchnikov, §IV](https://arxiv.org/pdf/2401.12017#page=8) also give a broader definition relative to a simpler fault set. A single circuit fault whose effect needs two or more faults in that simpler model is a hook in that sense. Relative to straight report edges and same-round data edges, a displaced time edge can qualify even when the only bad physical operation was a measurement. We therefore track three quantities separately.

* **Outgoing data support** counts surviving Pauli errors at the end of the round modulo stabilizers, relative to a fixed ideal branch.
* **Fault distance** is the fewest faulty locations which can flip a selected logical sign while all detectors stay quiet. Other signs are unrestricted.
* **Decoder failure weight** is the fewest faulty locations on which a particular decoder gives a wrong or unresolved result. Those faults can leave a perfectly informative syndrome.

### A propagated pair that looks dangerous

In the d = 7 Z memory, put an X on the control just after the second-layer CX from (5,3) to (6,2). Coordinates are physical sites on the doubled grid. After the last two CX layers the X support is (3,3), (4,4), (5,3), (6,4). Two of those sites retire. The X on (5,3) commutes with its X measurement. **The X on (3,3) flips a Z measurement.**

The surviving X pair at (4,4) and (6,4) is horizontal, along the X logical direction. Its outgoing syndrome alone has checks at (3,3) and (7,3). The flipped record reverses the transported sign at (3,3) and contributes an earlier detection at (4,4). The actual detectors are D17 and D36, only one column apart after undoing the motion. Dropping the transported sign would misdiagnose this gate.

The [propagation scan](walk-hook-trace.json) checks both CSS components and both steps of the gait at d = 7 on the square and inside a fully merged 7 × 15 rectangle. Every post-CX component spans at most one logical-axis step including boundary endpoints. The separate distance check below includes formation and retirement of the seam.

### Which earlier failures involved pairs?

The [memory audit](walking-bottom.md) found 719 failed pairs of distinct nonempty fault signatures with the spatial fix. Every pair involved a displaced time edge. For 505, at least one fault always left a weight-two X component. For 213, neither ever did. One admitted both explanations. This broad support criterion includes direct errors on both CX legs and some incoming idles. It does not uniquely count conventional auxiliary-qubit hooks.

* **31 of the 719** can be made with measurement flips alone. For example, flip the departing Z readings at (11,3) in round 0 and (2,4) in round 1. Detectors D1, D28 and D44 fire. The spatial decoder returns 0 for a true flip of 1. The circuit-aware decoder returns 1.
* Weighting the physical realizations at p = 0.001, **53.2%** of the old failed two-location probability mass has neither fault leaving a pair. This conditions on the earlier spatial decoder's two-fault failures. It is not a breakdown of all noisy laps.
* For the newer rule, flip the three idle data sites (8,2), (12,2), (14,2) after the last CX layer of the seven-round walk. D176, D184 and D188 fire. Matching corrects the error, and the local rule gives the wrong completed sign. No later CNOT can propagate any of these faults.

[Exact traces and multiplicities](walk-hook-trace.json) · [Reproduction code](../php/walk_hook_trace.py)

## Change the schedule on purpose

The distance test uses the active pair of a four-slot ring, one pitch of 2d+2 moving rounds before the merge, d merged rounds and enough separate rounds to complete one lap of 8(d+1) rounds. The memory controls use the single patch for the same lap. Preparation and measurement flips, every nonidentity two-qubit Pauli after a CX, and occupied-site idle Paulis are allowed.

| d | Native, every sign | Exchange layers 2 and 3, ZZ and both Z outputs | Same exchange, XX | Exchange with the two affected CX layers ideal, every sign |
|---:|---:|---:|---:|---:|
| 3 | 3 | 2 | 2 | 3 |
| 5 | 5 | 3 | 4 | 5 |
| 7 | 7 | 4 | 6 | 7 |
| 9 | 9 | 5 | 8 | 9 |

The exchange is made only during the merge for pair trials and every round for memory controls. A binary tableau comparison checks the ideal Clifford product at each exchange. The random-result consistency sign and Z memory follow the ZZ column. X memory follows XX. The last control removes only the active fault channels of the two exchanged layers. Occupied idles remain noisy.

The [d = 5 record](../php/walk_hook_records.py) compares A alone with B + C. In the altered schedule both choices fire exactly D614 and have opposite ZZ signs. No decoder can answer both correctly. All three faults together are silent. They are single-control X faults after three distinct CXs. The decisive difference is which outgoing measurements they also flip. With native ordering the same three faults leave three visible detectors.

### Why these minima are sharp for the tested circuits

The [distance program](../php/walk_surgery_distance.py) propagates detector and logical sensitivities backwards through the actual gates. For a Z-readout trial only the X component of a fault matters to that sector. Every projected CX outcome (XI, IX or XX) is allowed at the same location, and each pure X outcome leaves all X checks quiet. The converse holds for X readout. This justifies the projection even for a Y or a joint fault. There is no independence approximation within a gate.

Each projected fault is silent, a singleton ending on a boundary, or a two-detector edge. Include its logical mask. Check that all interior cycles have zero mask by assigning a potential to each detector. With even detector degrees, any undetected flip must then contain a boundary-to-boundary path of odd selected parity. Breadth-first search on two parity copies gives a lower bound in faults. The code checks that the minimizing path uses distinct locations and replays its physical Paulis in Stim with every detector quiet. This supplies the matching upper bound. A projected hyperedge or odd interior cycle stops the audit. The approach relies on the CSS structure of these trials.

For every k from 1 through d we also cut the live stream after k merged rounds, and independently ran a physical split after k rounds. The live ZZ distance was **k**. The completed distances in order (ZZ, left Z, right Z, XX, ZZ ⊕ left Z ⊕ right Z) were **(k, d, d, d, k)**. A preparation flip on the same co-moving seam check every round gives a time-like witness. Extra classical work can use existing evidence but cannot restore missing quantum comparisons.

[All distances, truncated runs and replayable d = 5 witnesses](walk-surgery-distance.json)

## A moving seam in the local decoder

The [head circuit](../php/walk_head.py) stays unchanged. The bridge starts in X. The new Z signs are random individually on the first merged round, so their product enters raw ZZ and their first comparisons appear one round later. At the split the retiring X readouts enter the restored X checks. Physical sites are converted back to co-moving check coordinates before applying the local rule.

1. **Compile static wiring.** Keep both staggered seam columns distinct. Each physical single-fault edge is local in time and space. XOR a fixed detector potential into the frame on receipt of each hit, making all interior edges unmarked. On the Z-to-Z trial, the old inner boundary toggles ZZ, the left and right exterior boundaries toggle their respective outputs and the new inner boundary toggles nothing. The free final time boundary in the live trial is also unmarked. The compiler checks these labels against the circuit.
2. **Expire the oldest of three slices.** Apply the [two-tick bottom rule](walking-bottom.md) on these actual edges. Prefer one-step pairs with fewer partners. Then try paths through one intermediate check. A boundary never acts as a shortcut between distant sites. If a chosen pair used a possible boundary hit, pass its boundary label to another surviving neighbor of its partner. Also pass the label when an older hit exits directly instead of taking a younger two-step partner. This generalizes the old third-column hint to time boundaries. An unmatched old hit follows a hint, exits within two steps or moves up.
3. **Delay the geometry in the upper automaton.** Only after promotion, fold the two seam columns into a common column. Each Z layer switches from separate patches to a joined patch for d clocks and then separates. At retirement it absorbs charges on the seam and erases the messages there. For XX the two halves share a sign, with their rows reflected toward the marked boundary. Above the physical layer these two rectangles evolve separately. The upper rule uses the existing movement, messaging, timer and outward-shift primitives. Delays and retirement are experimental extensions.
4. **Commit without future data.** A live instance consumes only the prefix through the last merged round, then empty classical clocks. Once every upper layer has joined, no charge can reach the old marked boundary again. Remaining charges may terminate for free in time. A second instance continues through the physical split for output frames. Its later estimate of ZZ never overwrites the early decision. The live instance and the full instance can run in parallel. Separate XX and X-to-Z experiments test the surviving correlation and random-result consistency.

At d = 7 an isolated hit reaches successively higher layers after 2, 6, 14, 30 clocks. With travel time s, the tested seam delay is s + min(s, ⌈d/2⌉). The four layers thus join at 4, 10, 18 and 34 clocks from the merge start. The live computation consumes 7 physical merge rounds plus 27 classical clocks. Nothing requires retaining the physical bridge for those 27 clocks. Full trials allow two flush clocks and then up to 30d plus the last delay to clean out. Any unresolved charge counts as failure.

The [streaming implementation](../php/walk_surgery.py) uses up to 12 incident neighbors, 11 disjoint link groups for unit edges and 31 for two-edge paths in Z, or 8 and 28 in X. Three priority passes and one two-edge pass give 64 or 52 sequential groups before counting the degree, hint, fan-out, reduction and routing logic. These counts use the per-tick compiled graph. Parity and flag reductions still have to be routed. The simulated control tables depend on geometry and clock, never on fault labels. Classical logic is ideal. This is a reference implementation, with no synthesized timing or area claim.

## Fault coverage and remaining failures

### Physical singles and pairs

[Exhaustive table](walk-surgery-pairs.json) · [Audit](../php/walk_surgery_audit.py)

Every nonempty projected single signature clears in at most three clocks from its first hit, leaving no charge, hint or upper-layer input. A start gap of at least three clocks therefore separates two independent decisions. The audit explicitly enumerates start gaps of 0, 1 and 2, including repetitions. A silent projection reduces to the single or empty case. XOR covers Pauli superposition, and including even unrealizable signature pairs is conservative. Stim's undecomposed noisy model independently reproduces the signature sets in each trial.

| d | Pairs replayed across four trials | Pairs covered including separated starts | Wrong signs | Promoted |
|---:|---:|---:|---:|---:|
| 5 | 5,174,549 | 47,318,893 | 0 | 0 |
| 7 | 31,480,783 | 381,901,247 | 0 | 0 |
| 9 | 117,854,257 | 1,781,308,841 | 0 | 0 |

Counts sum the live ZZ, completed Z-to-Z, X-to-X and X-to-Z signature spaces. They are not counts of different physical locations or statistically independent shots. For d = 7, the live measurement alone has 5,689 singles and 3,398,323 explicitly replayed pairs. The completed Z-to-Z trial checks all three signs simultaneously.

### Stressing the time direction

The [reset sweep](walk-surgery-time.json) injects each of the d actual Z preparation flips on one moving seam line into Stim. It checks the expected two adjacent detector times or the corresponding single endpoint, then replays all 2ᵈ subsets. A decoder told in advance that faults lie only on this line could use majority vote. The local decoder receives ordinary detector bits with no promise about fault locations.

| d | Triple failures with delay 2s | Triple failures with capped delay | First failing weight with cap |
|---:|---:|---:|---:|
| 5 | 10 | 10 | 3 |
| 7 | 8 | 10 | 3 |
| 9 | 3 | 7 | 3 |
| 11 | 3 | 2 | 3 |
| 13 | 3 | 0 | 4 |
| 15 | 3 | 0 | 4 |
| 17 | 3 | 0 | 4 |

With delay 2s a late charge can be promoted into a layer that still sends it to the old boundary. At d = 7 three flips on the final three preparations leave only the comparison at offset 4. It arrives at the second upper layer at offset 10. In the first design that layer joins at 12, so the charge flips ZZ incorrectly. With the cap it joins at 10 and no longer makes that mistake. I used the capped version for the larger-distance behavior on this path despite the regressions at d = 7 and 9. This is a narrow diagnostic. Other three-fault patterns elsewhere may persist.

### Ordinary circuit noise

[Seeded results](walk-surgery-trials.json) · [Sampling code](../php/walk_surgery_trials.py)

Each cell counts failed trials out of 20,000. A CX has a uniformly random nonidentity two-qubit Pauli with probability p. A preparation or measurement is wrong with probability p. An occupied idle has depolarizing probability p/10 per layer. The matching reference sees exactly the same live prefix. The output column fails if the early ZZ or either completed Z output is wrong, or a charge is left at the deadline. XX and the random-result consistency test use separate input and readout settings.

| p | d | Live ZZ local | Live ZZ matching | Live ZZ or either Z output | XX | ZZ ⊕ left Z ⊕ right Z on X inputs |
|---:|---:|---:|---:|---:|---:|---:|
| 0.001 | 5 | 53 | 19 | 170 | 146 | 142 |
| 0.001 | 7 | 84 | 6 | 295 | 343 | 246 |
| 0.001 | 9 | 90 | 0 | 353 | 377 | 310 |
| 0.0001 | 5 | 0 | 0 | 0 | 0 | 1 |
| 0.0001 | 7 | 1 | 0 | 1 | 0 | 0 |
| 0.0001 | 9 | 0 | 0 | 0 | 1 | 0 |

At d = 7 and p = 0.001, 84 of the 295 joint failures were unfinished. Among completed trials the late and early ZZ estimates differed 22 times. Ten early decisions were wrong and twelve were right in those disagreements. The matching comparator never participates in a local decision. The earlier 12.56% measured any failure among ten signs over a 112-round WAIT, a different exposure and observable. The new table gives no evidence of a threshold at 0.001. The smaller rate produces too few failures to estimate a distance trend.

### Can it actually consume raw bits?

The [blinded experiment](walk-surgery-meter.json) randomizes both Z input signs by applying logical X strings with independent fair bits. Only the test fixture has the reference bits. Two [meters](../php/walk_surgery_meter.py) ingest the hardware reports round by round. Each forms the comparisons from the current and previous raw records and folds the sign taps as they arrive. The live instance stops at 2,572 reports at d = 7. The other continues to 7,180. Stim's measurement-to-detector converter independently checks both answers. At p = 0 the test gave 5,038 odd inputs and no failures in 10,000 trials. At p = 0.0001 and 0.001 it gave 0 and 39 wrong live signs, respectively, in 10,000 trials per rate.

The inputs here are random computational-basis signs. The separate XX and X-to-Z experiments cover complementary properties. A continuous logical circuit with inherited decoder state, repeated surgery, noisy seed injection and feedback still needs an interface for transporting the outgoing frames. There is no timing closure or decoder threshold claim.

## Reproduce

From the project root with the walking dependencies installed and a C++17 compiler available for the earlier memory decoder, run

```sh
python -m php.walk_hook_trace --save docs/walk-hook-trace.json
python -m php.walk_surgery_distance > docs/walk-surgery-distance.json
python -m php.walk_surgery_audit > docs/walk-surgery-pairs.json
python -m php.walk_surgery_time > docs/walk-surgery-time.json
python -m php.walk_surgery_trials > docs/walk-surgery-trials.json
python -m php.walk_surgery_meter > docs/walk-surgery-meter.json
python -m unittest tests.test_walk_hook_trace tests.test_walk_hook_records tests.test_walk_surgery_distance tests.test_walk_surgery
```
