# A conservative surgery schedule for the timed walking decoder

[Calendar](../php/walk_lake_patient.py) · [Continuous decoder](../php/walk_lake_overlap.py) · [Full runs](walk-lake-patient.json) · [Gate faults](walk-lake-patient-causes.json) · [Larger patches](walk-lake-patient-lift.json)

The [subsequent threshold argument](walking-lake-threshold.md) addresses
the asymptotic question for these clocks and this final-frame test.
The measurements below describe finite sizes.

**Distance 17 passed this sweep.** It is the first
distance tested that passed the translated four-fault sweep, the seven
replayed gate-fault cases, and the random runs. One NARROW operation
takes 9,576 noisy rounds, or 38 complete revolutions. At a hypothetical
microsecond per round that is 9.576 ms. The last comparison can be
followed by up to 163 more decoder updates. The model assumes reliable
classical operations and one update per round. There is no FPGA timing
claim here.

This is a Python and Stim experiment on the two CNOTs and three exchanges
of NARROW. It scores the ten final Pauli signs of an open Clifford circuit
with ideal port probes. The [later two-ring experiments](walking-lake-pair.md)
include adaptive decisions, the full factory and RTL at distance 7.
In this sweep **a flagged timeout is a failure.**
It could require recovery in a live computation with unknown input data.

## What moves and when

The patches walk and collect syndrome continuously. A longer slot adds real
noisy storage. Only changes to the geometry are spaced out. Both sectors
use the [guarded local rule](walking-lake-guard.md) on the fine plane
for seven comparisons, without a separate filter. The first substep
looks at most four columns along the patch and five rows across it,
reduced for small distances. The next two radii are two and one.
All upper planes run the [timed message rule](walking-lake-erosion.md)
with retained departures, central copies and a common drift every
third comparison. The drift is outward from each patch's divider.

The [balance calculation](walking-lake-balance.md) gives $C=2$ for
drift period $P=3$ and timer growth $g=3$. We still have to choose
the first timer. The old four-idle case leaves a pair at $-2,3$
relative to the divider. On an unbounded row the first pull comes
after 5, 6 or 7 upper ticks depending on phase. The pair meets by
tick 10. I chose 12 for the first upper timer. A longer hold at the
surgery station cannot give this pair back the time it has lost
if it has already gone out through opposite edges.

Use at least three message planes, with timers $12,36,108,\ldots$,
continuing until the largest is at least $6d$. That last choice
budgets two patch widths at the drift speed. It is a sizing heuristic.
The isolated erosion result does not give this particular constant.
Let $B$ be the sum of **all** timers, including the fine plane. Use
a slot $H=4\lceil 2B/4\rceil$ to keep the walking parity aligned.

| Distance | Timers | $B$ | $H$ | Disconnected rounds between merges |
|---|---|---:|---:|---:|
| 7 through 17, odd | 7, 12, 36, 108 | 163 | 328 | 984 |
| 19 through 53, odd | 7, 12, 36, 108, 324 | 487 | 976 | 2,928 |

For a contact starting at $J$, prepare any fresh patches at $J-H$,
split at $S=J+H$, finish any destructive reads at $S+H$, and allow
the next preparation at $S+2H$. The next join starts at $S+3H$.
Omitted operations leave their time available for walking. The end
walks last at least $H$ each and restore the ports to the same laboratory
sites. A revolution is $V=7(2d+2)$ rounds. For the default clocks
write $L$ for the last timer. Summing the geometric progression gives
$B=3L/2+1$ and $H=3L+4$. There are $27H$ rounds from the first
preparation to the last read. Each outside walk takes at least $H$
and less than $H+V$. Hence the total $N$ obeys

$$
29H \le N < 29H+2V,\qquad 6d\le L < 18d.
$$

This fixed logical program needs $O(\log d)$ full-resolution planes
and $O(d)$ physical rounds. The jump at 19 comes from adding a whole
extra plane.

At distance 17 the first preparation is at 360, the last read ends
at 9,216, and the following are the half-open contact intervals.
F and W denote the two tapes. Simultaneous operations use disjoint ports.

