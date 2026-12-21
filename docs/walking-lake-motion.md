# Deriving motion rules for the walking decoder

**The fine layer can have a replaceable motion rule. The upper clocks
need a scaling argument.** An exhaustive calculation gives a small-box
guarantee for the [existing guarded rule](walking-lake-guard.md).
A second argument covers even fine rules that have no such guarantee.
Meanwhile, four physical faults expose a failure in the hierarchy
that increasing distance alone cannot fix.

* [How the fine layer transfers noise to the upper decoder](walking-lake-transfer.md)
  proves a conditional reduction and checks all allowed moves on five schedules.
* [A clock obstruction and a sufficient timer for a pair](walking-lake-drift.md)
  gives the physical construction, the distance argument and a positive
  result for faster timer growth.
* [Balancing timer growth against drift](walking-lake-balance.md)
  extends the calculation to arbitrary isolated even input groups
  with a change to the extra movement substeps.
* [Fine cell](../php/walk_lake_live.py) · [Schedules](../php/walk_lake_overlap.py) ·
  [Trials](../php/walk_lake_contract_trials.py) · [Counts](walk-lake-contract.json)

## Start with the quantity that has to decrease

Use the comoving Z or X grid. Write $u$ for the direction between
absorbing boundaries and $v$ for the compressed transverse direction.
Let $R=\min(5,(d-1)/2)$ and $U=\min(4,R)$. Each snapshot allows
a displacement of at most one step per coordinate, with a diagonal
traversing an open $u$ link and then an open $v$ link. Three snapshots
make a comparison. New detections have age zero. A charge of age
seven promotes before motion. All collisions use XOR, retaining the
youngest contributing age if odd.

For a first design target, take **any number of hits** inside a
rectangle of spans at most $U,R$ and a time interval of span $W$.
A span counts differences, so spans 4 and 5 enclose 30 sites. Start
empty, with no other inputs or exterior influences until the fine
layer drains. Throughout that interval the rectangle is an ordinary
open grid, with all internal links present, no absorbing sites and
no wraparound. It can cross a join if those conditions continue to
hold. Each charge can see the entire rectangle on the full stencil.
The cell never receives a rectangle ID, list of members or global
parity bit.

The target is **zero promotions for even parity and exactly one for
odd parity**, at a site still in the input rectangle. This is an
erosion statement. A single remaining charge can still reach a wrong
logical boundary in a larger experiment.

A useful design inequality is

$$
W+A+B \le H,
$$

where $H$ is the promotion age, $A$ the maturity age and $B$ the
number of fully mature comparisons needed to collapse the support.
If the last input is at $t$, all survivors have age at least $A$ at
$t+A$. The last required comparison is $t+A+B-1$, strictly before
the earliest possible promotion. Require the preliminary rule to
stay in the hull of the inputs so far and to preserve parity, age
ancestry and the open-link constraints. Additional choices made by
that rule can then be optimized independently of this bound.

### What the old rule already guarantees

At age two, if everyone is mature, the guarded rule always allows
distance-one and distance-two candidates. Longer moves require both
endpoints to be isolated within distance two. This is a deterministic
map on occupied sites alone.

There is an elementary reason it must finish if given enough time.
At the first substep choose the lexicographically earliest endpoint
of any closest pair, then its earliest closest partner. They choose
each other. If the closest distance exceeds two, all sites are
isolated and the full stencil reaches them. At distance one the later
endpoint moves to the earlier. At larger distance a coordinate
difference $z>0$ becomes $|z-2|$. Unless some collision already
decreased the population by at least two, the closest distance drops
to at most $\max(1,\delta-2)$ for previous distance $\delta>1$.
For example $(2,1)$ becomes $(0,1)$ and needs one more step.
Re-select a closest pair at each snapshot. Starting at distance at most
four, radii $R,2,1$ ensure a collision in this comparison. Distance
five can occur as the minimum only for two points on opposite extreme
rows. Those two need at most one extra comparison. This gives the
loose bound $\lfloor N/2\rfloor+1$ for $N$ occupied sites.

For the actual time budget, [a second implementation](../examples/walk_lake_mature.cc)
exhausts all occupancy masks. It stores the distinct results of the first
substep and follows each to termination. The [record](walk-lake-mature.json)
includes worst-case witnesses replayed in the Python cell and checks of
the optimized transition against a literal nearest-neighbor search.

