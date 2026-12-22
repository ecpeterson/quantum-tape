# When a decoder level misses the Bell merge

[Port geometry](walking-lake-aperture.md) · [Experiments](../php/walk_lake_short.py) · [Numerical results](walk-lake-short.json) · [Regression checklist](walking-lake-proof-checks.md)

**Conclusion.** A forward-only XX joint of one pitch is consistent with
the existing asymptotic argument. The key is a stronger event to bound.
Even an arrival at the first level that skips the joint, including one
absorbed successfully on arrival, requires a large fault witness. This
is a conditional result using the same lower-level erosion, circuit and
classical assumptions as the [original argument](walking-lake-threshold.md).
At finite distance the distinction matters. At $d=25$ we found examples
where forcing those levels to open helps, and others where it hurts.
At $d=7,9$ two faults could silently corrupt the XX sign before any
skipped level received a charge. **This page preserves the original
decoder as a control.** The [revised L1 rule](walking-lake-seam-time.md)
is now used by the forward experiment. Its only change is the label
chosen at closure for certain charges already sitting on the seam.
The decoder agrees exactly at all distances from 11 onward.

The scope is the *forward* [handoff experiment](../php/walk_lake_flyby.py).
This document does not certify the reversed gait, arbitrary schedules,
a physical classical network, or a numerical threshold.

## Separate three clocks

Let $P=2d+2$ be one pitch, $J$ the physical join, $S=J+P$ the split,
$B$ the sum of all timers, and $H=4\lceil 2B/4\rceil$ the ordinary slot.
After $S$ both halves walk as separate, noisy patches. Keep their decoder
chart and sign references until $S+H$. No fake syndrome rounds, paused
patches or extra joint measurements are used.

A stored plane has delay $\Delta$ equal to the sum of earlier timers,
and timer $T$. Time is measured in comparison rounds. A skipped plane
is one with $\Delta\ge P$. Check the two sectors separately.

* The condensing seam is open on $[J+2\Delta,S+\Delta)$. When the
  interval is empty the facing edges remain absorbing. Their label
  still changes from old to new at $S+\Delta$. These labels differ by
  the measured product. The wall test precedes expiry on a tie.
* Transverse links exist on $[J+\Delta,S+\Delta+T)$ **even when the
  other sector skips the seam**. Closing them early is unsafe.
  See the [post-split adversary](walking-lake-erosion-review.md).
* The receiver is a wall lookup at delay $B$, without a motion step.
  Observe the meter at $S+H$. Signs on the two output patches can
  continue to evolve. A correct result requires a correct signed Bell
  pair and no receiver rejection.

Fine has $(\Delta,T)=(0,7)$. The message levels have $T=12,36,108,\ldots$
and $\Delta=1+T/2$. Consecutive message delays obey
$\Delta'=3\Delta-2$. Let $K$ denote the first skipped stored plane
and $D=\Delta_K$. It exists since the last timer is at least $6d$.
By minimality,

$$
P\le D<3P-2,\qquad (P+2)/3\le\Delta_{K-1}<P.
$$

| Distance | Pitch | First skipped plane | Delay $D$ |
|---|---:|---|---:|
| 7 | 16 | L2 | 19 |
| 9 through 25, odd | 20–52 | L3 | 55 |
| 27 through 79, odd | 56–160 | L4 | 163 |
| 81 through 241, odd | 164–484 | L5 | 487 |

The first skipped plane can change abruptly with distance. Neither
its delay nor the timer of its predecessor stays bounded.

## Reduction to the existing local argument

**Claim under the hypotheses below.** In addition to the existing
walking failure event, count *any* promotion to $K$ on either sector
anywhere in the job. The additional event still satisfies a bound
$M\exp(-c d^\eta)$ for sufficiently small local stochastic walking
noise and sufficiently large odd distance. Here $M$ counts potential
physical locations. For the installed single request with bounded
retries $M=O(d^3)$. The constants can change. The exceptional source,
logical seed and reader terms in the [adaptive bound](walking-lake-adaptive.md)
are separate. An arrival is counted **before** checking the wall.
This deliberately overcounts harmless arrivals far from the port.

### Inputs to the reduction