| Join | Split | Contacts | Measured product |
|---:|---:|---|---|
| 688 | 1,016 | F1–W1 | XX |
| 2,000 | 2,328 | F0–F1 | ZZ |
| 3,312 | 3,640 | F1–W1 | XX |
| 4,624 | 4,952 | F1–F2 and W1–W2 | ZZ on each |
| 5,936 | 6,264 | F2–F3 and W2–W3 | ZZ on each |
| 7,248 | 7,576 | F3–F4 and W3–W4 | ZZ on each |
| 8,560 | 8,888 | F4–W4 | XX |

## A deadline that still respects geometry

Each input carries a ten-bit XOR contribution. A charge that exits also
contributes the label of the boundary it actually reached. The two
facing edges of a seam are called its lips. They agree on the label
before joining and again after splitting. The change of label gives
the logical contribution of the measured product. In the other sector
the two patches acquire ordinary transverse neighbor links.

Let $\Delta$ be the sum of the timers strictly below a plane and $T$
its timer. The stored planes at distance 17 have delays $0,7,19,55$.
The [switch rules](../php/walk_lake_overlap.py) on that plane are

| Feature | Active comparisons in physical time |
|---|---|
| Condensing seam, with the lips temporarily removed | $[J+2\Delta,S+\Delta)$ |
| Transverse links | $[J+\Delta,S+\Delta+T)$ |
| Preparation wall in the opposite sector, for preparation at $A$ | until $A+2\Delta$, exclusive |
| Readout wall in the opposite sector, for retirement at $E$ | from $E+\Delta$, inclusive |

Every stored plane times out. A charge which outlives the last plane
queries a **receiver** with $\Delta=B$, $T=0$ on the same tick, after
the last drift. This is a boundary lookup with no stored state. A valid
wall pays its label, including zero. In open space it sets a sticky
reject flag. No unbounded final walk or guessed destination is needed.

Three timing facts follow.

1. At a collision with odd residual parity the youngest ancestry wins.
   The charge on level $k$ entered at $\tau+\Delta_k$ for some actual
   input time $\tau$. Messages inherit ages and never promote. A younger
   age has to come from another real input. Thus with the last input at
   $t$ every field is empty by $t+B$, even on a rejected shot. This is
   a drain bound after inputs stop. Ongoing traffic can still interact.
2. The latest delayed join or preparation ends its transition within
   $2B$ ticks. A split, including the transverse grace period, takes
   at most $B$. At distance 17 the receiver joins at $J+326$, two
   comparisons before the physical split. No later physical change
   needs to overtake a pending one.
3. By a destructive read at $E=S+H$ all transverse links from this
   contact are gone. No new input on the retired patch follows $E-1$.
   Its remaining fields expire by $E-1+B$, before reuse at or after
   $E+H$. The continuing patch can keep its own fields. No global reset
   occurs at a switch.

These statements separate geometry changes and prevent stale slot
reuse. Getting the sign right is an additional obligation.

## How much of the erosion argument survives?

