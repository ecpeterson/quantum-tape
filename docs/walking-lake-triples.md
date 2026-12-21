# What broke in the four three-fault shots?

**One failure follows a moving seam out to distance 13.** Two later
measurement pairs can repeatedly reset the age of a defect, so it misses
the time window for reaching the old boundary. Making the patch wider
does nothing to those local timings. A new local filter fixes this and
the other three examples, including their tested translations. A wider
search then found physical triples that still give **wrong completed
answers and rejections**. Both changes to the decoder are opt-in.

The [unfiltered follow-up](walking-lake-live.md) revisits both
distance-13 examples and tests the entire mixed family again.

[Measurements and physical fault locations](walk-lake-triples.json) ·
[Experiment](../php/walk_lake_triples.py) ·
[Input filter](../php/walk_lake_leaf.py) ·
[Decoder clocks](../php/walk_lake_overlap.py) ·
[Cell update](../php/walk_lake_route.py)

## Four replays

I kept the moving NARROW circuit at 18 comparisons per contact and 18
disconnected comparisons between windows. The baseline is the unfiltered
`rotated_schedule` from the [two-fault study](walking-lake-distance.md).
The shot numbers refer to that study's low-noise samples. Each triple
is a possible physical explanation of its syndrome. The measurement
record alone cannot identify the faults that actually occurred.

The column coordinate u runs between the two absorbing boundaries for
the sector in question. The other coordinate v labels staggered rows.
Masks below pack the ten logical signs into an integer. A rejected frame
has no usable answer. For each original triple the baseline returns the
wrong mask at every drift phase, although all three singles and all
three pairs pass at every phase.

| Shot | d, seed | Location | Baseline → correct mask | What the new filter passes on |
|---|---|---|---:|---|
| 513 | 7, 1001 | F3, Z, rows 188–190 | 4 → 0 | Nothing |
| 358 | 7, 74021 | F1, Z, rows 178–179 | 0 → 2 | Both boundary hits |
| 782 | 9, 1001 | W4, X, rows 204–206 | 512 → 0 | One hit at u = 8 |
| 72 | 9, 74021 | F0, Z, rows 59–68 | 0 → 16 | The original seam hit |

* **513.** Three faults each give a pair spanning successive comparisons.
  The two hits at 188 annihilate each other. Two more disappear at 189.
  That leaves (5, 0) and (2, 3) too far apart to meet before promotion.
  They drift to opposite exits across the join at 195. Keeping the hits
  near the center as the patch grows reproduces the problem.
* **358.** Just after the split at 177, opposite boundaries contribute
  hits at u = 1 and 6. An extra pair occupies 4 and 5. At 179 the
  automaton has survivors at 1 and 5. By 182 they attract and annihilate,
  losing the boundary correction. Separating the boundaries cures the
  tested cases from d = 9 onward.
* **782.** W4 was born at 202. Alongside two pairs there is one hit at
  the upper boundary. By 207 the odd charge is at u = 4, in the wrong
  half of the patch. Widening this patch helps. Moving the same arrangement
  just before a join can instead cause a timeout.
* **72.** The first horizontal ZZ contact starts at T = 58. A hit at
  u = 9 on row 59 lasts until the first half of a pair at u = 8 cancels
  it at 63. The second half arrives at 64 with age zero. A diagonal pair
  at 67–68 repeats the process. The last survivor promotes too late to
  use the correct pre-merge boundary. This is a timing problem even
  when all three faults are close to that boundary.

## What persists with distance?

I moved each template by up to 18 comparisons in either direction,
varying transverse position and checking every edge and sign against
the destination circuit. The internal pattern 513 slides across the
width. For 358 the singletons stay at opposite boundaries while the pair
slides. For 782 and 72 the offset from the upper boundary stays fixed.
I excluded missing or ambiguous addresses and overlapping hits. Stim
had to find three distinct physical circuit channels producing the
specified complete signed edges for each accepted placement.

Each entry counts **baseline failures / trials**, including all four
clock phases. A dash means the exact pattern was unavailable. The walk
phase changes which diagonals are possible, so I also shifted just the
last diagonal of 72 by one comparison in either direction.

