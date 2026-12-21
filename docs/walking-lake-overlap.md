# Both sectors through a spaced NARROW lap

The [follow-up distance sweep](walking-lake-distance.md) keeps the
18-round spacing, revises the local decoder and tests simultaneous
preparation, readout and parallel contacts. This page records the
original clock comparison.

[Measurements](walk-lake-overlap.json) · [Circuit](../php/walk_lake_spaced.py) · [Decoder](../php/walk_lake_overlap.py) · [Experiments](../php/walk_lake_overlap_trials.py) · [Timing argument](walking-lake-overlap-proof.md) · [Tests](../tests/test_walk_lake_overlap.py)

**In this distance-seven experiment, changing the physical geometry every
18 rounds works as well as changing it every 42 rounds on all 746,470
matched local string tests, once the top timer follows the incoming
syndrome.** The ordinary timing rule for isolated operations fails that
comparison. Even the revised rule misses some two-edge strings on both
schedules.

## Circuit and decoder

One logical [NARROW](../php/walk_route.py) maps the five data registers
from (A, B, C, D, E) to (A, C, D, E, A ⊕ B ⊕ C), with the corresponding
conjugate map on phase errors. The five outputs have ten Pauli signs.
The same seven windows implement the two CNOTs and three exchanges.
Each contact lasts 18 syndrome extractions, followed by 18 unmerged
extractions between windows. The two endpoint walks last 51 rounds
each. All 336 rounds are noisy, including the gaps. At 112 rounds per
revolution this takes **three physical turns**. The control with 42
rounds in each interval uses six turns. The order and concurrency of
operations are unchanged.

| Window | Joined rows, end excluded | Contacts | Prepare | Retire at split |
|---|---|---|---|---|
| 1 | 51–69 | XX F1 W1 | W1 in Z | |
| 2 | 87–105 | ZZ F0 F1 | | F1 in X |
| 3 | 123–141 | XX F1 W1 | F1 in Z | |
| 4 | 159–177 | ZZ F1 F2 and W1 W2 | W2 in X | F2 and W1 in X |
| 5 | 195–213 | ZZ F2 F3 and W2 W3 | F2 and W3 in X | F3 and W2 in X |
| 6 | 231–249 | ZZ F3 F4 and W3 W4 | F3 and W4 in X | F4 and W3 in X |
| 7 | 267–285 | XX F4 W4 | F4 in Z | W4 in Z |

Each comparison enters one of two comoving grids. Each grid has three
full-resolution slices, with timeouts (3, 6, 12), M = 2 and an outward
drift every tenth update. Four nearest-neighbor wires, three oriented
message fields, a defect field and same-site upward promotion implement
the update. No filter, online search or reset between windows is used.
The preparation and readout rules use separate patch lifetimes so an old
defect cannot jump to the newly prepared occupant of the same slot.

In the sector where defects can end on the seam, a horizontal ZZ uses Z
checks and a vertical XX uses X checks. The other sector has transverse
links. Relative to the start of each 18-round contact the layers see the
following changes. Each interval is half open.

| Level | Condensing sector joined | Transverse links active |
|---|---|---|
| 0 | [0, 18) | [0, 21) |
| 1 | [6, 21) | [3, 27) |
| 2 | [18, 27) | [9, 39) |

The next physical join starts at 36. Transverse links can therefore
remain present on the top level for three rounds after the next join
begins at the bottom. No port is assigned two neighbors. The
[sign audit](../php/walk_lake_signs.py) recovers the contribution of
each of the ten joins and eight reads independently from boundary labels
and compares all 18 to the logical correction equations. Detector taps
come from the offline signed circuit graph. All six connected components
admit consistent signs.

The model consumes detector rows and scores the final frame against
Stim's signed logical flows, including ideal input and output probes.
It assumes ideal frame XORs and stores the schedule offline. It does
not implement the physical parity collection wires or measure the
availability time of an individual raw surgery result. We leave the
nominal commit deadline at 42. The program here has no adaptive consumer.

## Two changes to the top level

