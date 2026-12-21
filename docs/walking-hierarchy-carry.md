# Three ZZ results on a running spatial hierarchy

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

[Implementation](../php/walk_hierarchy_carry.py) · [Recorded trace and trials](walk-hierarchy-carry.json) · [Tests](../tests/test_walk_hierarchy_carry.py)

**A defect can outlive a ZZ result and still matter to the next one.** Launch AB, BC and AB again on the same three moving distance-seven patches at ticks 16, 32 and 48. The first result leaves at 57. All three surgeries have already started. None consumes the preceding answer as an instruction argument.

This experiment uses the [physical sequence](../php/walk_sequence.py), [signed two-tick filter](../php/walk_surgery.py) and [raw measurement taps](../php/walk_carry_meter.py) of the [earlier carry experiment](walking-carry.md), with the [coarser message grids](walking-hierarchy.md) in place of the full-resolution stack. It is a software test of Z checks, ZZ measurements and terminal Z readout on unknown computational-basis inputs. A bit of 1 denotes eigenvalue −1.

## One surviving endpoint

The [injection fixture](../php/walk_carry_demo.py) places an idle X on B at tick 10, three consecutive idle Xs along B's top edge at tick 29, and one idle X on A at tick 46. The decoder receives ordinary simulated measurement records. It never sees the injected sites or input labels.

| Tick | What the decoder can do |
|---:|---|
| 29 | The three Xs in B leave a single endpoint. The filter holds it. |
| 31 | The endpoint enters level 0. |
| 32 | BC starts. The earlier AB is still pending. |
| 41–44 | Level 0 promotes the endpoint. Two ticks later it arrives in a parent inbox. Level 1 takes it on its next update at 44. |
| 48 | The second AB starts. Its raw bit and provisional correction are both 0. |
| 57 | Release AB₁ as 1. The same defect is still present on level 1. |
| 64–68 | Promotion takes four more transit ticks to reach level 2. |
| 73 | Release BC as 1. The top-level charge remains. |
| 84 | The charge exits at the AB boundary and toggles the correction for **AB₂ alone** among the measured parities. It also toggles the running correction for A. |
| 89 | Release AB₂ as 1. |
| 99 | Terminal destructive measurement. After the fixed drain, the corrected data signs are 0, 1, 0. All six interpreted signs agree with the hidden inputs. |

On tick 84 the coarsest grid sees the seam schedule at 84 − 42 = 42. Its AB exit therefore belongs to the incoming side of the merge at 48. The first AB and BC at 16 and 32 are already on the other side of their deadlines. The original physical measurement was never modified. Its interpretation was pending.

## Where the release times come from

A new seam has individually random first readings. Their product, together with the transported representatives and local adjustment terms, enters the raw ZZ result. The [tap compiler](../php/walk_carry_meter.py) checks that this takes only the current reports, the preceding reports and the accumulated patch parities. The correction enters a separate slot initialized from the two incoming patch corrections. The detector graph's verified XOR potentials move internal path labels to local input taps and boundary exits. This represents the observable relative to the two patch frames. Just counting charges disappearing at a seam would miss part of the answer.

The front handles the two physical seam columns separately on the circuit's signed detector graph. It tries unit edges with frozen degree priorities, two-edge pairs and labeled boundary exits and hints. At promotion the two staggered columns fold into one seam column. The strip for each patch has width d − 1 on the finest grid. Within each patch, up to four children feed a parent by parity. Each seam maps only to its own seam in the parent. An inactive seam absorbs deliveries, even between firings. A joined seam keeps them. When a level next updates after retirement, it routes any remaining seam defect to the post-split boundary and clears its seam messages. The remaining state persists.

Each timed level uses ten local updates before promotion. A signal spends two child update periods in transit. For stride s, nominal travel from the detector to the scale is u = 2 + 12(s − 1) physical comparisons, before any alignment wait in an inbox. This engineering schedule switches each level's seam geometry with fixed lag u + min(u, ⌈d/2⌉). The guard is inherited from the [temporal fault experiment](walking-hooks.md). Geometry is selected by the arrival or update tick, independent of an individual charge's actual age.

At d = 7 these lags are 4, 18 and 42. At launch tick a, an exit on scale k can only affect that merge if it lands at the participating interface while t − lagₖ < a. This is a strict inequality. Once tick a + 41 has been processed all future exits are ineligible. The front has a shorter horizon. The cyclic register compiler includes extra time for hints to prevent aliasing. No global emptiness test enters this decision. Fixed local reductions, fanout and communication to the station would have to be budgeted separately.

