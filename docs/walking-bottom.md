# Changing the first two ticks of Lake's decoder

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

[Original experiment](walking-lake.md) · [Local decoder work](walking-local.md)

The [moving surgery experiment](walking-hooks.md) traces the propagated
faults and extends the two-tick rule to a live ZZ decision and a split.

**The spatial change eliminates all 205 previously failing pairs at distance 7.** On walking circuits it leaves 719 failed pairs of distinct detector signatures. A second design replaces only the two-tick bottom layer with local cancellation on the physical spacetime edges. It clears all those pairs. On the original ten-sign, 112-round WAIT records at 0.1% gate noise the three failure rates are **43.76%, 33.80% and 12.56%**. Matching gives 0.34%.

This comparison keeps the [Selub, Bhardwaj and Lake numerical memory stack](https://arxiv.org/pdf/2609.11457v2#page=76) above the bottom layer. A survivor moves up at the same coordinate after two ticks. Every higher layer keeps its clock phase, outward shifts, messages, promotion rule, movement substeps and deadline. All variants start clean and end with a perfect comparison followed by the same cleanout. A wrong completed sign or a remaining charge fails a trial. The circuits and decoder couplings studied here cover closed memories. There is no live surgery, T seed, classical noise or feedback from matching.

## The small change

The check coordinates after undoing the walk are (x, j), with x = 1,…,d−1 and j = 2y + [x even]. The old decoder works on the compressed (x, y) rectangle. A physical data error links neighboring columns, changing j by one. The two positive lattice directions are therefore (1, −1) and (1, +1) in (x, j). Connect the movement, growth and message-erasure inputs in the bottom layer along those axes. Leave the ordinary split in the x direction in the co-moving row coordinates.

![Same two errors, after the first movement on the original and rewired grids](walk-bottom-trace.png)

The old rule removes the middle two charges. The new one leaves the middle two charges after the first move and removes them on the second. This change alone fixes 192 of the 205 failed pairs without breaking a formerly good one. The remaining 13 all time out.

Consider the [two-fault trace](walk-bottom-trace.json). Two horizontal faults share a check and leave just (4, 1) and (6, 1). The first shift absorbs the right charge and moves the other to column 5. The original shift leaves a message in column 4, which pulls that survivor straight back. **Drop the duplicate messages in the two newly vacated central columns of the bottom layer.** Keep the shifted messages and keep the ordinary copying in every higher layer. The charge then reaches column 6 at tick 11 and exits at tick 21. The second right exit restores the correct parity.

[Exhaustive physical data and report errors](walk-bottom-pairs.json) count distinct locations, including parallel boundary faults and the last data-error layer. Each trial contains two faults, with no others.

| Bottom rule | d = 5, of 21,945 | d = 7, of 156,520 | d = 9, of 683,865 |
|---|---:|---:|---:|
| Original Lake | 1,309 | 205 | 33 |
| Rotated axes | 899 | 13 | 0 |
| Rotated axes, no central copies | 848 | 0 | 0 |
| Local cancellation with straight time links | 0 | 0 | 0 |
| Local cancellation with circuit links | 0 | 0 | 0 |

The spatial fix passes all 560 single faults and every pair at d = 7 at **all ten starting phases**. Removing copies alone on the original rectangular axes makes the reference phase worse, from 205 to 289 failed pairs. At d = 5 the original rule also misses two singles. All new variants in the table correct the singles at these three distances.

## A different bottom layer for physical gates

A single faulty gate can trigger two checks in different places **and** on different ticks. All 719 pairs missed by the spatial fix in the walking circuit contain at least one such displacement. I therefore tested a second family of rules. It keeps the two-tick interface but replaces the original first-layer directional messages and periodic drift with a short schedule of local pair cancellations.

![Physical partners in the next comparison and the exhaustive circuit audit](walk-bottom-links.png)

In uncompressed coordinates a hit has same-round neighbors (Δx, Δj) = (±1, ±1). From t to t + 1 the straight report model has only (0, 0). The physical model also has (0, 2s), (−1, s) and (+1, s), clipped at the edges. These displacements agree with the fault signatures derived from the circuits. The row reversal for X is applied in **all** full-lap comparisons.

| Channel | s for time links |
|---|---|
| Stationary Z | −1 |
| Walking Z | −1 on even t, +1 on odd t |
| Walking X after reversing rows | +1 |

### One update at tick t

The [scalar specification](../php/walk_bottom_local.py) works in physical coordinates. The [packed implementation](../php/walk_bottom.h) uses fixed local wiring and disjoint groups of edges. The rule consumes no reports later than t.

1. Store the two unresolved detector slices at t−2 and t−1 beside the new inputs at t. Call them A, B and C. A expires now. Count the active unit-edge neighbors of each hit in A and B, saturating at three. Freeze those counts for the update.
2. Record a boundary hint before deleting any hits. A boundary hit can be the endpoint of a two-edge path to a hit in the third column from that side. Mark that third-column hit if the two have a common physical neighbor. Check A against A, B and C in forward time and B against B. The hint sticks only to that hit. At d = 5 the indicated side can differ from the nearest side, which matters when a chain ends across the center.
3. Try unit edges touching A. Give priority to edges where either endpoint has only one choice, then two, then all remaining edges. Take an edge only if both hits are still present. Remove both. This is local greedy matching.
4. Try two-edge paths touching A, allowing a canceled middle check. If the old endpoint is one step from a boundary, leave a younger two-step partner available for its own next tick. A direct exit is cheaper.
5. An unmatched A hit with a hint exits on the indicated side. Otherwise it exits on the nearest side if at most two columns away. Toggle the frame bit for each right exit. Promote all other A hits at their original coordinates. Retain B and C for the next tick.

Only the first layer uses this pair rule. Its graph is bounded independently of d. The simulator orders disjoint sets of links by time displacement, column displacement, compressed row displacement and a stripe bit that prevents conflicts within one set. The [coloring test](../tests/test_walk_bottom.py) checks that no two links of the same color share an endpoint. A conservative schedule using the union of both walking phases has 13 one-edge colors and 35 two-edge colors at d ≥ 7. Three priority passes and the two-edge pass give **74 sequential groups** before accounting for neighbor counts, routing, boundary logic and register updates. These are groups of parallel operations, not gate delays. This is a bounded local circuit proposal with a considerably deeper bottom update. Its ability to meet a physical syndrome-cycle clock has not been tested.

### What the exhaustive circuit counts mean

In the seven-round Z memory at d = 7, each schedule gives 883 distinct nonempty single-fault signatures. A signature includes both the detector hits and logical bit. Every pair of distinct nonempty signatures occurs at distinct physical locations for some choice of Pauli outcomes. [The physical audit](walk-bottom-circuit.json) also includes silent and repeated signatures and excludes two different outcomes on one gate. It keeps the multiplicities and probabilities of the different Pauli outcomes.

| Rule | Stationary failed signature pairs | Walking failed signature pairs | Walking failures from exactly two locations per 100,000 trials at p = 0.1% |
|---|---:|---:|---:|
| Lake | 1,085 | 892 | 21.02 |
| Rotated axes | 659 | 652 | 11.62 |
| Spatial fix | 735 | 719 | 12.63 |
| Local, straight time links | 5,160 | 5,439 | 87.97 |
| Local, circuit links | 0 | 0 | 0 |
| Matching | 0 | 0 | 0 |

The circuit-aware rule passes all singles and all 389,403 distinct nonempty pairs per schedule. Accounting for physical multiplicity covers 230,171,361 stationary and 254,988,097 walking Pauli outcomes on two distinct noisy locations. The last column is an unconditional probability contribution. It includes the probability of no error at any other location. Correcting the original walking two-location cases alone could remove only about 21 of the 286 failures expected per 100,000 trials at this rate.

### Extending the pair check through a lap

I projected the full WAIT detector error model **before** matching decomposition onto each of the ten sectors. A single physical error may touch more than one sector. In each sector its projection is silent, a boundary hit or one of the edges above. All five Z projections and all five reflected X projections agree with the corresponding local graphs, including cut labels. At d = 7 this checks 13,483 distinct nonempty signatures per sector over 112 rounds.

Each single signature clears locally in at most three ticks, without a promotion or retained hint. Two signatures beginning at least three ticks apart therefore decode separately. For overlapping signatures the [lap audit](../php/walk_bottom_lap.py) enumerates start separations 0, 1 and 2, including repeated edges. Start parity distinguishes the two Z schedules. Reflected X has one schedule. At d = 7 these give 36,060 local pairs per schedule. The scalar decoder cleared each pair with the right sign **without promoting anything**. The packed implementation independently checked every compatible phase of the ten-tick clock. The physical first and last rounds can only remove candidate edges from this enumeration.

This covers two-location errors on these clean, closed WAIT memories under the simulated Pauli channels. It says nothing about a third error, a corrupted classical register, inherited state across laps or a changing surgery graph. See the lap checks at [d = 5](walk-bottom-lap-5.json), [d = 7](walk-bottom-lap.json) and [d = 9](walk-bottom-lap-9.json). The corresponding short circuit experiments also passed all [45,150 signature pairs at d = 5](walk-bottom-circuit-5.json) and [1,890,540 at d = 9](walk-bottom-circuit-9.json) per schedule.

## How much survives ordinary circuit noise?

The following [paired trials](walk-bottom-path.json) use one Z sector at d = 7 and p = 0.1%. All entries are failures out of 100,000. The independent-noise models have identical static and moving detector distributions after tracking the patch. Physical noise acts on meters, resets and CX locations with probability p, and on occupied idle qubits with p/10 per layer.

| Input | Lake | Spatial fix | Local, straight links | Local, circuit links | MWPM |
|---|---:|---:|---:|---:|---:|
| Independent data and reports | 33 | 3 | 1 | 4 | 0 |
| Physical meters in place of reports, no final X layer | 61 | 17 | 103 | 8 | 0 |
| Also faulty resets | 67 | 34 | 119 | 13 | 0 |
| Remove independent X layer | 5 | 5 | 43 | 0 | 0 |
| Add CX faults | 237 | 199 | 638 | 63 | 3 |
| Add idle faults | 286 | 237 | 729 | 64 | 3 |
| Stationary control, all channels | 198 | 144 | 415 | 50 | 0 |
| Lengthen the moving circuit to 112 rounds | 5,408 | 3,883 | 11,584 | 1,453 | 27 |

The small spatial fix reduces seven-round walking failures by 17%. The circuit-aware rule reduces them by 78%. The 112-round reductions are 28% and 73%. Adding the extra time links is important specifically when the noise creates those links. The straight-link rule is particularly poor on the actual circuit. The spatial fix can also be preferable to the circuit-aware rule on independent data and report errors at larger distances.

![Full-lap paired failures and regressions](walk-bottom-wait.png)

In the [full-lap replay](walk-bottom-wait.json), the circuit-aware rule repairs 3,664 formerly bad trials but breaks 544 formerly good ones. The net gain is 31.20 percentage points, with a paired normal-approximation 95% interval of 30.09 to 32.31 points. Its remaining 1,256 failures include 845 wrong completed trials and 411 unfinished trials. On a second seed it gives 1,306 versus 4,420 for Lake and 50 for matching. At p = 0.01% it gives one failure on the first seed and two on the second, each out of 10,000.

**The baseline is the earlier 43.76% with reflected X rows.** The older 54.11% also includes the penalty of the original X orientation. All rules see the same physical records within each row. Matching is a diagnostic comparator and never changes a local decision.

| d | Noisy rounds in a lap | Lake | Spatial fix | Circuit-aware | MWPM |
|---:|---:|---:|---:|---:|---:|
| 5 | 84 | 66.76% | 59.21% | 8.03% | 3.10% |
| 7 | 112 | 43.76% | 33.80% | 12.56% | 0.34% |
| 9 | 140 | 33.26% | 23.21% | 15.15% | 0.01% |
| 13 | 196 | 24.13% | 13.98% | 6.41% | 0.01% |

Each row requires ten correct signs at p = 0.1% on 10,000 trials. Increasing d lengthens a lap. At d = 5 every check lies within two columns of an absorbing boundary, so the new bottom rule never promotes a charge. The full-lap rates are visibly nonmonotonic. [Extra sizes and noise rates](walk-bottom-extend.json).

### One sector over d rounds

![Distance comparison on the walking circuit](walk-bottom-scale.png)

In the [size sweep](walk-bottom-scale.json), each trial is one Z sector over d noisy walking rounds. At 0.2% noise and d = 31, 577 Lake failures fall to 154 under the spatial fix and 17 under the circuit-aware rule in 20,000 paired trials. At 0.25% the circuit-aware counts are 193 at d = 7 and 124 at d = 31 in 20,000 each. At 0.30% those rates reverse, from 1.478% at d = 7 to 2.33% at d = 31. At 0.35%, every increase in distance in the sweep makes this rule worse. These observations delimit a finite-size crossover. They do not determine a threshold.

## A remaining failure with three faults

At tick zero flip the data sites (1, 1), (5, 1) and (7, 1) in doubled coordinates. The resulting odd checks are (3, 0), (5, 0) and (6, 0). The last two are direct neighbors and cancel. The remaining charge exits on the left via an upper layer. The true sign is 1 and the circuit-aware decoder finishes with 0. Three distinct locations of the walking circuit can produce these same three error signatures. Matching gives the correct sign.

Of the [18,424 possible simultaneous initial data triples](walk-bottom-three.json) at d = 7, Lake fails on 1,660, the spatial fix on 424 and the circuit-aware rule on 404, including 276 wrong and 128 unfinished. This is an explicit limit to the pair result. The new local rule does not achieve the distance-7 code's full three-error correction capability.

## Reproduction

Use the dependencies in `requirements-walk.txt` and a C++17 compiler. The [native decoder](../php/walk_stream_fast.py) still defaults to `bottom="lake"`. Set `bottom="rotated"` for the spatial fix, or `bottom="spacetime"` and `gait="walk"`, `"static"` or `"cross"` for walking Z, stationary Z or reflected walking X. The native simulator packs independent trials into word lanes. The independent [spatial reference](../php/walk_bottom_trace.py) transforms the original rule onto a diamond and clips after each substep.

To regenerate the tables, run from the repository root. The path and scale experiments use the [previous run's](walking-lake.md) seeds and check the reference and matching counts. A different Stim version or machine can change the random record stream. Use a fresh cache in `build/bottom` if resuming after a rule change.

```sh
python -m php.walk_bottom_trace > docs/walk-bottom-trace.json
python -m php.walk_bottom_pairs
python -m php.walk_bottom_circuit --save docs/walk-bottom-circuit.json
python -m php.walk_bottom_circuit --distance 5 --save docs/walk-bottom-circuit-5.json
python -m php.walk_bottom_circuit --distance 9 --save docs/walk-bottom-circuit-9.json
python -m php.walk_bottom_lap
python -m php.walk_bottom_lap --distance 5
python -m php.walk_bottom_lap --distance 9
python -m php.walk_bottom_three
python -m php.walk_bottom path
python -m php.walk_bottom wait
python -m php.walk_bottom scale
python -m php.walk_bottom extend
python -m unittest tests.test_walk_bottom tests.test_walk_bottom_trace tests.test_walk_bottom_circuit tests.test_walk_stream_fast
```
