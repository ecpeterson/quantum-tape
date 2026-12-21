# Can the automaton do without a filter?

The [follow-up on local motion](walking-lake-guard.md) traces shot 201,
tests a rule that protects nearby pairs and replays the remaining failures.

**Yes for the two distance-13 examples and the four original shots.**
I changed the motion of charges on the bottom layer. At distances 9, 11
and 13 it also clears all 2,403,240 mixed trials from the
[previous study](walking-lake-triples.md). At distance 7 there are still
2,523 wrong answers. For whole noisy operations the filtered decoder
continues to do better.

[Run data and physical witnesses](walk-lake-live.json) ·
[Cell rule](../php/walk_lake_live.py) ·
[Hierarchy](../php/walk_lake_overlap.py) ·
[Experiment](../php/walk_lake_live_trials.py)

## What did the filter buy?

The previous filter uses the circuit's possible one-fault links, including
whether a detector has a one-ended alternative. It buffers three comparisons
so that proposals in either time direction can be settled before a hit
starts moving. Its chief advantage is that it can keep an easily identified
pair from ever disturbing an unrelated charge. The proposal rule is local
enough to implement as cells. Simply relocating it would retain the same
link information, latency and pairing decisions.

I first disabled just that step on the previous extended clock. This
fixes three of the four original shots but loses shot 782 and fails
9,768 of 21,560 simplified seam trials. The two d = 13 cases are unchanged.
In both, two hits propose to the same target. No pairing is accepted.
The difficult decision was already the automaton's.

## The new bottom layer

Use `live_schedule(geom)`. The simulation accepts one row at a time,
with no filter delay, no one-fault adjacency table in the update,
and no history of previous input rows. It still needs the current
geometry, detector coordinates, and frame taps, as do the other models.
The physical circuit keeps the 18-round contacts and 18-round gaps.

1. Apply the current walls. On level zero, advance the age of each
   existing charge. Transfer one reaching seven to level one. XOR the
   fresh syndrome into the remaining charges at their cells, assigning
   age zero to new charges. Each detector pays its frame tap on entry.
2. Perform three synchronous moves, sampling the live state afresh
   after each move. The three radii in compressed check coordinates
   are (4, 2, 1), with (3, 2, 1) at d = 7. The first radius is capped
   at half the number of interior columns to limit attraction between
   opposite boundaries. Age advances once per comparison.
3. An age-zero charge neither attracts nor moves. It can still disappear
   by XOR at its own cell. At age one it can interact with immediately
   adjacent active charges. At greater distances both ends must be at
   least two comparisons old.
4. Choose the closest eligible charge in the square of the current
   radius. Sort the fixed offsets by maximum coordinate difference,
   then by signed (Δu, Δv). All observations follow open links along u
   then v. A charge takes one step toward its target along each differing
   coordinate. For adjacent charges only the endpoint looking toward a
   negative lexicographic offset moves, so two isolated neighbors meet
   instead of exchanging positions. There is no reservation or mutual
   agreement. Combine arrivals by XOR and keep the youngest age on odd
   parity.

This is a finite-state cellular rule with a larger neighborhood than the
earlier bottom layer. A cell needs eight persistent states (empty or ages
0 through 6). The largest square has up to 80 other sites. Its ports can
be implemented by fixed local relays and a priority circuit. The three
successive moves must fit in a comparison. Neither wiring cost nor timing
has been established in RTL. The simulator caches the port map for a given
set of open links and walls. It never follows a chain of occupied sites.

One useful bound follows directly from the update. If t is the last
input comparison, every remaining fine charge has age at least j after
comparison t+j. Motion preserves age, and a collision can only retain
an age that was present. The fine layer is therefore empty by t+7.
This says nothing about the logical sign of a promotion or how quickly
the upper layers dispose of it.

The two upper layers retain the directional messages, votes, promotions
and outward drift of the previous Lake-style model. This bottom rule is
our own. The timeouts are (7, 6, 8) and the drift periods are (off, 2, 2).
The top layer still becomes timed at T+13 and the nominal frame deadline
is T+42, with no extra three comparisons for the filter. The geometry
controls and the classical frame are still idealized. The defaults and
the two-ring RTL are unchanged.

## Where the distance-13 error went

At the first XX join T = 79, two faults share a detector and the third
is disjoint. Four hits survive. In the old decoder 7 and 6 cancel first,
leaving columns 9 and 5. The signal from the later charge fails to reach
the older one before it promotes. They eventually leave by opposite sides,
returning mask 32 instead of 576. Moving the pattern two columns to the
left produces a timeout and a rejection.

The table follows the first replay in local (u, v) coordinates. The
second follows the same trajectory with two subtracted from each u.

| Comparison | Fresh hit | Charges after this comparison |
|---|---|---|
| T−2 | (9, 2) | (9, 2) |
| T−1 | — | (9, 2) |
| T | (7, 1) | (9, 2), (7, 1) |
| T+1 | (6, 0) | (9, 2), (7, 1), (6, 0) |
| T+2 | (5, 0) | (8, 1), (5, 0) |
| T+3 | — | (8, 1), (5, 0) |
| T+4 | — | empty |

At T+2 the charge at 9 steps toward 7 **in the same update** that
7 and 6 annihilate. The hit at 5 is too young to interfere. At T+4
the survivors move to (7, 0) and (6, 1), then collide. Both replays
give 576 in both phases, entirely on level zero.

## How general was that fix?