| d | Fully visible sites | Initial masks | Distinct first images | Exact worst $B$ | Sufficient input span $W$ at $H=7,A=2$ |
|---:|---:|---:|---:|---:|---:|
| 7 | 4 × 4 | 65,536 | 1,842 | 2 | 3 |
| 9 | 5 × 5 | 33,554,432 | 281,915 | 3 | 2 |
| ≥11 | 5 × 6 | 1,073,741,824 | 3,899,127 | 4 | 1 |

The maxima concern an arbitrary mature snapshot without expiry.
The last column uses them before any expiry can occur. Those spans
are sufficient, with no claim of tightness for histories of raw hits.

### Derive a one-comparison rule

To get $B=1$, make each substep shrink the bounding rectangle. In
each axis independently ask whether there is an occupied coordinate
strictly lower, strictly higher, or at least two higher. These are
three OR reductions over the visible charges.

| Local observation along one axis | Step |
|---|---:|
| A lower coordinate exists and no higher one does | −1 |
| No lower coordinate exists and one at least two higher does | +1 |
| Otherwise | 0 |

On an interval $[l,h]$ of width at least two this is exactly clipping
to $[l+1,h-1]$. At width one both ends go to $l$. At width zero
nothing moves. XOR can only shrink the resulting support further.
Thus a box of maximum span $R$ takes at most $\lceil R/2\rceil$
substeps, independent of density and without pairing. In substep $j$
starting at zero the direction calculation needs radius
$\max(1,R-2j)$, still capped at four in $u$. The maturity and deadline
checks keep the full original stencil. A blocked combined step holds.
The proof assumes the open rectangle precisely to exclude that case.

I implemented two uses of this rule as optional schedules.

* **Pure** waits whenever a newborn is visible, including at the cell
  itself. Otherwise it contracts. Within the assumptions it finishes
  by the comparison after the final input for $W\le5$.
* **Deadline** uses the guarded proposals until there is a visible
  age-six charge and **every** visible charge is at least age two.
  Then it contracts. Each substep reevaluates these conditions.
  This covers $W\le4$ and keeps the early proposals available.

Why can the deadline version forget its trigger between substeps?
Consider the first actual promotion at tick $p$. A charge of age six
must have survived all three substeps at $p-1$ along its ancestry.
Every charge sees such a trigger throughout that comparison. Since
$p-1$ is at least two ticks after the last input, everyone is mature.
The comparison therefore contracts to at most one charge, and there
are no later inputs. If the trigger dies earlier, repeat the argument
at the first promotion that actually occurs. All survivors eventually
expire. Parity proves the claim.

Neither variant adds persistent fine state. Empty and ages 0 through
6 still fit in three bits. Deadline adds transient reductions and
looks across the full stencil on all three substeps. The simulator
caches only wiring. Circuit area and timing remain unmeasured.

## Where that guarantee helps and where it doesn't

For each rule I ran the same 1,456,284 phase trials from the prior
[guard study](walking-lake-guard.md). This sums overlapping families,
including both phases. The table counts wrong completed signs.
There were no rejections or unfinished cases on these families.

| Family, distances 7 through 13 where applicable | Trials | Guarded | Pure | Deadline |
|---|---:|---:|---:|---:|
| Boundary and two pairs | 200,988 | 0 | 15,338 | 0 |
| Six successive columns | 1,161,504 | 0 | 0 | 0 |
| Six successive rows | 54,648 | 0 | 0 | 0 |
| Transverse contact, shot 16 | 31,080 | 1,130 | 1,824 | 1,130 |
| Shot 416, memory and parallel joins | 840 | 0 | 0 | 0 |
| Shot 526 | 7,224 | 248 | 0 | 382 |

**An instructive failure.** Take the d = 11 Z grid of F2 with a
boundary error D6253 and two interior faults D6289–6300 and
D6311–6922. The true mask is 18. The entries below are occupied
$(u,v)$ after each comparison.