1. Use the ordinary forward rectangular extraction and the
   [local signed fault identities](walking-lake-threshold.md#why-the-sign-is-local)
   for both orientations, with the original live sign changes.
   Use the all-timed hierarchy with full transverse grace, bounded
   fan-in stencils, the same age and drift rules and no motion feedback
   from higher planes. Assume faithful classical state and transport.
2. Use the [isolated-group lemma and support bounds](walking-lake-threshold.md#2-what-can-one-isolated-group-do)
   for the original local charts. A group of faults of spacetime
   diameter $s\ge1$, below a fixed small fraction of $d$, clears
   **through a prefix** with cumulative timer at most $As$ and sends
   no charge above that prefix. All fields, including messages, vanish
   within $As$ up to a constant choice of $A$. This is stronger than
   eventual success with an unrestricted decoder. The original proof
   derives it for local memory, joins, splits, prepares and reads at
   arbitrary drift phases. This is the substantive imported erosion
   hypothesis. The reduction would fail if the prefix needed a
   distance-sized timer for a fixed-size isolated group.
3. Hold the adaptive transcript fixed for the motion argument. Use the
   [live chart and packet-boundary identities](walking-lake-adaptive.md#3-signed-surgery-with-a-moving-reference)
   for the actual functional at its deadline. Assume the same ideal
   final comparison and source contracts. Include the noisy travel time.
   W5 and D5 start fresh. The other disjoint joins finish and clear their
   meters first. The short pair retains its own full guard. The next
   operation on either half is no earlier than $S+H$.

### Locality on unequal rings

Use a fixed *comoving* distance for the proof. Include all ordinary
grid edges on the two strips and connect the W5 and D5 facing edges
at their comoving addresses for purposes of bounding distances at
**all** times. A closed physical link only deletes possibilities for
motion. Decoder communication after the split is real and may span a
large distance in laboratory coordinates.

For the eight- and nine-panel modules, project the horizontal coordinate
modulo $P$ and keep the four vertical lanes. W5 has home panel 6,
D5 home panel 5. Their facing coordinates agree after projection.
Every local operation has bounded range on this cylinder, and every
projected site has at most nine preimages per time and physical layer.
Hence radius-$r$ balls in the proof graph contain $O((r+1)^2)$ sites,
or $O((r+1)^3)$ physical locations including time. Use this projection
only for counting. For motion keep the distinct lifetime IDs and
unwrap the actual connected patches locally. A ball of diameter much
less than $P$ cannot wind around the projected cylinder. The seam and
ordinary wrap have consistent local lifts. The bounded number of
physical layers and linear slot lengths give the claimed location
count. Waiting for an alignment costs less than $72P$ additional
rounds per delivery.

### Coupling a small isolated group to a longer contact

Fix the prefix budget from the *long-contact* lemma before examining
the short run. Enlarge $A$ by a fixed factor to include the raw fault
stencil, the full clearance interval, the entry taps, and the spatial
support of the proof. Let $[a,b]$ include all comparisons needed for
this replay. For every plane through the cut, all geometry queries use
some time in

$$
I=[a-2As,b].
$$

Indeed the two lookbacks are $\Delta$ and $2\Delta$, and the end of
transverse grace compares time minus $\Delta+T$ to $S$. Include the
actual switch and any chart-reference event used by the sign argument.
The interval has length at most $Cs$ for a fixed $C$. Choose a **fixed**
$\epsilon>0$ small enough, independently of $d$, so for
$s\le\epsilon d$ this length and the prefix budget are each below
$\min(P/4,H-B)$. Retain the original spatial clearance conditions.
In particular the group cannot need the first skipped plane within
its reference prefix.

On the two-patch chart the following explicit embedding is useful.

* If the left endpoint of $I$ is at or before $J$, then $I$ ends
  before $S$. Match the join and move the reference split out to
  $J+H$.
* Otherwise match the split and move the reference join back to $S-H$.

At every queried time in $I$, the two tests for being before the join
and at or after the split agree exactly, including equality cases.
Near an isolated preparation, read, or sign-reference retirement use
the corresponding local chart with its own cut fixed. Extend distant
memory as needed. These are reference neighborhoods for the proof,
not programs that have to fit in the aperture. Their absolute walking
and drift phases agree. At the split the original inequality
$S-J>\Delta+w$ only has to hold on the prefix used for the group,
where $w$ is the enlarged source width. The choice of $\epsilon$
ensures it. The [integer checks](../tests/test_walk_lake_erosion_review.py)
verify the window embedding and the timer inequalities.

Start each isolated replay with empty fields. The actual gate faults,
detector inputs, stencils, promotions and boundary labels agree on
the chosen prefix by induction on time and level. In the measured
sector the old and new facing labels are $\beta+\mu$ and $\beta$
for B-output weight $\beta$ and meter weight $\mu$. They are selected
by the plane-local split. The pending strip at opening and the XOR
of live A charges at a chart change are still required. In the
transverse sector the outgoing weights agree. These are precisely
the [signed reference identities](walking-lake-adaptive.md#3-signed-surgery-with-a-moving-reference).
A snapshot crossing a group can move within the unchanged $H-B$
margin. This handles a group near a deadline even though unrelated
patches may still be active. As a result the comparison pays the
right functional and the prefix clears with **no promotion out**.
This derives the short-run clearance property without assuming it.

### Why arbitrary background noise does not defeat the coupling

In the real run other faults can already have activated upper planes.
Delete an isolated group at distance greater than $Ls$ from every
remaining fault for a sufficiently large constant $L$. The
[ancestry bound](walking-lake-threshold.md#deletion-in-an-arbitrary-background)
confines occupied support and local reads through the chosen cut to
distance $O(s)$ from real faults, even in the background. A first
interaction below or at that cut is therefore impossible. The group
contributes nothing across the cut. The **entire stream** entering
each higher plane is unchanged by deletion. In particular the stream
entering $K$ is identical before and after. The register XORs do not
steer motion on this frozen transcript. The signed group contribution
is correct by the preceding paragraph.

If the usual multiscale peeling deletes all faults, the stream at $K$
equals that of the empty run. Thus even a harmless arrival there
forces an undeleted witness. For scales $s_j=s_0Q^j$, $Q>4(L+1)+1$,
up to $\epsilon d$, the [witness-tree count](walking-lake-threshold.md#counting-real-faults)
gives $2^j$ distinct faults at the last surviving scale and a bound
$M(C_0 p)^{2^j}$. Here $2^j=\Theta(d^{\log_Q2})$. Shrinking
$\epsilon$ changes constants and leaves the exponent positive.
Use the bounded set of possible macro histories and potential
fault locations in the live proof. There is no conditioning on a
successful branch or postselection on empty upper planes.

This argument also bounds the probability of a **difference** caused
by changing just the skipped levels' charge processing, provided empty
levels stay silent and never steer lower motion. It would even allow
an abort on first arrival there as a conservative diagnostic. That
would be an unnecessarily costly finite-distance policy.

## Attacks on the timing argument

### A silent two-fault failure

At $d=7$ or $9$ apply Z immediately after the X-basis reset at
relative doubled coordinates $(4,2d)$ in joined rounds 0 and 7.
These are two distinct physical locations. In each gait the fault
flips the incoming and outgoing reports at the same seam check,
with no direct output-line toggle. The first incoming flip changes
the true XX meter. Relative to $J$ the decoder sees

| Comparison | What happens |
|---:|---|
| 1 | The first outgoing comparison produces a charge. |
| 7 | The second incoming comparison cancels it on Fine. |
| 8 | The second outgoing comparison produces a new charge. |
| 15 | It enters L1, whose seam opened at 14. |
| 23 or 27 | The L1 split at $P+7$ pays the new label. At $d=9$ this ties expiry. |

The meter needed the old label. The decoder does not reject.
This is a genuine cost of the short contact. At a long hold the
same charge expires into L2 at 27 and pays the old label. In the
short run no charge ever enters a skipped level. Forcing the higher
levels to open cannot correct this failure.

### Exact results for one moving reset

The [temporal tests](../tests/test_walk_lake_short_time.py) reduce
arbitrary subsets of those resets to a finite-state calculation.
A bit string $f$ of length $P$ describes the faults. The incoming
comparisons are exactly its internal transitions and the outstanding
meter discrepancy starts at $f_0$. The bridge check at opening and
the discarded expansion at split account for the missing endpoints.

A lone site on the folded seam stays there. Drift fixes it. An eastgoing
field cannot get west of the only source and a northgoing field cannot
get below it. Vertical steps, drift, retention and copies preserve these
bounds. Thus neither voluntary move can occur, even with trails left by
previous hits on this same site. Fine has no neighbor to move toward.
Every exit pays the same B bit as its entry tap, with an additional
meter bit only at the old lip.

In source-time coordinates the plane receives transitions $j$ at
$j+\Delta$. Those with $j<\Delta$ pay the old label. Among the rest,
greedily cancel consecutive arrivals separated by less than $T$.
An unpaired one pays the new label if $j+T\ge P$ and promotes otherwise.
At a tie with a fresh arrival the older charge promotes first.
Promotion requires both $j\ge\Delta$ and $j+T<P$, hence
$\Delta+T<P$. **No pattern confined to this reset can reach a
skipped plane.**

For a single transition the first offset paying the new label is

$$
m=\min_i \max(\Delta_i,P-T_i).
$$

A prefix of length $j$ and suffix of length $P-j$ produce that same
hit with opposite truth bits. The minimum failing weight in this family
is $\min(m,P-m+1)$. For $P\ge20$ bracket $(P+2)/3$ by successive message
delays $k\le(P+2)/3<3k-2$. The two candidates are $P-2k+2$ and
$3k-2$. Their minimum lies between $(P+2)/3$ and $(3P+2)/5$.
The separate case $P=16$ gives $m=7$. Thus a **contiguous endpoint**
string needs at least $\lceil(P+2)/3\rceil$ faults.

That bound fails for sparse masks. The dynamic program retains the
lowest cost for each previous input bit, meter discrepancy and tuple of
occupied ages. It tries both fault choices on every physical tick and
drains deterministically. The one-site rule above is sufficient state,
so this minimization considers all $2^P$ masks.

| $d$ | 7 | 9 | 11 | 13 | 17 | 19 | 25 | 27 | 29 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Minimum over arbitrary masks at this reset | 2 | 2 | 3 | 4 | 4 | 4 | 4 | 4 | 5 |

For every column, faults seven ticks apart starting at 0 attain the
minimum. Each was replayed with the full gate response and decoder
in all three drift phases, for both lengths. Each short run failed
silently and the corresponding long run succeeded. At $d=7$ a separate
test enumerates all 65,536 masks directly through the full rule.

**An independent growing bound for this family.** Treat the remaining
transitions after each plane as a residual binary string. An old exit
flips a prefix, a cancellation flips the interval between the two
transitions, and a new exit flips a suffix. The first bit tracks the
meter discrepancy. Multiple old prefix flips combine into disjoint
intervals and possibly a prefix. These flips remove transitions in
pairs or at an end. A surviving run of ones consists of intact child
runs joined across filled gaps, possibly extended to an end. A removed
run cannot also be used in a merger since each transition is used once.

Input runs on Fine and L1 have length at least one. On later planes
surviving transitions are spaced by at least $T_{\rm prev}$, the first
one is at least $\Delta_{\rm prev}$ from the left and the last more
than $T_{\rm prev}$ from the right. Thus every child has length at
least $T_{\rm prev}/2$. Each gap or end extension is at most 12 times
the shorter adjacent child's length. This loose factor covers the first
two timers and the later factor of three growth. For a merger of
lengths $x\ge y$ the resulting length is at most

$$
x+13y\le (x^{1/4}+y^{1/4})^4 .
$$

An end extension increases length by at most a factor 13. Along any
surviving ancestry it happens at most once per end since the run then
touches that end until removed. Summing fourth roots up the merger tree,
the final all-ones string required for a failure obeys
$P^{1/4}\le13^{2/4}w$, with $w$ the initial number of faults.
Thus $w\ge(P/169)^{1/4}$. This bound is deliberately loose and specific
to the single reset. It makes no global decoder-distance assertion.

## Did the missing opening itself change an answer?

For a paired control keep the exact same faults, syndrome, split, labels,
transverse links, lower levels and receiver. On skipped **stored** planes
only, replace the empty opening by $[J+\Delta,S+\Delta)$. This gives
them a delayed copy of all $P$ joined rounds. This is a diagnostic,
with no claim of an improved decoder.

The [scalar replays](../tests/test_walk_lake_short.py) at $d=25$,
$P=52$, drift phase 1, give both directions. Each chain applies Z on
occupied idles in layer 0 at $(5,2u+1)$ for the listed inclusive range.
The signs are relative to the true signed pair. Neither run rejects.

| Faults | Join offset | $u$ | Ordinary L3 | Forced L3 | Effect on XX |
|---:|---:|---|---|---|---|
| 7 | 26 | 33–39 | Old label at 95 | New label at 107 | Wrong becomes correct |
| 6 | 0 | 8–13 | Old label at 55 | New label at 107 | Correct becomes wrong |

All earlier payments match. In the first case a partner had already
paid the new label on L2 at 71. The other charge promotes at 81 and
reaches the L3 boundary at 95. There it can pay the old label, or stay
on an open seam until the delayed split at $52+55=107$. The difference
is exactly the meter bit. In a separate $d=17$ divider example, changing
the duration from 36 to 38 fixes the outcome in phase 2 even though
**both** durations skip L3. The L2 expiry at 55 coincides with the
36-round delayed split, and precedes the 38-round delayed split.

### Exhaustive and adversarial sweeps

The distance-seven joined circuit contains 14,928 locations and
111,700 nonidentity Pauli variants. There are 6,237,723,864 choices
of variants on two distinct locations. The [pair sweep](../php/walk_lake_short.py)
covers them by linear projection into the independent CSS sectors.
It preserves all detector coordinates and times and the corresponding
true Bell sign. A product Pauli from a CX occupies one location.
Each sector's nonlinear decoder is run on the XOR of its two inputs.
An empty projection or identical pair reduces to a checked singleton
or the empty run. Alternative faults at one location also multiply
to a singleton or identity. If the earlier input has cleared all fields
before the later one begins, the signs just XOR. All remaining pairs
are compared in packed batches.

There were 4,187 nonempty distinct effects for ZZ and 4,391 for XX.
Counting **effect pairs times drift phase**, ZZ had no failures.
XX had 3,158 silent failures and no rejections. All 3,158 failed below
the first skipped plane. A disjoint 1,318 cases reached it. The forced
opening broke all 1,318 and fixed none. These are counts after
deduplication, not probabilities or counts of equally likely shots.

A second attack takes nonempty contiguous intervals on the $2d$ patch
data sites of the same vertical line, omitting the bridge site. It
tests four offsets $0,1,d+1,2d+1$ and three phases. The columns give
the **least weight found within this set**. A change includes a
different rejection status or a different accepted sign.

| $d$ | Reach $K$ | Fail | Change under forced opening | Fixed / broken by forcing, cases |
|---:|---:|---:|---:|---:|
| 7 | 3 | 3 | 3 | 0 / 74 |
| 9 | 4 | 4 | 9 | 2 / 0 |
| 11 | 5 | 5 | 11 | 3 / 0 |
| 15 | 5 | 5 | none | 0 / 0 |
| 17 | 6 | 6 | 13 | 0 / 2 |
| 19 | 6 | 6 | 6 | 5 / 72 |
| 25 | 6 | 6 | 6 | 17 / 699 |
| 27 | 8 | 6 | 27 | 4 / 0 |
| 35 | 10 | 7 | 35 | 4 / 0 |

For $d=7$ the separate powerset sweep also includes every subset on
this line at every joined round, one round at a time. Of 786,432
mask, time and phase combinations, 131,630 reached $K$. Forcing the
missing opening fixed 402 failures and caused 32,198. Most masks in
this test have high weight. Neither scan samples the physical noise law.

## Circuit-level noise

The [sampler](../php/walk_lake_rect.py) uses probability $p$ on gates,
resets and reports, and $p/10$ on occupied idles. CX faults are uniform
over the 15 nonidentity two-qubit Paulis. The two projections of a
sampled fault remain in the same shot. The model assumes error-free
classical operation. A wrong accepted Bell sign and a receiver rejection
are disjoint failure categories. The arrival count overlaps both.
The remaining columns count shots that switch between failure and
success under the paired forced-opening control.

### Noise in the joint only

The input pair is clean. After the physical split the decoder drains
on separate noiseless patches with the usual moving comparisons and
full guard. Each batch of 2,048 independent shots has one drift phase.
All three phases are equally represented. These are 399,360 sampled
histories, with the control evaluated on the same inputs. If nothing
reaches $K$ its answer is identical by construction.

| $p$ | $d$ | Shots | Wrong accepted | Rejected | Reached $K$ | Fixed / broken |
|---:|---:|---:|---:|---:|---:|---:|
| 0.00003 | 7 | 98,304 | 0 | 0 | 0 | 0 / 0 |
| | 9 | 49,152 | 0 | 1 | 1 | 0 / 0 |
| | 17 | 12,288 | 0 | 0 | 0 | 0 / 0 |
| | 25 | 6,144 | 0 | 0 | 0 | 0 / 0 |
| | 27 | 6,144 | 0 | 0 | 0 | 0 / 0 |
| 0.0003 | 7 | 98,304 | 81 | 54 | 88 | 0 / 9 |
| | 9 | 49,152 | 16 | 11 | 11 | 0 / 0 |
| | 17 | 12,288 | 2 | 0 | 0 | 0 / 0 |
| | 25 | 6,144 | 0 | 0 | 0 | 0 / 0 |
| | 27 | 6,144 | 1 | 0 | 0 | 0 / 0 |
| 0.001 | 7 | 24,576 | 485 | 286 | 454 | 1 / 22 |
| | 9 | 24,576 | 397 | 164 | 164 | 0 / 0 |
| | 17 | 6,144 | 98 | 24 | 25 | 0 / 0 |

The single failure in 6,144 shots at $d=27$, $p=0.0003$ occurred below
the first skipped plane. Zero in 6,144 at $d=25$ is weak evidence.
Even under an independent constant-rate model it gives a one-sided
95% upper limit of about $4.9\times10^{-4}$, from $1-0.05^{1/6144}$.
The sample sizes cannot establish a threshold or monotonicity.

The [failure replays](../tests/test_walk_lake_short.py) retain small
subsets of four sampled histories. Repeatedly remove a fault if the
two discrepancies, rejection and arrival indicator stay unchanged.
The resulting subsets need not be globally minimal. The test translates
each location, verifies the translated physical gate and replays all
three phases. For a distance increase $h$ divisible by four, shift x
by $2h$, and y by $h$ in the upper patch or $3h$ in the lower. This
keeps the displacement from the high transverse edge and nearest
longitudinal divider. Shot indices are zero based within a saved run.

| Original $d,p$, shot | Faults before → after | Same subset at larger distances |
|---|---:|---|
| 9, 0.00003, 47765 | 4 → 3 | Rejects in two phases at 9. Clears at 13. |
| 17, 0.0003, 8891 | 33 → 4 | Wrong in two phases at 17 and 21. Clears at 25. |
| 17, 0.0003, 12130 | 45 → 4 | Wrong in one phase at 17 and 21. Clears at 25. |
| 27, 0.0003, 3850 | 150 → 5 | Wrong in all phases at 27. Clears at 31 and 35. |

### Noise throughout preparation, merge and guard

In a separate 5,001-shot experiment the live channel prepares both
patches for $H$ noisy rounds, joins for $P$, then continues for another
$H$ noisy rounds. It snapshots the meter at its deadline before the
ideal terminal probe and drain. The first skipped level is monitored
throughout, even during independent memory. Drift phase rotates per shot.

| $p$ | $d$ | Shots | Wrong accepted | Rejected | Reached $K$ |
|---:|---:|---:|---:|---:|---:|
| 0.00003 | 7 | 2,049 | 0 | 0 | 0 |
| | 9 | 1,026 | 0 | 0 | 0 |
| | 17 | 513 | 0 | 0 | 0 |
| | 25 | 129 | 0 | 0 | 0 |
| | 27 | 129 | 0 | 0 | 0 |
| 0.0003 | 7 | 513 | 6 | 10 | 17 |
| | 9 | 513 | 2 | 6 | 6 |
| | 17 | 129 | 0 | 0 | 0 |

These are two-patch Bell experiments. The [full program runs](walking-lake-aperture.md#evidence-and-limits)
are separate. The live [calendar regression](../tests/test_walk_lake_short_calendar.py)
executes all 32 companion encodings at both extreme even alignment waits
for $d=7,9,25,27$. It checks every meter read at its actual deadline,
the alignment and all switch gaps, including the one deliberately short
gap. The old offline validator still enforces the longer calendar.
No change to the recorded switch RTL is implied.

## Reproduce

From the repository root with the [walking dependencies](../requirements-walk.txt)
installed, the following commands exercise the short-contact witnesses,
the integer implications using the Z3 executable, and the saved numerical
studies, respectively.

~~~sh
python -m unittest tests.test_walk_lake_short tests.test_walk_lake_short_time tests.test_walk_lake_short_calendar
python -m tests.test_walk_lake_erosion_review --symbolic
python -m php.walk_lake_short --check
~~~

The last command takes several minutes. Add the option
<code>--part</code> with one of <code>pairs</code>, <code>chains</code>,
<code>subsets</code>, <code>joint</code> or <code>live</code> to check a
single study. Omit <code>--check</code> to print JSON. The saved file
includes shot counts, seeds, batch size where applicable, and examples.
The pair examples specify phase and each fault's offset, layer, gate,
relative sites and Pauli. Chain and subset examples specify weight,
offset, phase and a bit mask ordered from the top excluding the bridge
site. The S-expression checks cover integer implications only.
