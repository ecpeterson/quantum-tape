# Closing the Bell seam on time

[Physical port](walking-lake-aperture.md) · [Original short-contact argument](walking-lake-short.md) · [Paired results](walk-lake-seam-time.json) · [Tests](../tests/test_walk_lake_seam_time.py)

**Decision.** Keep the one-pitch forward walk, the original closing
times, and all original transverse links. When L1 closes, use the age
of a charge already sitting on its seam to decide which boundary sign
to apply. The [forward Python handoff](../php/walk_lake_flyby.py) uses
this rule. At $d\ge11$ the decoder is unchanged even on adversarial
inputs. The switched-loop RTL and the reversing comparison retain
their long schedules.

## Why keeping all the links open failed

Take two fresh Z patches W5 and D5. They measure XX from $J$ through
$S-1$, where $S=J+P$ and $P=2d+2$. A charge on the facing boundary has
two possible signs. In the [live chart](walking-lake-adaptive.md#3-signed-surgery-with-a-moving-reference)
the old boundary pays the D5 sign and flips the XX meter. The new
boundary pays just the D5 sign. The choice determines which end of
the measurement interval explains a surviving detection.

For the [two reset faults](walking-lake-short.md#a-silent-two-fault-failure)
at offsets 0 and 7, Fine cancels the first two detections. The third
appears at 8 and enters L1 at 15. Its twelve-tick timer would expire at
27. L1 closes at 23 for $d=7$, or at 27 for $d=9$, with the wall winning
a tie. The original decoder assigns the new sign. The correction needs
the old one.

Keeping L1 open until 28 lets that charge promote to L2, which has
the right old label at 27. This corrects all 3,158 failing XX cases
in the distance-seven sweep restricted to two faults during the joint.
The new links can also pull a later charge onto the seam. A concrete
counterexample in drift phase 0 uses two CX faults, each applying IY
in the gate's operand order. Coordinates use the local doubled lattice.

| Offset from $J$ | Rectangle | CX layer | Ordered sites |
|---:|---|---:|---|
| 14 | W5 and D5 joined | 1 | (2,16), (3,17) |
| 16 | D5 alone | 1 | (2,12), (3,13) |

The original charge exits on the right at 27. With the extra links it
instead reaches the seam, pays there at 28, and silently gives the
wrong XX sign. The new rule below passes this example.

| Position of the two faults at $d=7$ | Original XX failures | L1 links open until 28 | Age rule |
|---|---:|---:|---:|
| One before, one during | 1,662 | 0 | 0 |
| Both during | 3,158 | 0 | 0 |
| One during, one after | 0 | 973 | 0 |
| Both after | 0 | 54 | 0 |

Of the 973 failures, 762 are silent and 211 are rejections. Of the
54, 34 are silent and 20 are rejections. Each row counts distinct
projected effect pairs times drift phase, in the three pitches defined
below. These counts have unequal statistical weights.

## A local test at the split

Let $\Delta=7$ be the L1 delay, $T=12$ its timer and $C=S+\Delta$
its ordinary closing time. Its connection opens at $J+2\Delta$.
Allow charges born on L1 through its first complete two-tick walking
gait to finish their timer if they still sit on the seam at $C$.
The last deadline to allow is

$$
E = J + 2\Delta + 2 + T = J + 28
$$

with the endpoint excluded. This is a finite-size choice motivated
by the two input parities. We have no optimality claim for it.

Imagine closing the links at $C$ and keeping **only** the occupied
seam cells in isolation until $E$. The cells would have zero drift,
no neighbors, and no new inputs. A Fine charge cannot promote from
the physical seam after Fine closes it at $S$. Fine has no such live
site left after wall cleanup. At $C$ the ordinary wall still handles
any incoming events. The isolated cells exchange no messages, including
with one another.

A resident with pre-motion age $a$ was born on L1 at $b=C-1-a$.
This is its age on that level, including any time spent away from the
seam. Its expiry is $b+T$. If it expires before $E$, L2 absorbs it
immediately with the old label. Indeed $E<J+38$, the earliest L2
opening, and $E<S+19$, its label change. All other residents get the
new label. This calculation can be done at $C$ by a single comparison.

$$
b+T<E \quad\Longleftrightarrow\quad a\ge P-\Delta-2=P-9.
$$

| $d$ | $P$ | $C-J$ | Ages getting the old label |
|---:|---:|---:|---|
| 7 | 16 | 23 | 7 through 11 |
| 9 | 20 | 27 | 11 |
| $\ge11$ | $\ge24$ | $\ge31$ | None |

The [implementation](../php/walk_lake_channel.py) performs that
comparison when L1 cleans the wall. Each cell already stores the
age. It chooses the exit mask once. A same-tick arrival is handled
separately. The decoder keeps no isolated storage, increments no extra
timers, sends no extra messages and takes no extra comparison rounds.
This also avoids physical trips to L2. Earlier inputs, later charge
trajectories, rejection, the meter deadline $S+H$ and all four walking
lanes are unchanged on a fixed transcript. A corrected measurement can
of course change the subsequent program branch.

The rule is enabled for vertical one-pitch XX in the forward Bell
experiment. It has no effect on long local joins, horizontal contacts
or the reversing schedule. The proof regression checks the age
inequality with [integer arithmetic](../tests/test_walk_lake_erosion_review.py),
including the expiry tie, and tests every packed age with simultaneous
neighbor, message and arrival data. A live test injects the two resets
through the handoff controller and checks the actual meter read.

## Fault-tolerance implications

For $d\ge11$, $P-9>11$ exceeds every possible stored age. Every
correction, sign, field and decision is then exactly the same as in
the [one-pitch argument](walking-lake-short.md#reduction-to-the-existing-local-argument).
Consequently its conditional stretched-exponential bound, including
the event of any arrival on a skipped plane, carries over directly.
This does not discharge the underlying erosion, local signed circuit,
source or reliable classical transport hypotheses. No statement about
a numerical threshold follows.

### Why a full extra timer at every level is unsafe

Consider the tempting generalization that every opened message level
keeps all its links for its entire timer after the ordinary split.
Leave Fine unchanged. Put a Z fault just after the X reset at the
moving seam site $(4,2d)$ in **each of the last eight joined rounds**.
There is a single comparison at $j=P-8$ and the true meter flip is zero.
The charge cannot drift or see an attracting vote on this isolated
site. Fine promotes it since $j+7<P$.

Each subsequent level with delay $\delta\le j$ receives the charge at
$J+j+\delta$, on or after opening. Its expiry
$J+j+\delta+T_i$ strictly precedes the extended split $S+\delta+T_i$.
It therefore promotes. The first level with $\delta>j$ receives
before opening and before its label changes, and pays the old label.
Such a level exists by the first skipped plane. The wrong answer is
accepted at every distance. The [test](../tests/test_walk_lake_seam_time.py)
also replays this constant-weight family through distance 81.

Under the local stochastic hypothesis, choose this whole pattern
with probability $p^8$ and otherwise do nothing. Each prescribed set
of $k$ locations is faulty with probability at most $p^k$. The logical
error probability stays $p^8$ as distance grows. This disproves a
uniform suppression bound for that generalization under this noise
hypothesis. It makes no claim about independent sampling.

## Three-pitch pair sweeps

The [pair experiment](../php/walk_lake_split_pairs.py) places circuit-level
Pauli faults in a moving two-patch circuit with the following three
consecutive intervals.

| Interval | Physical rounds | Extraction |
|---|---|---|
| Before | $[J-P,J)$ | Last independent memory pitch on both patches |
| During | $[J,S)$ | Vertical XX, including the opening and splitting gates |
| After | $[S,S+P)$ | First independent memory pitch on both patches |

It covers all six ways of placing two faults among these intervals.
The other rounds are clean. The experiment starts from two Z preparations
and follows both signs to the end of the full guard. It checks every
single fault and every pair of nonidentity Pauli variants at distinct
circuit locations, at each of the three drift phases. A two-qubit CX
Pauli counts as one fault. No error rate weights enter this check.

| $d$ | Variants per independent pitch | Variants in XX | Raw pairs, before phases |
|---:|---:|---:|---:|
| 7 | 103,264 | 111,700 | 50,632,498,104 |
| 9 | 215,080 | 228,604 | 216,980,743,320 |

These large counts are **coverage by reduction**. For location
multiplicities $n_i$ the raw count is
$((\sum_i n_i)^2-\sum_i n_i^2)/2$. Each CSS sector is projected
separately. The projection stores the detection times, sites and
true Bell parity. Equal detection patterns must have equal signs,
which the generator checks. Before opening, the incoming XX frame
cancels against the meter and a pending comparison strip remains.
The packed decoder changes reference at $J$ with its live charge
parity, just as in the scalar channel. Identical effects XOR to zero.
If the earlier singleton has cleared all charges and messages and
has no remaining input before the later one starts, linear sign
accounting suffices. The program verifies this cutoff under both
rules, with all phases. Remaining pairs go through the nonlinear
decoder together, one bit per case. Reversing a pair in the same
batch is counted once. Single-location alternatives in the product
reduce to a singleton or identity. The independent sectors establish
correctness of both signs for every covered physical pair when both
projections pass. The number of failing projected cases is not a
physical error probability.

The revised rule fixes 4,820 XX cases at distance seven and 150 at
distance nine. At seven, 1,662 fixes involve the preceding memory pitch.
All 150 at nine involve two faults in the joint. The archived counts
keep ZZ and XX separate. Each entry below is the count of wrong
accepted outcomes plus rejections across the six placement classes.

| $d$ | Sector | Original wrong | Revised wrong | Original rejects | Revised rejects |
|---:|---|---:|---:|---:|---:|
| 7 | XX | 4,820 | 0 | 0 | 0 |
| 7 | ZZ | 0 | 0 | 4 | 4 |
| 9 | XX | 150 | 0 | 0 | 0 |
| 9 | ZZ | 0 | 0 | 0 | 0 |

The distance-seven ZZ rejections are independent of the correction.
They use one fault on each patch after the split. In one example at
offsets $S+2$ and $S+4$, apply XI after W5 layer 2 CX
$((10,12),(11,11))$ and D5 layer 1 CX $((9,1),(8,0))$. With phase 0,
two charges cancel across the transverse interface on Fine and the
rest leave a charge cycling at the divider. The receiver rejects.
All four cases also reject with a 328-round physical contact at the
same split phase. The corresponding translated controls clear at
distances 9, 11 and 17. The new rule leaves the transverse sector
and every rejection bit untouched. The tests preserve these failures.

### Why these windows cover the changed decision at weight two

The age test gives a further locality check. Consider the fixed forward
Bell chart with the two preparations, one short joint, and independent
memory through the guard. If a resident changes the label, its L1
birth tick lies between $C-12$ and $J+15$ inclusive. Fine promotes
exactly seven ticks after birth. Its originating comparison must
therefore be in $[J+P-12,J+8]$. An occupied age always descends
from a real comparison. Drift and motion preserve age and a collision
at odd parity takes one of the incoming ages. In this circuit a fault
can inject at its own round or the next. Thus one participating fault
lies in the joint, at offset at least 3 for $d=7$ or 7 for $d=9$.

A second fault before $J-P$ has its last comparison by $J-P$.
Fine retains it for at most seven ticks. Its L1 charges and messages
expire by $J-P+19$ since trails inherit age. This precedes the earliest
possible L1 arrival of the participating joint fault. There is no
downward motion feedback. A second fault at or after $S+P$ also
cannot influence a label already chosen at $C$. In either case the
difference bit equals that of the joint singleton, which the sweep
checks is zero. This extends the comparison of old and new **meter
decisions** to remote second faults on this chart. Failures common
to both decoders outside the three pitches are not ruled out.

## Higher weights and sampled noise

For all masks of the moving reset site, the minimum failing weight
rises from two to three at both distances. This is a min-plus transfer
over every temporal pattern, with all 65,536 masks also checked
directly at seven. The sequence 0, 7, 14 fails in all phases at both
distances. There is a trade-off at higher weight. A string of seven
resets at offsets 7 through 13 for distance seven, or 8 through 14 for
distance nine, succeeds under the original rule and fails under the
new one. This single-site calculation does not give the general
decoder distance.

For the [spatial powerset test](walking-lake-short.md#exhaustive-and-adversarial-sweeps)
at seven, 786,432 masks, times and drift phases yield 264,152 failures
originally and 206,768 after the change. The resident rule corrects
57,384 cases and harms zero in this family. The fully open L1 control
has fewer total failures in that scan, 194,796, but introduces 3,790.
Our priority is avoiding low-weight regressions over minimizing an
unweighted count dominated by high-weight strings.

### Noise only during the joint

The [sampler](../php/walk_lake_rect.py) uses $p$ per gate, reset and
report, $p/10$ per occupied idle, and uniform nonidentity two-qubit
Paulis for CX. Each shot supplies the same circuit faults to both
decoders. The three drift phases occur equally often. Fixed and
harmed columns compare success in individual shots. Rejections are
unchanged.

| $p$ | $d$ | Shots | Wrong accepted before → after | Rejected | Fixed | Harmed |
|---:|---:|---:|---:|---:|---:|---:|
| 0.00003 | 7 | 98,304 | 0 → 0 | 0 | 0 | 0 |
| | 9 | 49,152 | 0 → 0 | 1 | 0 | 0 |
| 0.0003 | 7 | 98,304 | 81 → 40 | 54 | 44 | 3 |
| | 9 | 49,152 | 16 → 11 | 11 | 5 | 0 |
| 0.001 | 7 | 24,576 | 485 → 406 | 286 | 87 | 8 |
| | 9 | 24,576 | 397 → 380 | 164 | 19 | 2 |

The three newly wrong shots at $d=7$, $p=0.0003$ are 14280, 38645
and 77983, numbered from zero. Their fault counts are 4, 6 and 6.
Each reduces to three physical faults that were correct before the
change. The [scalar tests](../tests/test_walk_lake_seam_time.py)
replay those exact reduced cases and verify all their two-fault
subsets. These regressions rule out a claim of uniform improvement
on individual inputs.

### Noise through preparation and the guard

A second experiment applies noise to both patches for $H$ rounds of
preparation and memory, $P$ of surgery and $H$ after splitting.
The test reads the meter at its deadline, then checks the released
pair with the ideal terminal comparison. It reruns the same noise
stream for both rules with the phase rotating per shot.

| $p$ | $d$ | Shots | Wrong accepted before → after | Rejected | Fixed | Harmed |
|---:|---:|---:|---:|---:|---:|---:|
| 0.00003 | 7 | 2,049 | 0 → 0 | 0 | 0 | 0 |
| | 9 | 1,026 | 0 → 0 | 0 | 0 | 0 |
| 0.0003 | 7 | 2,052 | 26 → 23 | 49 | 3 | 0 |
| | 9 | 2,052 | 9 → 9 | 16 | 0 | 0 |

The few changed shots in this experiment support only a modest
conclusion. The effect on the entire noisy lifetime remains poorly
resolved. The [full-program runs](walking-lake-aperture.md#evidence-and-limits)
check the factory accept and retry paths separately.

### From the reset faults to the program output

The [end-to-end test](../tests/test_walk_lake_flyby_decoder.py) adds the
same two Z reset faults to the noisy, compiled handoff program at
$p=0.00003$. It replays the same seeded background with both rules.
A nonzero residual is a wrong output frame despite a successful release.

| Seed | Factory checks | Channel faults | Final tick | Original residual | Revised residual |
|---:|---|---:|---:|---:|---:|
| 4 | 0 | 24,468 | 248,737 | 0x220 | 0 |
| 7 | 3, then 0 | 44,689 | 450,561 | 0x220 | 0 |

The second run deliberately strikes the first factory input. The
factory rejects and retries before preparing the affected Bell pair.
These are paired demonstrations of the effect on the logical output.
They are too few to estimate a failure rate.

## Reproduce

With the [walking dependencies](../requirements-walk.txt), run the
short checks, symbolic implications and numerical studies as follows.

~~~sh
python -m unittest tests.test_walk_lake_seam_time tests.test_walk_lake_flyby_decoder
python -m tests.test_walk_lake_erosion_review --symbolic
python -m php.walk_lake_seam_time --check
~~~

The symbolic command needs the Z3 executable. The final command can
take considerable time. Select one study using `--part` with
`pairs7`, `pairs9`, `extended`, `subsets`, `joint` or `live`. The
[pair CLI](../php/walk_lake_split_pairs.py) also accepts a single pair
of regions. For instance, the following command reruns the counterexample
search across the physical split with every L1 link extended.

~~~sh
python -m php.walk_lake_split_pairs --distance 7 --part cross --flat
~~~