The mixed sweep picks two edges sharing a check around the first XX
join, then adds a nearby disjoint edge. Inputs are deduplicated by
signed syndrome and tested at both clock phases. These are targeted
projected inputs. They carry no probability weights.

| d | Trials | Previous extended, filtered | Same clock, filter off | New clock, one move | New clock, three moves |
|---:|---:|---:|---:|---:|---:|
| 7 | 228,932 | 6,608 | 2,470 | 2,523 | 2,523 |
| 9 | 461,226 | 200 | 146 | 0 | 0 |
| 11 | 774,190 | 207 | 171 | 102 | 0 |
| 13 | 1,167,824 | 328 | 328 | 304 | 0 |

Counts include rejections, wrong answers and undrained state. All
remaining failures at 11 and 13 in the one-move column are rejections.
Both named d = 13 examples already pass with one move. The larger sweep
is what argues for the extra moves. The new schedule also passes all
28,638 phase trials of the 14,319 physically certified placements from
the four original examples and their variations.

**A remaining d = 7 failure** has a boundary hit D11627 and the two
edges D11860–D12100 and D11862–D12100. The middle detector disappears.
At T−3 there is a hit on column 1, followed at T−2 by hits at 2 and
4. At T−1 the first two cancel. The survivor at 4 drifts out the wrong
side. Both phases give 0 instead of 608. All proper subsets pass. The
filter bypass on the old clock gets this particular case right.

## Why limit the dwell?

Giving the old charge longer to find a partner can also make it survive
until a much later hit resets its age. In a longer-dwell prototype,
D42461 at 157 was still present when D45840 and D45854 arrived at 167.
The first two cancel on the same cell. The new seam charge then survives
to the split at 177 and gets assigned to the wrong boundary. This
two-fault example came from d = 7, seed 74021, shot 26. It motivated
testing pairs throughout the contact, beyond the short windows around
geometry changes. With the seven-tick dwell the first charge has already
promoted when the later pair arrives.

Motion speed also matters close to a split. Hold the bottom timeout
at eight for a controlled comparison. D15960–D16229 and D16525–D16807
leave two charges one step apart just before the first split if there
is only one move per comparison. One lands on the closing seam. Both
phases then give 576 instead of zero. Three moves at that same timeout
clear the error, as does the final schedule. See `before_split` in the
reference data for this comparison.

All the following checks pass under the final schedule. Counts include
phase repeats and can overlap between families.

| Family | d | Trials |
|---|---|---:|
| Singles | 7, 9, 11 | 4,763,244 |
| Two edges sharing a check at a switch | 7–13 odd | 1,423,492 |
| Boundary hit and delayed memory pair | 7–13 odd | 968,480 |
| Join singleton and later edge incident on the seam, all ten contacts | 7–13 odd | 4,263,692 |
| Disjoint pairs throughout three selected contacts | 7–13 odd | 24,164,272 |
| Connected three-edge paths at switches | 7, 9, 11 | 2,953,014 |
| Disjoint pairs at one switch, across parallel contacts, or in memory | 7 | 17,013,598 |

The full-contact test uses the first XX, the first ZZ and one ZZ from
the first simultaneous window. The earlier hit of each edge lies between
the comparison before join and the split, inclusive. Use singletons on
the seam or adjoining columns, and two-ended edges touching the seam.
The old simultaneous versus padded corner controls also pass at d = 7.
The earlier independence check covers 59,766,022 successive-switch
pairs there after the single tests.

## Whole noisy NARROW operations

Each low-rate entry covers 3,072 shots across seeds 1001, 74021 and
20491. Each high-rate entry covers 1,024 shots at seed 1001. The two
models see the same shots at phase zero, with noisy gates, resets and
readouts at p, occupied idles at p/10, and ideal endpoint probes. The
filtered column uses the [previous filter-only results](walk-lake-triples.json).

| d | Filter at 0.0001 | Live at 0.0001 | Filter at 0.001 | Live at 0.001 |
|---:|---:|---:|---:|---:|
| 7 | 0 | 7 | 219 | 890 |
| 9 | 0 | 1 | 81 | 833 |
| 11 | 0 | 3 | 32 | 753 |

All 11 low-rate failures are wrong completed answers. I found ten
three-fault explanations and one four-fault explanation (d = 11, shot
571). Stim supplies distinct physical channel locations for each set.
Every set fails in isolation at the sampled phase. All its nonempty
proper subsets pass in both phases. Removing the signed contribution
also leaves a passing record in every case. These are possible causes.
The record does not reveal the actual sampled fault locations or prove
that a smaller physical explanation is impossible.

An instructive next case is d = 11, seed 20491, shot 201. A boundary
hit at column 10 precedes two interior pairs. The active charges at
5, 6 and 7 leave a survivor at 6 just as the last hit at 4 arrives.
The older charge at 10 is now within reach of 6. They can interact
while 4 is still too young to help. This is the same attraction that
rescued the earlier four-hit pattern, this time pulling a boundary
charge into an unrelated pair.

I would keep the unfiltered rule for studying that competition and the
filter as a performance control. The data establish neither a need for
filtering nor a threshold. These are finite, empirically tuned rules,
and the upper hierarchy still needs its own scaling argument.

## Reproduce

Run from the repository root with the walking dependencies installed.
The reference JSON combines individual sweeps. For singles it reuses
the phase-zero answer when a trial never leaves the drift-free first
layer. The full command runs both phases explicitly. Sampled records
can depend on Stim and the host's vector instructions.

```sh
mkdir -p build
python -m unittest tests.test_walk_lake_live
python -m php.walk_lake_live_trials > build/walk-lake-live.json
```