[Selub, Bhardwaj and Lake §8.2.3](https://arxiv.org/pdf/2609.11457v2#page=100) give a staged change to the condensing boundary, a timed final layer during the operation and a temporary absorber with a rejection condition. Their [§8.3 hierarchical outline](https://arxiv.org/pdf/2609.11457v2#page=103) includes seam-adjacent columns and a separate reduction relating the seam parity to the two logical representatives. The moving experiment uses the circuit-specific signed observable convention, one folded seam column per interface after local cancellation, the capped lag above, and an untimed last grid. These choices have no inherited threshold or fault-tolerance guarantee.

## Spacing and noise

For each schedule, the last merge is followed by ordinary noisy walking for the largest lag plus two rounds. This ensures that all decisions precede readout. After terminal readout the [closed-memory deadline](walking-hierarchy.md) applies to the now separated patches. A scheduled next instruction that actually depends on ZZ would need the result after the release tick plus transport and setup. Closer independent instructions may proceed.

| d | Station spacing | Launches | Releases | Terminal readout | Result slots provisioned |
|---:|---|---|---|---:|---:|
| 7 | Immediate handoff | 16, 23, 30 | 57, 64, 71 | 81 | 7 |
| 7 | One pitch | 16, 32, 48 | 57, 73, 89 | 99 | 3 |
| 7 | Same station | 16, 64, 80 | 57, 105, 121 | 131 | 3 |
| 9 | One pitch | 20, 40, 60 | 62, 82, 102 | 114 | 3 |
| 13 | One pitch | 28, 56, 84 | 120, 148, 176 | 192 | 4 |

The slot count provisions a continuing schedule at the minimum spacing, including the hint margin. This three-operation experiment can leave some of those slots unused. For example, one station at distance seven gives 48 ticks from AB₁ to BC, then 16 ticks from BC to AB₂. That is sufficient for the first pair of launches to be dependent in this idealized timing model, subject to 7 ticks of additional routing and setup. A dependency on BC at tick 80 would miss by 25 ticks even before routing. The tested program has no such dependency.

Each row below uses 4,096 noisy circuits at gate error probability 0.001, with occupied idles at 0.0001 per layer. The three input signs are redrawn independently for each shot. The active count includes any charge, waiting arrival or promotion in the spatial stack after each release. The change count compares the provisional ZZ interpretation just after the last physical bridge round to its released value.

| d | Spacing | Active at AB₁, BC, AB₂ | Changed since bridge | Reached top | Any wrong ZZ | Any wrong sign of six |
|---:|---|---|---|---:|---:|---:|
| 7 | Immediate | 60, 67, 77 | 2, 0, 3 | 96 | 35 | 87 |
| 7 | One pitch | 72, 97, 67 | 0, 0, 16 | 132 | 61 | 149 |
| 7 | Same station | 58, 83, 102 | 3, 16, 0 | 165 | 93 | 174 |
| 9 | One pitch | 132, 161, 135 | 4, 3, 17 | 203 | 119 | 185 |
| 13 | One pitch | 307, 271, 223 | 14, 39, 74 | 89 | 77 | 105 |

At gate probability 0.0001, one of the 20,480 additional trials had a wrong sign, the BC result at distance seven and one-pitch spacing. The different schedules spend different amounts of time exposed to noise. These data do not establish a threshold. In particular the number of wrong results does not decrease monotonically with distance.

Across all 40,960 shots, no terminal charge remained and no raw streaming answer differed from the audit. The audit uses Stim's independent raw-to-detector and raw-to-observable conversion and the same decoding dynamics with a distinct permanent mask bit per operation. It compares the answers at release with the full terminal masks after later records and the drain. It tests bookkeeping, while the hidden input bits separately test accuracy. The tests also substitute unrelated raw suffixes after the first release, force slot reuse on six merges, and check every allowed mask and hint priority on two schedules.

The model computes in moving coordinates and advances a full comparison at a time. There is no timing claim for connected surgery RTL. The single-sector experiment also leaves out X checks, arbitrary quantum input frames and adaptive gates.

## Reproduce

From the project root, with the walking Python environment installed, run

~~~sh
python -m php.walk_hierarchy_carry
python -m unittest tests.test_walk_hierarchy_carry
~~~

