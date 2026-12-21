# When should a charge wait?

The [follow-up investigation](walking-lake-motion.md) bounds the time
this rule needs in an open rectangle, tests two geometric alternatives
and finds a separate distance-persistent failure in the upper layers.

The [previous live rule](walking-lake-live.md) could pull a boundary
charge across a patch while two unrelated faults were still arriving.
The new rule lets nearby activity inhibit attraction. With the filter
still off, **all 200,988 phase trials derived from shots 201, 541 and
394 pass**, up from 179,938. A new four-fault test still gives wrong
answers at distances 7 and 9.

[Fine cell](../php/walk_lake_live.py) ·
[Schedule](../php/walk_lake_overlap.py) ·
[Experiment](../php/walk_lake_guard_trials.py) ·
[Counts and physical replays](walk-lake-guard.json)

## Shot 201, one comparison at a time

At d = 11, seed 20491, shot 201, an isolated charge at column 10
should leave through the right boundary. The other four detections
come from a possible pair of interior faults. Their signed contribution
should vanish. The table shows the surviving columns on the bottom
layer after each comparison. Column 10 is at row 2 and the interior
inputs are at row 3.

| Time | New columns | Original live rule | Guarded rule |
|---:|---|---|---|
| 6 | 10 | 10 | 10 |
| 7–9 | — | 10 | 10 |
| 10 | 5, 6, 7 | 5, 6, 7, 10 | 5, 6, 7, 10 |
| 11 | 4 | 4, 6, 10 | 4, 5, 10 |
| 12 | — | 4 | 10 |
| 13 | — | 4 | 10 promotes |
| 15 | — | 4 | empty, correct mask 0 |
| 25 | — | empty, wrong mask 18 | empty |

The important event is at **11**. The newborn at 4 cannot move. It can
already block 5 from attracting 6. So 6 and 7 meet, leaving 5 for the
newborn. At 12, 4 and 5 meet. Nothing needs to tell the automaton that
10 came from a boundary. In the previous rule 6 was available to 10
one comparison before 4 could reach it. Both drift phases give the same
final signs in this replay.

## The rule

Use `guarded_schedule(geom)`. The two 18-round intervals, age clocks
(7, 6, 8), three moves per comparison, upper-layer message updates and
nominal T+42 commitment are unchanged. The first move looks out to four
columns along the drift direction and five compressed rows across it.
Cap both by (d−1)/2. The other two moves use radii 2 and 1.

Each move starts from a snapshot. A cell computes three eligibility
bits, one for each row in this table. Ages are in comparisons.
Neighborhoods follow the currently open ports. Distance is the larger
absolute coordinate difference.

| Candidate distance | Conditions at **each** endpoint |
|---|---|
| 1 | Age at least 1 and no newborn within 1. |
| 2 | Meet the distance-1 test, have age at least 2, and either be at least 3 or have no charge younger than 2 within 2. |
| 3–5 | Age at least 2 and no other charge within 2. |

Choose the nearest eligible target, breaking ties by signed offset as
before. A target can choose someone else. Move one step simultaneously,
XOR on collision, and recompute eligibility for the next move. The
existing adjacent tie rule prevents an isolated pair from swapping
places. At the start of the next comparison, promotions and input XOR
happen before motion. A blocked charge continues to age.

The change needs no extra persistent state on the bottom layer. Empty
and ages 0 through 6 still fit in three bits. The three eligibility bits
are transient. An implementation could send the appropriate bit to
each port after the radius-2 calculation. Each first move has at most
9 × 11 − 1 = 98 candidate sites, up from 80. A target's own neighborhood
can influence the source, so the dependency extends two sites past the
target. This is a fixed sequence of local operations. No previous
syndrome rows, detector-edge table, iterative search or accepted-pair
list enter the cell. The simulator still uses precomputed geometry and
sign taps. These costs and the fit within one comparison have yet to
be checked in RTL.

## Why these particular conditions?

* **Six rows.** Three adjacent fault pairs can leave two charges on
  opposite sides of the drift divider, five compressed rows apart.
  With the guard alone they can miss each other, promote and drift
  apart. In the d = 13 `six_rows` replay the two positions after 11
  are (6, 5) and (8, 0). The extra transverse ports bring them to
  (7, 4) and (7, 1) at 12. Both disappear at 13. Keeping the old
  transverse cap gives 76 and 176 failures at d = 11 and 13 on this
  family. Extending only that coordinate clears both sets.
* **Shot 416.** The strict control requires a two-cell neighborhood
  clear of age 0 and 1 for every move beyond adjacency. At d = 9
  this keeps charges at (6, 1) and (4, 3) waiting at 133. One
  promotes before they can meet. Allowing the shorter guard at age
  three lets them cancel immediately. Across 840 phase trials in
  memory and around the first simultaneous ZZ window, the strict
  control fails 504. The final rule passes all of them.
* **Shot 16.** Allowing that relaxation one comparison earlier
  introduces 1,130 failures in 6,216 d = 9 trials crossing a transverse
  link. An age-two charge at the boundary can capture a charge on
  the far patch while its own partner is still blocked. Waiting until
  age three clears the d = 9 trials. Some d = 7 placements still fail.