| Test | d = 7 | d = 9 | d = 11 | d = 13 |
|---|---:|---:|---:|---:|
| 513 | 309 / 380 | 434 / 936 | 662 / 1,900 | 734 / 3,116 |
| 358 | 528 / 528 | 0 / 1,056 | 0 / 1,760 | 0 / 2,640 |
| 782 | 252 / 252 | 336 / 336 | 0 / 420 | 0 / 504 |
| 782 moved to F1 just before the first XX join | 32 / 32 | 32 / 32 | 22 / 32 | 10 / 32 |
| 72 | — | 12 / 24 | — | — |
| 72 with the last pair shifted | 16 / 32 | — | 32 / 64 | 40 / 80 |
| Simplified seam test | 960 / 7,840 | 1,200 / 9,800 | 1,440 / 11,760 | 1,680 / 13,720 |

Of the failures for 513, respectively 0, 77, 247 and 555 are rejections.
The moved 782 fails with wrong answers at 7 and 9 and rejections at 11
and 13. All other failures in the table are wrong completed answers.

For the simplified test put a seam hit at T+1, then two consecutive-row
pairs one column inside, starting at T+1+a and T+2+a+b. Vary a and b
independently from 1 through 7. At **every** tested distance, on all
ten contacts, all transverse rows and every phase, the very same six
gap pairs fail — (2,4), (3,3), (3,4), (4,2), (4,3) and (4,4).
That gives a small reproducer independent of the original diagonal.

## A bounded filter and a separate clock experiment

Both candidates pass all **14,319** physical triple placements above,
including the simplified test. There are 57,276 phase trials with the
filter alone and 28,638 with the extended schedule. Families can overlap.
The counts measure coverage of these tests, not their probability.

### Filter only · `rotated_schedule(geom, leaves=True)`

This **does reintroduce a filter**. The earlier greedy `pair_first`
experiment used a fixed order to break conflicts and failed pair tests.
Here the input is frozen for a single simultaneous decision.

1. Connect occupied detectors if the circuit permits a single-fault
   link between them. Each link stays in one comparison or crosses to
   the next. An occupied site with exactly one occupied neighbor and
   no possible one-ended fault proposes to that neighbor.
2. A site receiving exactly one proposal accepts it. Competing proposals
   all fail. Reciprocal acceptances cancel the same pair once. There is
   no second pass on the reduced graph.
3. Pass the remaining hits to the existing three-level local automaton.
   Each input already contributed its frame tap. The taps at the two
   ends of a link XOR to its sign mask, so no extra frame operation is
   needed to remove that pair.

For example, in 358 the hit at 4 can only nominate 5. The hit at 6
has a boundary alternative and cannot nominate 5. This removes 4 and
5 together and preserves both boundary hits. In 72 the two later pairs
are gone before either can reset the older charge.

For row t the last neighbor arrives at t+1, the last incoming proposal
at t+2 and the last acknowledgment at t+3. The software streams one
row per comparison with three rows of delay, plus local port state.
It uses precompiled circuit links and boundary flags, with no access to
the injected fault identities. Geometry advances with the delayed rows.
This leaves the quantum spacing alone and moves a nominal decoder
deadline of +42 to +45 in elapsed comparisons. Hardware delivery of the
links and adaptive feedback timing remain untested.

### Filter plus longer fine dwell · `extended_schedule(geom)`

The filter has no close pair to remove when three connected edges
cancel at their two internal vertices. At d = 11 the path
D28982–D29569–D30165–D30152 gives mask 16 instead of 0 in every
phase with or without the filter. The two leftover endpoints need more
time to meet before outward drift.

I changed the level timeouts from (5, 4, 12) to (9, 4, 8) and the
upper-level outward drift from once every four comparisons to once
every two. The finest level still has no drift. With more time alone,
opposite boundary hits can attract each other again. So a fine message
gets at most min(3, d−5) hops along u, counting either direction.
It can influence motion one further column away. New sources start
with a fresh budget. This needs two extra bits per fine message. The
transverse direction and both upper layers keep their previous range
rules. These parameters are empirical.

The extended schedule passes every trial below. A failure includes
a wrong sign, a rejection, or a charge or message left after the drain.

