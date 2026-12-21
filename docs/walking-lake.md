# Where the walking memory loses protection

[Memory trials](walk-lake.json) · [Local decoding on the tape](walking-local.md) · [Factory](walking-factory.md)

**The unmodified streaming rule recovers the crossing near 1.1% in the original experiment.** The first large penalty on our way to the tape occurs when physical neighbors become diagonal neighbors on the decoder grid. Rigid motion costs nothing under independent data and report errors in these experiments. It costs something once actual gates fail. The much larger jump in the original WAIT result also includes the length of a lap and the requirement to deliver ten signs at once.

These are closed quantum memories. They start clean, stop accepting noisy inputs after the last comparison and allow cleanout. The current experiment isolates the memory problem before any surgery, T seed, filter, matching fallback or noisy classical logic. All probabilities below are **per complete trial**. A trial with any charge left at the deadline is unfinished. A completed trial with a bad sign is wrong. Their sum is the counted failure rate.

## 1. Check the original experiment

![Published points and independent simulation on all five sizes](walk-lake.png)

I used [Selub, Bhardwaj and Lake, §6.8 and Figure 16](https://arxiv.org/pdf/2609.11457v2#page=76) and the [authors' numerical implementation](https://github.com/a7b/local-decoders/blob/64b3ce2bf2948cf29b0b5214dd3150bcaa229614/phenomenological/surface_ca.py). In particular, this is the version with **full spatial resolution at every layer**. The spatial hierarchy of §7 is a separate construction.

* On an unrotated patch of size d, run d noisy rounds. Use the Z checks and score the transported logical Z against data X flips. Sample independent flips of probability p at each data site and each reported check. The [reference sampler](https://github.com/a7b/local-decoders/blob/64b3ce2bf2948cf29b0b5214dd3150bcaa229614/phenomenological/surface_ca.py#L352-L380) draws another layer of data flips before the perfect final comparison. The last report itself is clean.
* Use timers 2, 4, 8, 16, ∞ through d = 25. Insert a timer of 32 before the untimed layer at d = 31. One ordinary update and two movement substeps process each slice. Load the first input before the first outward shift. Shift again every ten updates. Timed layers prefer the younger attracting signal, with x priority on ties. The cleanout budget is 2ᴷ − 2 + 30d extra updates.
* I ran the original JAX Monte Carlo driver for 1,536 trials. Separately, I compared the [packed CPU simulator](../php/walk_stream_fast.cpp) to the original decoder on 224 distinct inputs including dense synthetic tests. Across 360 evaluations including shortened deadlines, **zero** sign or unfinished flags disagreed. [Recorded validation and upstream pilot](walk-lake-check.json).
* The full [65-point rerun](walk-lake.json) uses the packed implementation and an [independent NumPy sampler](../php/walk_lake.py), with 100,000 trials at each point. The difference of successive accumulated syndromes equals the boundary of the new data errors XOR the errors in the two reports. This avoids storing the entire cumulative error history.

At p = 1.1%, the rates are as follows.

| d | [Figure 16](walk-figure16.json) | Rerun | Wrong | Unfinished |
|---:|---:|---:|---:|---:|
| 7 | 3.739% | 3.888% | 2,521 | 1,367 |
| 13 | 2.955% | 2.965% | 2,282 | 683 |
| 19 | 2.590% | 2.662% | 2,227 | 435 |
| 25 | 2.772% | 2.750% | 2,375 | 375 |
| 31 | 2.644% | 2.665% | 2,417 | 248 |

The [vector extraction](../php/walk_figure16.py) reads the markers and both error-bar endpoints. Inverting each endpoint as a two-sided 95% Wilson interval recovers the same integer shot count to within 0.06 trials. These **inferred** counts add to 161,273,543. They are estimates from the published graphic. The original shot logs were unavailable.

The paper's central value fell within our 95% Wilson interval in 59 of 65 cases. Both estimates have sampling uncertainty. As a [second check](walk-lake-audit.json), using the inferred counts, the smallest two-sided Fisher exact p-value was 0.0377 (d = 7, p = 0.6%, 584 versus 658 failures). No comparison crossed 0.05/65. This is a consistency check, with the additional uncertainty of how the authors chose their sample sizes. It cannot establish identical implementations.

### The low-noise inset

The four lowest p points at each size determine the inset via ordinary regression of log failure probability on log p. Four cells in the fixed-budget run returned zero. For each, the 95% Wilson interval extends from 0 to 0.00384%. At d = 31 and p = 0.3%, the original plot implies only 19 failures in about 89 million trials. A log fit through a substituted positive value for a zero would be misleading.

I ran a [separate 9.65 million trials](walk-lake-tail.json) matching the inferred shot counts at p ≤ 0.6% through distance 19. These are fresh draws. The primary comparison above keeps its uniform budget.

| d | Inset Γ | 100,000 per point | Extra run, inferred budgets |
|---:|---:|---:|---:|
| 7 | 2.64 | 2.79 | 2.81 |
| 13 | 4.83 | 4.63 | 4.50 |
| 19 | 6.44 | 5.18 | 6.50 |
| 25 | 7.92 | undefined | — |
| 31 | 8.31 | undefined | — |

For example, at d = 19, p = 0.3%, the primary sample saw one failure and the larger sample saw 24 in 5.4 million. The 25 and 31 inset exponents remain unreplicated.

## 2. Change only the graph of data faults

The decoder has d − 1 columns. First shorten each column from d sites to (d + 1)/2, retaining the two absorbing boundaries at the same separation. The rectangle is a control for one sector. On a rotated patch the checks in each column occupy every other row, with alternating parity between columns. Undo the physical walk, reflect the logical coordinate and index the resulting checks by x = d − i and y = floor(j/2). This gives the same rectangular array. The edges are different.

![An explicit pair of data faults and the coupled geometry comparison](walk-lake-geometry.png)

The [coupled experiment](walk-lake-geometry.json) uses the **same Bernoulli draws** across changes. At d = 7 and p = 0.3% there are one million trials per row.

| Update to the data-error graph | Wrong | Unfinished | Failed |
|---|---:|---:|---:|
| Narrow grid | 147 | 225 | 372 |
| Omit the rightmost column of vertical edges | 142 | 221 | 363 |
| Turn the remaining vertical edges into diagonals | 1,078 | 1,124 | 2,202 |
| Add the extra parallel edges at the boundaries | 1,754 | 1,693 | 3,447 |

There are 18 vertical edges per time slice in the narrow model and 15 diagonals in the rotated model. Removing three vertical edges makes the counts agree. The alternative removal at the left gives 375 failures. Turning the remaining 15 edges changes no fault probabilities, report errors or horizontal edges. It breaks 1,913 formerly good records and rescues 74. The last step restores the fact that two distinct boundary data sites can fire the same check. We verified the resulting single-error signatures and multiplicities against the rotated circuit. At d = 13 and p = 0.6%, the four counts on 100,000 trials are 70, 64, 1,161 and 1,508.

### A wrong answer with only two physical errors

At time zero, put X faults on doubled-grid data sites (9, 3) and (5, 7). In decoder coordinates the first fires (2, 0) and (3, 1), the second (4, 1) and (5, 2). Neither fault crosses the logical cut. The two *middle* charges are horizontal neighbors and annihilate immediately. The next shift sends the two outer charges next to opposite boundaries. Both climb layers at t = 2 and 6. At t = 11 both disappear, one through the counted boundary. The decoder is empty and wrong. [Direct injection tests](../tests/test_walk_lake_pairs.py) verify both the stationary and walking circuits.

An [exhaustive enumeration](walk-lake-pairs.json) counts physical fault locations including the last data layer. It keeps parallel physical locations distinct.

| Graph at d = 7 | Singles failed | Pairs tested | Pairs wrong | Pairs unfinished | Matching failures |
|---|---:|---:|---:|---:|---:|
| Narrow | 0 / 536 | 143,380 | 0 | 4 | 0 |
| Rotated | 0 / 560 | 156,520 | 48 | 157 | 0 |

The same four horizontal-pair failures occur in both. All 201 additional failures involve a diagonal, 159 together with a boundary error. Reflecting y gives 181 pair failures, changing to ceil(j/2) with one spare row gives 226, and eliminating duplicate boundary edges gives 133. Exactly two faults contribute about 34.5 failures per 100,000 rotated trials at p = 0.3%. The remaining failures at this p require higher weights.

## 3. Move the patch, then move the noise into the circuit

[The one-patch circuit](../php/walk_bridge.py) uses the existing walking round generator. Every check and the logical sign are transported through the actual measurement record. A reported-bit flip changes the two successive differences. A physical meter flip can enter several parities. The single-sector circuit's error model agrees with the corresponding projection of the full WAIT in the small-distance [circuit tests](../tests/test_walk_bridge.py). The stationary comparison uses the parked receiver schedule.

Below are the [stage counts](walk-lake-path.json) at d = 7, p = 0.3% on 100,000 trials each. All rows use seven noisy rounds and a perfect final readout. The geometric comparison above has its own seeds. Rows below use fresh trials except for motion, where equality of the full detector and observable error models is verified and the records are reused. MWPM is PyMatching on the same inputs as the automaton in each row. It never changes the automaton output.

| Last change | Wrong | Unfinished | Failed | MWPM |
|---|---:|---:|---:|---:|
| Original square | 17 | 41 | 58 | 0 |
| Shorten columns | 12 | 20 | 32 | 1 |
| Rotate the checks | 152 | 182 | 334 | 0 |
| Walk, with the same independent noise | 152 | 182 | 334 | 0 |
| Remove the final data X layer | 146 | 183 | 329 | 1 |
| Flip physical meter results in place of check reports | 342 | 309 | 651 | 5 |
| Add faulty resets | 483 | 380 | 863 | 7 |
| Remove explicit data X flips | 53 | 54 | 107 | 0 |
| Add two-qubit depolarization after CX | 2,211 | 1,089 | 3,300 | 115 |
| Add depolarization on occupied idles | 2,396 | 1,254 | 3,650 | 119 |

The temporary drop to 107 leaves only reset and meter noise. Each CX now fails with probability p, and each occupied idle layer with p/10. Keeping the independent X channel too would double count data noise relative to the [factory convention](walking-noise.md).

**How much is motion?** With full circuit noise the stationary control gives 2,770 failures against 3,650 walking. With p = 0.1% the corresponding counts are 198 and 286. Thus the measured motion penalty depends on the physical schedule.

**How much is added noise?** Calibrate a separate independent data/report model with no final data faults to the walking circuit's expected mean detector firing probability. For a detector incident to independent errors of probabilities pᵢ, its probability of firing is (1 − ∏ᵢ(1 − 2pᵢ))/2. Average this over detectors and solve for the independent rate q. At d = 7, p = 0.3%, q = 0.7822% gives 3,213 failures, versus 3,650 in the circuit. At p = 0.1%, q = 0.2616% gives 223 versus 286. The increased number of hits explains much of the penalty in these comparisons. Equalizing a single mean still leaves different spatial and temporal distributions. At d = 13, p = 0.3%, the equal-density control fails 1,175 times versus 1,996 in 30,000 circuit trials.

## 4. Check whether increasing distance helps

Each cell is the percent of failed trials with d noisy rounds. [Counts and Wilson intervals](walk-lake-scale.json) use 20,000 to 100,000 trials per point, reusing the preceding experiment wherever the settings agree. The unrotated rows come from the primary grid.

| Model | Physical p | d = 7 | 13 | 19 | 25 | 31 |
|---|---:|---:|---:|---:|---:|---:|
| Unrotated, independent | 1.0% | 2.848 | 1.825 | 1.389 | 1.250 | 1.082 |
| Unrotated, independent | 1.2% | 4.899 | 4.455 | 4.535 | 5.420 | 5.861 |
| Rotated, independent | 0.6% | 1.786 | 1.555 | 1.435 | 1.565 | 1.455 |
| Rotated, independent | 0.7% | 2.575 | 2.745 | 2.710 | 3.575 | 4.110 |
| Walking circuit | 0.10% | 0.286 | 0.136 | 0.055 | 0.055 | 0.035 |
| Walking circuit | 0.15% | 0.620 | 0.545 | 0.445 | 0.580 | 0.575 |
| Walking circuit | 0.20% | 1.305 | 1.745 | 1.775 | 2.160 | 2.885 |
| Walking circuit | 0.30% | 3.650 | 6.653 | 10.570 | 16.690 | 22.845 |

These are finite-size trends. The independent p applies once per data qubit and check per round. Circuit p applies at each active location. The number of layers also changes at d = 31. The approximate crossing regions do not establish new thresholds or a fault-tolerance theorem.

## 5. Lengthen the run and score more signs

At d = 7 and p = 0.1%, one Z-check sector fails **286 / 100,000** times in seven noisy walking rounds. With the same channels for one lap, 14(d + 1) = 112 rounds, it fails **5,408 / 100,000** times. The latter includes 3,148 wrong signs and 2,260 unfinished trials. Matching fails 27 times. The stationary 112-round control gives 3,842 automaton failures and 9 matching failures.

Then I [replayed the actual five-patch WAIT](walk-lake-wait.json) using the original seed, batches and all physical faults shared across sectors. The same ten-sign records give the following counts in 10,000 trials at d = 7 and p = 0.1%.

| Required outputs | Wrong | Unfinished | Failed | MWPM |
|---|---:|---:|---:|---:|
| First patch, Z checks | 288 | 255 | 543 | 1 |
| First patch, X checks | 673 | 335 | 1,008 | 1 |
| First patch, both signs | 906 | 582 | 1,488 | 2 |
| All five, Z checks | 1,279 | 1,100 | 2,379 | 21 |
| All five, X checks | 2,525 | 1,488 | 4,013 | 13 |
| All ten signs | 2,976 | 2,435 | 5,411 | 34 |

The last row agrees exactly with the [earlier five-layer replay](walk-slices-numerical.json). The other three d and p settings also reproduce the earlier wrong, unfinished and matching counts exactly. The ten-sign result is a measured union on common records. Treating ten signs as independent replicas of one Z check sector would miss the asymmetry.

**One free wiring change helps.** Transposing the X sector leaves the stagger of its rows opposite to that in the Z sector. Reflect only its row index, y → (d − 1)/2 − y. The two logical boundaries still occupy the same columns. This changes which row direction the automaton favors, with no new messages. On identical trials the first patch's X failures fall from 1,008 to 620 and the ten-sign failures fall from 5,411 to **4,376**. Reversing only the Z rows gives 5,496, reversing both gives 4,443. At p = 0.01%, reversing only X gives 23 versus 51 at d = 7. This is an exploratory comparison selected after seeing the asymmetry.

### Would more time help?

The [clock experiment](walk-lake-timing.json) moves the first shift through each of its ten phases by prepending empty inputs. The physical errors, comparison slice and cleanout after that slice remain fixed. For seven walking rounds at p = 0.1%, this gives 190 to 338 failures on the same 100,000 records. The reference phase gives 286. No phase removes the rotated penalty at d = 7 and p = 0.3%.

For the reference phase I also reran all 18,306 unresolved records across the 14 timing comparisons with **four times** the cleanout budget. All were still unresolved. This includes all 2,260 unfinished trials at the end of the 112-round walking experiment at p = 0.1%. A longer deadline alone did nothing in these tests. This does not prove they will stay unresolved forever. A physical backpressure lap would also introduce fresh noise.

The [next experiment](walking-bottom.md) changes only the first layer.
It reruns the two-fault example, checks every fault pair and then
[compares the improved rules](walk-bottom-path.json) on these same seeds.

## Reproduce the experiments

From the repository root, install the walk dependencies from `requirements-walk.txt` and use a C++17 compiler. This run used NumPy 2.5.5, SciPy 1.18.1, Stim 1.16.0 and PyMatching 2.4.0. The CPU implementation builds a temporary shared library on first use. The results are preserved as JSON tables. The [current viewer](gallery.md) covers the later programmable processor.

The following commands regenerate the numerical tables. The two slowest baseline commands are separate so the many-shot tail can be skipped. The `--resume` flag reuses completed cells in `build/lake`. Use a fresh cache after changing the sampler or decoder. Stim bitstreams can depend on version, machine and batch sizes. The timing and WAIT replays check for loss of sample alignment.

```sh
python -m php.walk_lake --threads 4 --resume
python -m php.walk_lake_audit --tail
python -m php.walk_lake_path --resume
python -m php.walk_lake_scale --resume
python -m php.walk_lake_geometry
python -m php.walk_lake_pairs > docs/walk-lake-pairs.json
python -m php.walk_lake_timing
python -m php.walk_lake_wait
python -m unittest tests.test_walk_lake tests.test_walk_stream_fast tests.test_walk_bridge tests.test_walk_lake_pairs
```

Two optional external checks use [the v2 PDF](https://arxiv.org/pdf/2609.11457v2) with pypdf and the [pinned surface_ca.py](https://github.com/a7b/local-decoders/blob/64b3ce2bf2948cf29b0b5214dd3150bcaa229614/phenomenological/surface_ca.py) with JAX 0.12.1. The validation script checks the source hash before loading the module.

```sh
python -m php.walk_figure16 2609.11457v2.pdf > docs/walk-figure16.json
python -m php.walk_lake_check surface_ca.py --smoke --save docs/walk-lake-check.json
```
