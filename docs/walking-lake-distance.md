# What survived increasing the distance?

We kept the [full moving NARROW route](walking-lake-overlap.md) at 18
comparisons per contact and 18 disconnected comparisons between contact
windows. **Increasing the distance removed the wrong completed answers
in the original two-edge sweep. It left a repeatable class of rejections.**
A revised local rule fixes both in this experiment. It also passes the
simultaneous-operation tests below. The
[follow-up on the four three-fault failures](walking-lake-triples.md)
tracks them through distance 13.

[Run data and physical fault locations](walk-lake-distance.json) ·
[Experiment](../php/walk_lake_distance.py) ·
[Decoder](../php/walk_lake_overlap.py) ·
[Cell update](../php/walk_lake_route.py)

## Which failures were local?

For each of the 14 join or split times T, choose a check on a participant
at T−1 or T. Take two different projected circuit edges sharing that
check, including one-ended edges. Cancel the shared hit and deduplicate
by the surviving spacetime pattern and the ten-bit logical sign mask
at this switch. Run every offset of the drift clock, including both
check sectors. Fail a trial if a completed answer has any wrong sign,
if the decoder rejects, or if any charge or message survives the drain.

| d | Rounds | Signed patterns | Original trials | Wrong completed | Rejected | Revised trials | Revised failures |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 7 | 336 | 74,647 | 746,470 | 554 | 2,699 | 298,588 | 0 |
| 9 | 280 | 132,579 | 1,325,790 | 0 | 2,889 | 530,316 | 0 |
| 11 | 336 | 206,907 | 2,069,070 | 0 | 3,554 | 827,628 | 0 |

The original arrival clock has ten phases. The revised one has four.
The circuits use three, two and two physical turns respectively to return
to the same input/output sites. This changes the endpoint storage times.
There were no undrained fields. Counts weight different patterns equally.

The [circuit audit](../php/walk_lake_real.py) checks whether a projected
string can be made by two intact physical faults. It asks Stim to explain
each edge with the **entire** signed signature of a single channel, and
requires two distinct channel locations. Alternative Pauli errors at
one depolarizing location cannot be used together. All 9,696 failures
have witnesses, covering 4,060 distinct signed switch patterns. The
following two replays at the first XX join distinguish the mechanisms.
Here P = d + 1 in the comoving check coordinates (time, x, y). The
expected mask is 576 in both cases.

* **Across the center.** Hits at (T−1, P+2, 5) and (T+1, P, 3)
  start on columns 5 and 3. Set (phase + T) mod 10 to 9.
  At d = 7 an outward drift puts the two charges on columns 6 and 2
  in different layers. They reach opposite exits and give mask 32.
  At d = 9 the right charge can take another outward step and remain
  inside the patch. The pair meets by T+18. At d = 11 both start in
  the same half and meet by T+7.
* **Near the outside edge.** Hits at (T−2, P+2, 1) and (T, P, 3)
  start on columns 1 and 3. Set (phase + T) mod 10 to 1. On tick T
  the drift removes the first charge before the second can interact
  with it. The survivor promotes at T+3 and T+9. It gets only two
  further steps at T+10 and T+20. It expires off the seam at T+21
  and the decoder rejects. This entire trace repeats at d = 7, 9 and
  11. Increasing the width leaves the nearby exit, drift and deadline
  in place. With the same timers I expect this failure to persist.

The JSON's `translated` entries contain the actual detector IDs and two
physical locations for each replay at each distance. A rejected frame
is never counted as a completed answer.

## The revised automaton

Use `rotated_schedule(geometry)`. The default `Schedule(geometry)` retains
the earlier experiment for comparison. Changes affect the classical
update alone. The three full-resolution slices run continuously with
the original two extra motion substeps per comparison. Upper levels
have the original message and motion rules. There is no input filter,
graph search, new quantum wait, or reset at a change of geometry in the
candidate.