For the transverse sector the [overlap argument](walking-lake-balance.md#a-transverse-surgery-window)
still applies. During the interval needed for two histories to attract,
both patches are one chart with aligned dividers. The extra $T$ on
transverse links covers the end of the interval. This needs enough
levels and isolation from other boundaries or activity.

Here is a sufficient local condition for the condensing sector. Use
one seam chart with no divider, other switch or external activity
in range. Set $F=7$ and measure residual input times by subtracting
$F$ from the time they enter the first message plane. State the
hypotheses **after fine motion**, allowing for its spread. Suppose
these times lie within $w$ ticks of the switch. At the last arrival
assume the charges and relevant message envelopes on all upper planes
are within $R$ columns of the seam.

The [one-seam squeeze](walking-lake-erosion.md#a-condensing-seam)
works across promotions. Use the minimum column of charges and east-going
messages on the left, capped at the seam, and the maximum charge column
on the right, floored at the seam. A voluntary west move needs a
message to its west. No charge moves voluntarily east. Discarding
messages at promotion cannot make either bound worse. A synchronized
drift moves both bounds one column inward until they reach the seam.
A promoted charge sees drift exactly once on its promotion tick.
Thus every survivor is on the seam within $3R$ ticks of the last arrival
provided no earlier timeout rejects it.

* **Near a join**, choose a stored plane or the receiver with
  $\Delta-F\ge 3R+2w$ and $\Delta>w$. The earliest possible entry,
  $J-w+\Delta$, is late enough for the squeeze. The latest,
  $J+w+\Delta$, is strictly before that plane joins at $J+2\Delta$.
  Every surviving charge encounters the old lip there or earlier.
  In particular the receiver can serve this purpose.
* **Near a split**, take a stored plane satisfying the same squeeze
  inequality with $T>2w$ and $H>\Delta+w$. The seam has opened
  on every relevant plane before the earliest possible arrival.
  No entry to this plane can expire before $S+w+\Delta$.
  At $S+\Delta$ the wall catches all survivors already there.
  Later arrivals meet the new lip on entry. Earlier planes can
  also pay the new lip.

For example, at distance 17 the last stored plane has $\Delta-F=48$.
With $w=3$ and $R=5$ the squeeze needs only 21 ticks of that budget,
provided the isolated chart assumption holds. The sign claim concerns
the exit label. The decoder must also include the input taps. Equal
exits cancel in pairs. The proof does not assert that every relevant
cluster is isolated, or that a group spanning a divider and a seam
satisfies these hypotheses.

### When should a single seam detection be rejected?

The [seam test](../php/walk_lake_patient_seam.py) presents one isolated
detection at a fixed seam coordinate on each possible comparison
$J+j$ at distance 17. Comparison $J$ has no previous seam measurement.
In this chart a lone charge stays on the seam. Its messages cannot pull
it west or south. Moving the arrival by one comparison switches exactly
which wall can absorb it.

| Arrival offset $j$ | Outcome | Reason |
|---:|---|---|
| 1–54 | Old lip on a stored plane | Arrival precedes a delayed join |
| 55–162 | Old lip at receiver | $j+B<2B$ |
| 163–219 | Flagged rejection | At expiry the receiver is open and the last stored plane has yet to split |
| 220–327 | New lip | $j+108\ge H$, with the split processed before expiry |

The [recorded sweep](walk-lake-patient-seam.json) checks all ten
contacts and three phases. Of 9,810 inputs, 4,860 used the old lip,
1,710 rejected and 3,240 used the new lip. All accepted outputs had
the predicted ten-bit sign including the entry tap. These are synthetic
single-endpoint tests at real detector addresses. A chain coming from
either temporal boundary can leave an interior endpoint with different
logical implications. The table describes the rule's decision. It is
neither a count of one-fault failures nor an estimate of rejection
probability.

The [distance-19 check](walk-lake-patient-seam-19.json) probes both
sides of each decision change on one XX and one ZZ seam in all three
phases. Of 36 tests, 24 reached the added 324-tick plane. The old lip
still caught offset 486, offsets 487 and 651 rejected, and offset 652
paid the new lip.

There is a useful distinction between the width of this rejection
interval and the cost of reaching it. Its width is $H-L-B=L/2+3$,
but every point in it is more than $L$ comparisons from either
temporal boundary. Consider a projected fault graph in which a fault
has at most two endpoints in this sector, changes time and longitudinal
column by at most one, and can have just one endpoint only next to
an absorbing boundary. A lone detection requires a fault path from
it to a boundary by parity. To exit via the merge or split takes at
least $L$ steps. To exit spatially while merged takes at least $d$
steps from the seam, counting the final boundary edge. Under those
hypotheses this particular input costs at least $d$ faults. The same
reasoning cannot be applied to a lone **survivor** of the decoder.
Its partner could have moved or been absorbed earlier.

## What actually failed

The [translated idle experiment](walk-lake-patient-witness.json) takes
the [four physical idles](walking-lake-drift.md#the-circuit) at comparison
10 on F2. It certifies each idle in a walking memory circuit, then uses
the corresponding endpoints, output taps and lip labels in NARROW.
I tried every interior translation along one row, in both sectors,
at every phase. Each entry below gives **wrong accepted / rejected**.
The two clock controls have three upper planes throughout, including
at distances 21 and 29, to isolate the effect of the first timer.
There is no nearby switch during these tests.

| $d$ | Trials per clock | 6, 18, 54 | 12, 36, 108 | 12, 37, 107 |
|---:|---:|---:|---:|---:|
| 7 | 6 | 6 / 0 | 6 / 0 | 6 / 0 |
| 9 | 18 | 18 / 0 | 16 / 0 | 16 / 0 |
| 11 | 30 | 24 / 4 | 18 / 4 | 20 / 2 |
| 13 | 42 | 18 / 8 | 4 / 6 | 6 / 2 |
| 15 | 54 | 18 / 6 | 0 / 2 | 0 / 0 |
| 17 | 66 | 14 / 4 | 0 / 0 | 0 / 0 |
| 21 | 90 | 2 / 0 | 0 / 0 | 0 / 0 |
| 29 | 138 | 0 / 0 | 0 / 0 | 0 / 0 |

All 144 opposite-lip two-fault controls passed. The centered string
already passes at distance 13 with the twelve-tick start. Testing just
the center misses important failures.

At distance 15, translate to starting column 8 and use phase 1.
One charge exits right at comparison 21. The other arrives at the last
plane at 65 one column to the right of the divider. It follows its own
copied message back every time it drifts right. With all upper timers
divisible by three, promotion repeatedly misses the drift that could
free it. The receiver flags it at 173. Giving the middle plane one extra
tick, borrowed from the last plane, frees the charge. It reaches the
same lip at 84 and the two signs cancel. But at distance 13, starting
column 2 in phase 1, the same change sends the second charge to the
**opposite** lip. A rejection becomes a wrong answer. I kept the
original multiples of three.

## Full circuit samples

[Run details](walk-lake-patient.json) include comparison times, all 18
logical contributions, detector counts, and depths reached. Each rate
has 64 fresh circuit samples per distance except 19, which has 16.
We score the **same samples** in phases 0, 1 and 2 of the drift. Each
rate uses seed 371149 in Stim 1.16.0. Every real gate layer includes
noise. Resets and measurements flip with probability $p$, CNOTs have
two-qubit depolarizing noise of strength $p$, and occupied idle sites
have one-qubit depolarizing noise of strength $p/10$ per layer.
There are six layers per round.

At $p=10^{-5}$ all samples passed. The table gives counts at $p=10^{-4}$.

| $d$ | Rounds | Turns | Samples | Phase 0 wrong / reject | Phase 1 wrong / reject | Phase 2 wrong / reject |
|---:|---:|---:|---:|---:|---:|---:|
| 7 | 9,632 | 86 | 64 | 1 / 0 | 0 / 1 | 1 / 1 |
| 9 | 9,520 | 68 | 64 | 0 / 1 | 1 / 0 | 1 / 1 |
| 11 | 9,576 | 57 | 64 | 1 / 1 | 1 / 1 | 2 / 0 |
| 13 | 9,800 | 50 | 64 | 0 / 0 | 0 / 0 | 0 / 0 |
| 15 | 9,856 | 44 | 64 | 0 / 0 | 0 / 0 | 0 / 0 |
| 17 | 9,576 | 38 | 64 | 0 / 0 | 0 / 0 | 0 / 0 |
| 19 | 28,840 | 103 | 16 | 0 / 0 | 0 / 0 | 0 / 0 |

At distance 17 each shot had 16,872,588 possible detections. At the
higher rate the sample had 835,410 Z and 832,535 X clicks. In each
phase three shots reached the 36-tick plane. None needed the 108-tick
plane. At distance 19 no random shot went past the 12-tick plane.
Every run drained. Zero failures in 64 independent draws still allows
a one-sided 95% upper limit of $1-0.05^{1/64}\simeq 4.6\%$ for a fixed
phase and rate. This is a test of the machinery, too small to infer
a threshold or even rank the clean distances.

### Replaying the bad samples

The failures came from seven distinct shots. I replayed their original
random streams and checked the complete detector list and physical
output signs. Inside a short time window for each shot I recorded the
sampled gate channels and tried subsets in increasing size. The
[seven resulting cases](walk-lake-patient-causes.json) are six triples
and one quadruple. All nonempty proper subsets pass in all phases.
This establishes minimality within the selected windows. No search
over all other possible circuits or placements is implied.

Each letter below gives one phase in order. A dot means correct,
**R** means rejection and **W** means an accepted wrong output.

| Source $d$ | Shot, zero based | Faults | Fixed clocks | 37-tick variant | Fixed at $d=13$ |
|---:|---:|---:|:---:|:---:|:---:|
| 7 | 11 | 3 | .RR | .R. | ... |
| 7 | 23 | 3 | ..W | ..W | ... |
| 7 | 59 | 3 | W.. | W.. | ... |
| 9 | 30 | 3 | ..W | ..W | ... |
| 9 | 38 | 4 | RWR | WWR | ... |
| 11 | 25 | 3 | WWW | WWW | RR. |
| 11 | 41 | 3 | RRW | RWW | ... |

For the [larger-distance replays](walk-lake-patient-lift.json) I chose
one [explicit placement per case](../php/walk_lake_patient_lift.py),
keeping offsets from the relevant edges, separating the two groups
when they originally touched opposite edges, and aligning the same
walking parity in the corresponding window. I checked the channels,
ordered gate targets and gate layers and recomputed each fault's
detectors and sign in the larger Stim circuit. All seven cases and
all their proper subsets passed at both 15 and 17. These extrapolations
do not cover all ways to translate a fault pattern.

### Switch tests and simulator checks

* The [switch sweep](walk-lake-patient-sweep.json) uses the 336-round
  distance-seven control with eight-round contacts. All 1,733,079
  intact terms factor into the two signed sectors, with 468,874
  distinct projected edges. Transport the neighborhoods of the
  27 switch and endpoint times to the long circuit, checking each
  address and tap. Select edges touching comparisons $t-1,t$ and
  pairs sharing such a detector. Deduplicate the resulting signed
  patterns per switch. Across phases all 302,274 single-edge and
  1,172,952 connected two-edge trials passed. Seventy of the latter
  reached the 36-tick plane. Disconnected pairs are outside this sweep.
* The [compact geometry](../php/walk_lake_compact.py) solves 88 face
  labels in six connected components using the logical correction
  equations. This is an offline calculation. The streaming cell uses
  a local address and label. A detector's high-lip tap changes at the
  join, the absorbing lip at the split. Coincident retirement and
  ordinary detections XOR. The [sign audit](../php/walk_lake_signs.py)
  checks the ten merges and eight reads. A separate test compares
  all taps and faces with a graph built from a short physical circuit.
* To avoid unrolling millions of checks, the [circuit generator](../php/walk_lake_repeat.py)
  uses a translating wire frame. It keeps the first and last rounds
  of each window explicit and repeats the two alternating walks inside
  it. Two noiseless SWAP permutations in Stim only rename simulator
  indices every two rounds. They add no physical gates or time. Noise
  is installed before relabeling. Each repeated iteration samples new
  errors. The decoder receives actual detector samples from that circuit.
* The [direct comparison](walk-lake-repeat-audit.json) with a separately
  unrolled laboratory circuit at distances 3 and 5 checks all 991,894
  undecomposed detector-error terms, including multiplicity, positions,
  the ten-bit sign, and probabilities rounded to 14 decimal places.
  This comparison caught a half-step offset on readout rows in an early
  version. The recorded runs use the corrected indexing. The optional
  fast CSS verifier for the short template propagates positive pure-X
  and pure-Z flows through the reset, CX and measurement layers. Other
  compilations keep the original Stim flow check.

## Questions raised by the experiments

The important adversarial question is whether a **bounded** group of
real gate faults can strand a charge near the divider or send a partner
through the wrong lip at **arbitrarily large** distance. Earlier entry,
other rows, different offsets at a split, and a second group arriving
while older messages are still present all deserve attention. A
separation of geometry changes does not separate fault clusters.
A threshold argument still needs control of interactions under ongoing
noise, finite boundaries and signed exits. The
[follow-up analysis](walking-lake-threshold.md) supplies that argument.
A processor also needs
timely individual measurement decisions and a policy for a rejected
operation on live data.

## Reproduction

From the repository root use Python with [the walking dependencies](../requirements-walk.txt).
The large circuit, replay and seam runs can each take several minutes.
Stim random streams can vary with version and hardware. The explicit
physical replay command avoids that dependence.

```sh
python -m php.walk_lake_compact
python -m php.walk_lake_repeat_audit
python -m php.walk_lake_patient_witness
python -m php.walk_lake_patient_seam
python -m php.walk_lake_patient_seam --distance 19 --endpoints
python -m php.walk_lake_patient_sweep
python -m php.walk_lake_patient_trials
python -m php.walk_lake_patient_causes
python -m php.walk_lake_patient_causes --replay docs/walk-lake-patient-causes.json
python -m php.walk_lake_patient_lift
python -m unittest tests.test_walk_lake_patient tests.test_walk_lake_patient_causes tests.test_walk_lake_patient_witness
python -m unittest discover -s tests -p 'test_walk_tile.py'
```