| Tick | Guarded and deadline | Pure |
|---:|---|---|
| 10 | (1,4), (5,0), (6,0), (7,0) | Same |
| 11, new hit at (8,0) | (1,4), (7,0), (8,0) | (3,2), (5,0), (6,0), (7,0), (8,0) |
| 12 | (1,4) | (6,0) |
| Phase-zero finish | Left exit, mask 18 | Right exit, mask 0 |

The charge at 1 sees 5 but cannot see the newborn at 8. It moves
while the nearer charges wait. The support spans seven columns, so
the premise of common visibility fails. Even a correct reduction
to odd parity says nothing about which side of the cut that survivor
occupies. The [regression](../tests/test_walk_lake_contract.py)
checks this trace. The deadline variant also has costs. On shot 526
it adds 2, 80 and 52 failures at d = 7, 9 and 11. All three rules
pass that family at d = 13.

## Whole walking laps

I kept 18 rounds per contact, 18 between windows, the unfiltered
input, timers (7, 6, 8) and the T+42 frame schedule. A fourth control
keeps the old guarded rule and slows both upper drifts from period
two to six. Each cell below is failures per 1,024 noisy NARROW laps,
with rejected laps in parentheses. All other failures are finished
wrong signs. The same phase-zero shots feed all four models at each
rate and distance. Seed 918743 was new for this comparison. Occupied
idles use $p/10$ and other noisy locations use $p$.

| d | p | Guarded | Pure | Deadline | Guarded, period 6 |
|---:|---:|---:|---:|---:|---:|
| 7 | 0.0001 | 1 (0) | 4 (0) | 1 (0) | 6 (2) |
| 9 | 0.0001 | 0 (0) | 13 (0) | 0 (0) | 0 (0) |
| 11 | 0.0001 | 0 (0) | 3 (0) | 0 (0) | 0 (0) |
| 13 | 0.0001 | 0 (0) | 5 (0) | 0 (0) | 2 (2) |
| 7 | 0.001 | 715 (0) | 1,012 (0) | 720 (0) | 851 (106) |
| 9 | 0.001 | 507 (0) | 1,022 (0) | 516 (0) | 577 (142) |
| 11 | 0.001 | 512 (11) | 1,023 (80) | 508 (10) | 587 (217) |
| 13 | 0.001 | 565 (21) | 1,022 (187) | 558 (18) | 581 (243) |

The small low-rate counts cannot distinguish guarded from deadline.
Slower drift gives attraction more time and leaves less room to
reach an absorber before surgery deadlines. At d = 13 and high noise,
finished wrong answers fell from 544 to 338 while rejections rose from
21 to 243. For the separate [four-fault centered pattern](walking-lake-drift.md),
the guarded and deadline rules failed both phases at every tested d.
Pure happened to clear it. Period six with the guard failed 4, 3, 2
and 1 of six phases, respectively. These observations do not select a
scaling rule.

## What to carry into the proof

Keep the current guarded fine rule as a finite-distance baseline.
For the asymptotic argument use the [signed transfer lemma](walking-lake-transfer.md).
It needs bounded charge trajectories and a local representation of
each elementary move. It doesn't require a proof that every local
choice was a good pairing. This preserves room to improve the fine
rule without changing the upper proof.

The next target is **linear erosion on a timed message layer** for
arbitrary staggered inputs and residual fields, with explicit allowance
for how much spread occurred before promotion. The [centered pair](walking-lake-drift.md)
already distinguishes timer growth factors three and four in a flat
memory. Then determine the surgery spacing that supports those clocks
and prove the frame and absorption conditions at a single transition.
The [overlap argument](walking-lake-overlap-proof.md) needs those
pieces before it applies to simultaneous operations. These experiments
change the software decoder only.

## Reproduce

The archived runs reuse the existing compiled geometries and Stim
circuits. The Python entry points rebuild them from source. Stim version
and vector instructions can change the sampled records.

```sh
mkdir -p build
c++ -std=c++20 -O3 examples/walk_lake_mature.cc -o build/walk_lake_mature
build/walk_lake_mature > build/walk-lake-mature.json
python -m php.walk_lake_contract_trials > build/walk-lake-contract.json
python -m php.walk_lake_lift > build/walk-lake-lift.json
python -m php.walk_lake_drift > build/walk-lake-drift.json
python -m unittest tests.test_walk_lake_contract tests.test_walk_lake_lift tests.test_walk_lake_drift
```