* **Shot 526.** At d = 13 the time-34 snapshot has charges on columns
  1, 5, 7 and 9. The newborn on 9 inhibits 7. If two mature neighbors
  can still advertise themselves to distant charges, 1 and 5 cancel,
  and 7 eventually exits on the wrong side. Requiring local isolation
  for long moves prevents that capture. At 35 the next hit cancels
  9 in place, 5 and 7 meet, and 1 remains. This last change takes
  the failure counts on this family from 470 and 304 to zero at
  d = 11 and 13.

The corresponding controls in the JSON are `guard_only`, `strict`,
`early` and `settled`. The original and final columns are `live`
and `guarded`. These are empirical choices. The upper two slices retain
the Lake-style dynamics. The fine stencil is our own.

## Targeted tests

Each placement has a Stim assignment to distinct underlying noise
channels with intact detector and observable signatures. Test both
phases of the upper drift clock. Counts below are failures over phase
trials. Each cell includes wrong completed signs, rejections and
undrained state. All failures in this table are wrong completed signs.

| Family | d = 7 | d = 9 | d = 11 | d = 13 |
|---|---:|---:|---:|---:|
| Boundary and two pairs, shots 201/541/394 | 0/12,884 | 0/30,242 | 0/58,296 | 0/99,566 |
| Three pairs spanning six columns | 0/41,760 | 0/186,624 | 0/414,720 | 0/518,400 |
| Three pairs spanning six rows | — | — | 0/18,216 | 0/36,432 |
| Transverse contact, shot 16 | 1,130/3,108 | 0/6,216 | 0/9,324 | 0/12,432 |
| Four faults, shot 416, memory and parallel windows | — | 0/84 | 0/252 | 0/504 |
| Four faults, shot 526, memory | 120/168 | 128/840 | 0/2,100 | 0/4,116 |

The first family varies side, sector, row, offset, walking parity and
singleton lead from zero to six comparisons. The six-row and six-column
tests use F2's Z sector in early memory. The transverse-contact test
moves an X-sector pattern along all ZZ contacts. The last two tests
preserve the relative timing of the interior pairs.

**A regression worth keeping.** The original rule passed every shot-526
placement. At d = 9 the new rule fails a translation with singleton
D4484 and pairs D4502–4513, D4922–5313 and D5738–6138. Columns 1 and 3
are only two apart, so the long-range isolation condition no longer
applies. They cancel at 14. The repeat at 15 removes column 7 and
leaves 5, just across the divider. Both phases give 0 instead of 16.
All 14 nonempty proper subsets pass in both phases. The JSON includes
this case as `shifted_526`. At d = 7, 96 of 510 three-fault subset
trials of this family already fail. Its one- and two-fault subsets pass.

All 28,638 phase trials from the four original examples and variations
pass. In the earlier mixed sweep the d = 7 failures fall from 2,523 to
1,138. The 2,403,240 mixed trials at d = 9, 11 and 13 still pass. The
[single, two-fault and connected-path controls](walking-lake-live.md)
also pass, including 24,164,272 disjoint-pair phase trials through three
contacts, the padded-versus-simultaneous comparison and the succeeding
switch independence check. The test families overlap.

## Circuit noise on whole NARROW laps

The low rate uses 8,192 phase-zero laps per distance, in batches of
1,024. The high rate uses 1,024 per distance. The two rules see identical
samples. Occupied idles have probability p/10. Gates, resets and readouts
use p, with ideal endpoint probes. A failure is per whole operation.

| d | Original at 0.0001 | Guarded at 0.0001 | Original at 0.001 | Guarded at 0.001 | Of those, rejected |
|---:|---:|---:|---:|---:|---:|
| 7 | 21 | 4 | 890 | 737 | 0 |
| 9 | 5 | 0 | 833 | 505 | 0 |
| 11 | 4 | 0 | 753 | 530 | 7 |
| 13 | 8 | 0 | 705 | 573 | 21 |

All four low-rate failures are completed wrong answers. The signed
three-fault explanations for shots 786, 977, 996 and 846 fail alone.
Their proper subsets pass and removing their signed contributions
from the full shots restores the answer. The sampled fault locations
are not uniquely determined by these records.

Several batches informed the design. Only the final low-rate seed
290181 was reserved until after choosing the final rule. In that batch
the original failed 3, 0, 1 and 2 laps and the guarded rule failed none.
The high-rate result still has many wrong answers and rejections,
and the earlier filtered control performs substantially better there.
Zero observed failures at low rate cannot establish a threshold.
In particular we still need to understand the distance-two competition
in `shifted_526` before drawing a scaling conclusion.

## Reproduce

The reference JSON combines sweeps on cached circuits and samples.
The command below regenerates inputs, including both phases for singles.
The cached run reuses a single's phase-zero result if it never leaves
the drift-free fine layer. The sampler can vary with Stim version and
vector instructions. The signed examples can be replayed separately.

```sh
mkdir -p build
python -m unittest tests.test_walk_lake_live
python -m php.walk_lake_guard_trials > build/walk-lake-guard.json
```