**A copied message can pin an odd survivor.** On row 183, two intact
physical signatures give (D50829, D50838) and D50856, both with mask
zero. They leave one charge entering level 2 at row 192 at column 4,
row 2 of the X grid. With the [usual central copies](https://arxiv.org/html/2609.11457v2#S5.SS3)
the charge moves outward and sees its own message behind it. It moves
straight back. The regression test checks that the entire state repeats
at the same drift phase after surgery has ended. Waiting longer cannot
clear it.

We now translate the top messages without retaining central copies.
Levels 0 and 1 still copy them. The witness moves through columns 5 and
6 at rows 201 and 211 and exits at row 221 with the correct result.
This is a change to a finite full-width back wall. The odd survivor is
outside the even bulk cluster hypothesis. It gives no counterexample to
Lake's asymptotic estimate.

**The time at which the top timer is armed matters.** Under the
[isolated merge protocol](https://arxiv.org/html/2609.11457v2#S8.SS2.SSS3),
the top can still absorb a defect or reject a shot after the physical
split. In our first adaptation, overlapping timer intervals kept the
timer running on a shared patch. Resetting that timer would have discarded
part of its previous age. We tested three local timing rules. A concurrent
preparation uses the same interval in its random-check sector.

| Top timer | Short interval | Wrong, completed | Rejected | Failed only on short schedule vs original long control |
|---|---|---:|---:|---:|
| Through commit, `commit` | [0, 41) | 1,518 | 4,476 | 2,711 |
| Stop at the top split, `split` | [0, 27) | 554 | 3,687 | 934 |
| Follow incoming promotions, `arrival` | [9, 27) | 554 | 2,699 | 0 |
| 42-round control, `commit` | [0, 41) | 554 | 2,753 | — |
| 42-round control, `arrival` | [9, 41) | 554 | 2,699 | — |

The recommended `arrival` interval starts after Δ₂ = 3 + 6 updates.
This is the first time new input can reach the top through both lower
timers. It stops at the earlier of the top split and the last untimed
commit update. Top rejection is still enabled for off-seam expiries.
This interval is an experimental modification. Its choice uses the
physical schedule and timers alone.

Two examples in the [regression suite](../tests/test_walk_lake_overlap.py)
explain the two endpoints of the interval.

* On the short schedule at drift phase zero, two intact signed edges
  D17124–D17107 and D17107–D17398 cancel at D17107. The correct mask is
  zero. At split +19 the old preparation absorber on W1 incorrectly
  collects the residual charge, flipping output Z signs 1 and 4. Turning
  that absorber off at the top split lets the charge leave through the
  correct side at split +22.
* The path D17173–D17461–D17738 leaves a charge on F1. The next merge
  starts at split +18. Arming its timer immediately rejects at split +29.
  Delayed arming lets the charge reach its boundary at split +32.

For each physical transition we took every pair of distinct projected
circuit edges sharing a check on a participating patch in either row
adjacent to the switch. We deduplicated by the surviving comoving
spacetime coordinates and logical mask, including one-ended edges.
The two circuits produce identical sets of these local signatures.
We aligned the ten drift phases **at that switch**. The table covers
74,647 signatures across 14 switches times ten phases. All fields drained.
Under `arrival` on both circuits, every trial agrees on logical success
or failure, rejection and residual status. Both still fail 3,253 trials.
These unweighted signatures are a targeted test, not a failure probability.

## Did one fault have time to affect the next?

The short circuit has 92,608 detectors including the ideal scoring row.
All 233,449 Z and 232,177 X projected single signatures pass at every
drift phase. Across the 4,656,260 checks, 330,706 reach level 1, 132,572
reach level 2, and 113 use the temporary seam absorber. This is a
nontrivial test of the upper layers. An independent pass over the
undecomposed Stim model verifies that **all 1,723,193 intact signatures**
factor into at most one of these edges in each sector with the expected
XOR sign. Since sector state is disjoint and rejection combines by OR,
the single-edge checks cover the joint gate signatures.

We next considered one projected edge incident on each of two successive
transitions. A participating check in the last row before or first row
after each physical change defines incidence. Include both sectors and
all ten phases. The [test](../php/walk_lake_overlap_trials.py) covers
298,830,110 pairs by the following argument.

1. If the second input can first appear at row u, its earliest possible
   influence on levels 0, 1, 2 is u, u+3, u+9. Each lower level must
   run its entire timeout before promotion. There is no downward wire.
2. Run the first input alone. Immediately before each of those three
   clocks check **all** fields of that level. If each is empty, induction
   from level 0 gives the same future state as the second input alone.
   The old sign XOR remains, but it is never read by the cell update.
   The single tests have already excluded rejection in either run.
3. This proves independence for 298,793,578 pairs. Twenty earlier
   signature/phase cases leave top messages but no charges. Replaying
   all 36,532 pairs involving those cases gave no failures.

This finite argument uses the implemented clocks. More general clusters
can leave larger fields, can fuse, and can meet additional geometry
changes. The [proof analysis](walking-lake-overlap-proof.md) explains
what is needed to recover a scale-independent argument.

## Circuit noise

Each row uses 1,024 identical shots across decoder variants, with Stim
1.16.0 seed 1001 at each rate. Reset, readout and two-qubit channels
have rate p. Occupied idles have rate p/10. A trial fails on any wrong
output sign, rejection or remaining defect or message after the clean
tail. The copied-top column counts the union of those failures.

| p | Copied top, original timer | Moving top, original timer | Moving top, arrival timer | Wrong completed with arrival | Rejected with arrival |
|---|---:|---:|---:|---:|---:|
| 0.0001 | 37 | 20 | 19 | 17 | 2 |
| 0.001 | 995 | 936 | 920 | 717 | 203 |

The copied top left charges in 13 and 552 shots respectively. Moving
the top messages drained every shot. At the higher rate the revised
timer accepts more wrong results, even though it reduces total failures.
Those rates are for the whole five-output, three-revolution operation.
There is no distance sweep here. The experiment does not establish a
threshold or a safe error rate for adaptive operation.

## Reproduce

With the walking dependencies installed, run the following from the
repository root. The complete sweep takes several minutes.

```sh
python -m php.walk_lake_overlap_trials > docs/walk-lake-overlap.json
python -m unittest tests.test_walk_lake_overlap tests.test_walk_lake_spaced tests.test_walk_lake_signs
```

This is a full-resolution software experiment. The spatially thinned
hierarchy has extra communication delays and needs a separate timing
analysis. The [two-ring RTL](walking-pair-rtl.md) is unchanged.