1. Give the bottom slice five ticks to interact locally without outward
   drift. Set the timeouts to (5, 4, 12). Total delay to level 2 stays
   nine, the top timer is still armed on [T+9, T+27), and the nominal
   frame deadline stays at T+42. As an intermediate control, drifting
   the upper two slices every six ticks already clears the shared-check
   sweep at all three distances, 2,484,798 pattern/phase trials.
2. On the bottom slice only, account for the stagger of a rotated grid.
   In the bulk, compressed row v represents transverse coordinate
   2v + ((u+s) mod 2), with s = 0 for Z checks and 1 for X checks.
   In the column to the left the second physically adjacent row is
   v+1 when u+s is odd and v−1 otherwise. If the left link and then
   that vertical link are open and the destination is occupied, give
   this motion priority. Use old occupancy, XOR simultaneous arrivals,
   and emit no new trail at the mover's old site. This is a fixed
   two-link dependency. A hardware implementation would have to
   budget for it. D3665–D3674 and D3688 reproduce a wrong exit without
   this change.
3. Drift the upper slices every **four** comparisons. At the simultaneous
   joins at row 159, D42422–D42703 and D42745 can leave a survivor on
   column 4 with only two outward steps before expiry under six-tick
   drift. This example and 1,314 rejected trials in the two-contact
   window clear with the faster clock.
4. An age-zero charge on the bottom slice only follows messages of
   age zero or one. Older charges still see the whole field. Direct
   occupied-neighbor motion still takes priority. This stops an older
   trail from pulling a fresh pair apart. The example D88568 on row
   320 and D89281–D89521 on rows 323–324 fails at all four offsets
   without this rule. It first appeared in low-noise shot 674.

The layer-1 condensing window changes to [T+10, T+23). Transverse links
on levels 0, 1 and 2 are open over [T, T+23), [T+5, T+27) and
[T+9, T+39). In particular, the last three ticks on the top slice can
overlap the next physical join. The model uses the same offline sign
taps and ideal final frame XORs as the earlier experiment.

## Simultaneous operations

**Keep preparation on the join and readout on the split.** Each patch
lifetime owns its state. In the sector where the first or last checks
are random, the temporal face and the corresponding seam lip must have
the same frame tap. The [paired experiment](../php/walk_lake_combined.py)
checks both sides of that identity on the simultaneous and separated
circuits. It also checks the resulting decoded frames.

At d = 7, move preparation nine rounds earlier and readout nine rounds
later in the control circuit only. All contacts stay at their original
times. For each of eight preparations and eight reads choose one edge
incident on the first or last random-check comparison of the patch and
one on the corresponding seam comparison. Match each edge in the two
circuits relative to its own event. Recompute the correct signed XOR in
each circuit. Keep the drift phase fixed relative to the seam.

| d = 7 test | Pattern or pair × phase trials | Failures |
|---|---:|---:|
| Matched, simultaneous circuit | 372,468 | 0 |
| Matched, separated circuit | 372,468 | 0 |
| Only present in simultaneous circuit | 193,480 | 0 |
| Only present in separated circuit | 184,588 | 0 |
| Disjoint pair within one contact | 21,265,600 | 0 |
| One edge on each of two parallel contacts | 11,872,128 | 0 |
| Four rows of unmerged F1 memory | 889,468 | 0 |

The two controls have different correct frames in 23,040 matched trials.
For instance, at the row-123 F1 preparation, two one-ended edges on
row 124 each carry mask 64. Their XOR vanishes. Preparing F1 on row
114 moves the first hit to row 115 with mask zero. The seam hit keeps
mask 64. The decoder returns zero in the simultaneous circuit and 64
in the control.

For the last three rows the [pair sweep](../php/walk_lake_disjoint.py)
requires disjoint detector sets in the same sector. It enumerates
assignments without deduplicating their XOR. At each join or split
either end of an edge can touch either participant at T−1 or T. The
parallel test covers all three windows with two simultaneous joins and
their splits. In memory, both edges start on F1 in rows 15–18. These
families overlap. They do not enumerate arbitrary pairs in the lap.
The two sectors have independent state and share only the output XOR
and rejection flag.