| Coverage | Distances | Phase trials |
|---|---|---:|
| Single signatures | 7, 9, 11 | 4,763,244 |
| Two edges sharing a check at a switch | 7, 9, 11, 13 | 1,423,492 |
| Boundary hit plus a time-shifted pair | 7, 9, 11, 13 | 968,480 |
| Disjoint pairs at one contact | 7 | 10,632,800 |
| Pairs across parallel contacts | 7 | 5,936,064 |
| Disjoint pairs in memory | 7 | 444,734 |
| Connected three-edge paths at switches | 7, 9, 11 | 2,953,014 |

The path sweep puts an internal vertex on a participant at T−1 or T
for each contact start and stop in both sectors. It includes one-ended
edges, excludes closed paths, and deduplicates by signed syndrome at
each contact, switch and sector. 27,322 trials reach the third level.
The [previous study's](walking-lake-distance.md) simultaneous versus
padded corner checks also pass at d = 7. Another 59,766,022 successive
switch pairs at d = 7 are covered by the independence check after
passing singles. The earlier fields have cleared by the first possible
interaction on each level.

## Where it still breaks

At the first XX join, take two edges sharing a participant check in
the X sector at T−1 or T. Keep one representative per signed remainder.
Add a disjoint third edge incident on a neighbor of a surviving hit.
For a one-hit remainder also try a boundary singleton on the same
patch lifetime within nine comparisons of T. Deduplicate the resulting
signed inputs. This deliberately stresses mixed patterns and covers
only part of the possible three-fault space.

| d | Extended trials | Wrong completed | Rejected | Undrained |
|---:|---:|---:|---:|---:|
| 7 | 228,932 | 6,608 | 0 | 0 |
| 9 | 461,226 | 200 | 0 | 0 |
| 11 | 774,190 | 96 | 111 | 0 |
| 13 | 1,167,824 | 56 | 272 | 0 |

These are projected-edge trials. The [recorded examples](walk-lake-triples.json)
also give actual independent physical channels. In particular, the
example called `mixed` passes the unfiltered decoder at all four sizes.
With the new filter and extended clock it is wrong at 7 and 9, rejects
in one phase at 11, then passes at 13. **The filter can introduce new
failures.** A passing translation at 13 does not resolve the family.

Here are two physical d = 13 cases, both at the first XX join T = 79.
All proper one- and two-fault subsets pass in both phases.

* **Wrong answer.** D65025–D65863, D65863–D66697, D67619–D68625.
  The shared detector cancels, leaving u = 9, 7, 6, 5 at offsets
  −2, 0, 1, 2. Both 7 and 5 nominate 6. Neither proposal wins.
  The automaton cancels 7 with 6 first, then sends 9 and 5 to
  opposite exits. Both extended phases return 32 when the answer is
  576. The baseline and the filter alone reject. Here the clock change
  converts a detected failure into a silent one.
* **Rejection.** Translate two columns toward the lower boundary to
  D65023–D65861, D65861–D66695, D67617–D68624. The residual columns
  are 7, 5, 4, 3. The charge starting at 7 times out away from the
  seam. Both extended phases reject.

## Whole noisy operations

Each cell counts failures per 1,024 operations at p = 0.001, seed 1001,
phase zero. Gates, resets and readouts use p, occupied idles use p/10,
and ideal probes score the ten signs. The [baseline](walk-lake-distance.json)
uses the same samples. Rejections count as failures.

| d | Baseline | Filter only | Filter and extended clock |
|---|---:|---:|---:|
| 7 | 803 | 219 | 338 |
| 9 | 516 | 81 | 199 |
| 11 | 378 | 32 | 73 |

At p = 0.0001 both candidates passed 3,072 shots at each of 7, 9 and
11, combining seeds 1001, 74021 and 20491. Two seeds supplied the
original examples. These are useful regression samples and give little
information about rare triples or a threshold.

The [follow-up](walking-lake-live.md) isolates the contested
three-hit chain in the d = 13 examples. The longer dwell helps connected
paths but performs worse on the noisy operations than the filter alone.
Neither candidate is ready to replace the decoder in RTL or support a
fault-tolerance argument.

## Reproduce

Run from the repository root with the walking dependencies installed.
The full run builds four physical circuits and sweeps millions of inputs.
The reference JSON combines individual sweeps. For singles it reuses
the first phase on shots that never leave the drift-free fine level.
The full command tests both phases explicitly.

```sh
mkdir -p build
python -m unittest tests.test_walk_lake_triples
python -m php.walk_lake_triples > build/walk-lake-triples.json
```