The new rule also passes all 9,526,488 projected single-edge/phase
checks across the three distances. At d = 7, the [successive-switch
check](walking-lake-overlap.md#did-one-fault-have-time-to-affect-the-next)
finds every earlier field empty by the corresponding arrival cutoff.
That covers 119,532,044 pairs by independence. The same-contact test
alone sends 2,072,780 trials to level 1, 171,601 to level 2 and 1,307
to the temporary seam absorber.

A longer memory test fixes a one-ended hit on F1 and starts a disjoint
two-ended edge up to nine comparisons earlier or later. The anchor is
row 20 at d = 7 and 11, row 10 at d = 9 to avoid the first join. All
135,744, 300,384 and 561,088 trials respectively by increasing distance
pass. Allowing newly arrived charges to follow every message gave 20
wrong results at d = 7, with the pair arriving three or four ticks later.

## What still fails?

Each entry below counts failed **whole NARROW operations** in 1,024
shots at drift phase zero. Stim 1.16.0 seed 1001 supplies the same
shots to each model at a given distance and rate. Gates, resets and
readouts use p, occupied idles use p/10. Ideal endpoint probes score
all ten signs. Rejections count as failures.

| d | p | Original | Six-tick control | Rotated, all messages | Same with pair cancellation | Revised automaton |
|---:|---:|---:|---:|---:|---:|---:|
| 7 | 0.0001 | 19 | 15 | 6 | 2 | 1 |
| 9 | 0.0001 | 7 | 4 | 2 | 0 | 1 |
| 11 | 0.0001 | 6 | 3 | 0 | 1 | 0 |
| 7 | 0.001 | 920 | 1,008 | 961 | 488 | 803 |
| 9 | 0.001 | 830 | 983 | 832 | 329 | 516 |
| 11 | 0.001 | 845 | 996 | 803 | 288 | 378 |

The optional `pair_first` control buffers one row. It greedily cancels
two occupied endpoints of a physical one-fault link in precompiled
disjoint stripes, leaving all boundary exits to the automaton. At high
noise this helps substantially. Against the same unrestricted-message
control it introduces **1,455 wrong answers and 34 rejections** in the
same-contact test, plus 86 wrong answers in memory. It stays off.

With a second seed, 74021, the revised low-noise counts were again
1, 1 and 0. Each of the four wrong shots admits a three-edge subset
that reproduces a wrong completed answer by itself at every phase.
Every single and every pair from that triple passes at every phase.
Removing the triple's detector and sign contribution from the original
shot leaves a passing shot at the sampled phase. Stim identifies three
distinct physical channels with those exact signatures. These are
possible explanations. The sampled detector record does not identify
the actual fault locations.

For example, at d = 9 seed 1001, shot 782 contains D96112–D96674,
D96660, and D96694–D97276. Three X-basis measurement flips on qubits
1894, 2663 and 2385 suffice. The first occurs after 1,230 circuit ticks
and the others after 1,236. Their correct net mask is zero. See
`replays.triples` for all four reductions and channel locations.

The [next study](walking-lake-triples.md) translates these triples
in space and time, varies distance and checks which effects follow the
outer boundary, the split and the patch center. The high-noise regime
is still poor. Two small low-rate samples and selected pair families
cannot determine a threshold. The experiment does not change the RTL,
establish an adaptive decision deadline or revisit the fault-tolerance
argument.

## Reproduce

With the walking dependencies installed, run from the repository root.
The full sweep includes compiling the physical circuits, multiple clocks
and the large pair controls. Allow substantially longer than the tests.

```sh
mkdir -p build
python -m php.walk_lake_distance > build/walk-lake-distance.json
python -m unittest tests.test_walk_lake_overlap
```

The [reference data](walk-lake-distance.json) combines the individual
sweeps. For single signatures the recorded runs replayed later phases
only for trials that reached level 1. Level 0 has no drift, so a shot
that never promoted has phase-independent evolution. The reproduction
command runs those phases explicitly as well.
