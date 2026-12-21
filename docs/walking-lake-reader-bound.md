# A noisy destructive Y measurement at a walking cut

[Reader](../php/walk_lake_y_read.py) · [Compiler check](../php/walk_lake_reader_certificate.py) · [Adversarial tests](../tests/test_walk_lake_reader_certificate.py) · [Adaptive bound](walking-lake-adaptive.md)

**The old patch can stop moving before its result is known.** The
argument keeps both CSS comparisons and a linear number of stationary
extractions at the input of the Y reader. Once the physical instrument
finishes, those comparisons can be resolved entirely from the saved
records. A new patch in the same slot can then walk in parallel with
that calculation.

## Claim and assumptions

Use the [adaptive circuit model](walking-lake-adaptive.md#proposed-bound),
odd $d\ge7$, `Calendar.scaled(d)`, faithful classical operations and
the admitted geometries. Let $R$ bound the number of stationary Y reads
on a path. In the current image language $R\le N$, the request count.
Use one local stochastic bound of strength $p$ on the physical walker,
station and launcher faults, including resets, occupied idles and
reports. A faulty two-qubit gate counts once. Require this on potential
locations or on the joint event that the specified locations are used
and faulty. A reset breaks the old quantum history. Leakage, unmodelled
couplings and classical faults are outside this model.

Subject to the [closed Y circuit identities](walking-lake-launch-review.md#a-family-of-y-sign-representatives)
and [matching assumptions](walking-lake-source-bound.md#graph-hypotheses),
add to the exceptional event in the adaptive bound at most

$$
 b_{\rm read} \le C_0 R d^3 \sum_{k\ge \lambda d} (C p)^k .
$$

Off that event the readers supply **local Pauli faults on the last
walking step**. Jointly with the original walking errors and projected
source errors they have local stochastic strength
$\rho=O(p^{1/C_1})$ for fixed positive constants, increasing $C_1$ if
necessary. Thus for sufficiently small $p$ the walking term still has
stretched exponential suppression in $d$, conditional on the same
erosion and adaptive lemmas. No additional raw logical mark is needed
for MY. A raw T injection still has its own mark term. No estimate of
the threshold or of the error at $d=7$ follows.

The reduction below holds for **any incoming history**, including
active charges, incorrect previous reports, an entangled state and a
macroscopic incoming Pauli. Only the subsequent claim about the
probability of a correct result needs a stochastic bound on that history.

## What the matcher can see

Freeze the actual instruction and measurement choices as in the
[transcript argument](walking-lake-adaptive.md#1-freeze-the-transcript-including-the-mistakes).
Work with sign differences on this schedule. At the even cut $E$ let
$h$ be the pending discrepancy of the last expansion against the data
checks. The reader returns three types of rows.

* $D$ are internal parity checks with fixed ideal offsets. These alone
  go to the station matcher.
* $C$ reads every incoming CSS check. Write $c$ for the change due to
  reader faults, relative to an ideal measurement on the same input.
* $Y$ reads the positive $i\bar X\bar Z$ with X on the top row and Z
  on the left column. Write $y$ for its change.

The signed input flows imply that every nonzero ideal record amplitude,
as a bra on incoming data, is a joint eigenbra of the $d^2-1$ independent
stabilizers and this logical Y. These $d^2$ commuting observables fix a
one-dimensional space. Extra record detail changes only its scalar.
Summing over the detail gives the joint projective measurement by
completeness. This also fixes the conditional action on entangled
spectators. Pauli faults permute the labels, with all changes linear
over $\mathbb F_2$ for a fixed circuit. In particular an input Pauli
cannot change $D$, even in a noisy reader. No restriction to code
states or to a prepared Y eigenstate is needed.

For the predicted check and Y changes $\hat c,\hat y$ use the checked
matching on $D$, combining its two frame predictions by XOR for Y.
The quantities entering the old decoder and its signed meter are

$$
                 h+c+\hat c,\qquad y+\hat y .
$$

The latter adds to the **sum** of the two incoming sign discrepancies.
The instrument's ideal check probe occurs twice in the comparison
and cancels. There is no physical probe. [`Channel._port`](../php/walk_lake_channel.py)
adds raw and predicted signs to separate lanes and toggles the
comparison in `pending`. Thus a Pauli $P$ with syndrome $c+\hat c$
and commutation bit $y+\hat y$ against logical Y reproduces exactly
the input to the nonlinear walking decoder and the required meter
discrepancy. Put it on the last occupied walking idles at $E-1$.
In the plan for this gait site $(x,y)$ at the cut is $(x+1,y-1)$
in doubled coordinates at those idles.

This substitution preserves the signed functional, with any change of
the raw sign paired with the same change in its prediction. It need
not preserve the two lane words individually. For D0 `Measure` the
controller commits the corrected bit. For the [direct pair](walking-lake-parity.md#direct-program-and-local-control)
D4 contributes to the raw XOR in m1 and its prediction contributes
separately to the Z2 frame. Use those two together, once. The guarantee
requires a verified program using that convention. It would not give
a corrected independent measurement to an arbitrary consumer of raw m1.

## Why the launch graph is valid in reverse

Consider a single physical fault of the [reversed launch](../php/walk_lake_y_read.py).
Use the label order `(D,C,Y)` with $C,Y$ now the outgoing discrepancies
of the forward launch. A reverse fault $P$ after $U^\dagger$ maps to
the forward fault $UPU^\dagger$ after $U$. This uses the same location
and permutes its Pauli alternatives. A live idle maps to itself.
A reset error maps to a flipped report in its basis, and conversely.
All of these are statements about fault support. The argument never
assumes that running a stochastic channel backwards preserves its law.

To see that the **indexed labels** coincide, pull every launch row
backwards from its output Pauli. On a measured wire insert the measured
Pauli if its report appears in the row. On a newly reset wire the only
allowed terms are identity and the reset stabilizer. The latter selects
exactly the corresponding reversed measurement. Between those ends the
two traversals use inverse Clifford maps, so their Pauli at every
corresponding cut is identical up to sign. The fault's commutation bit
with that Pauli is the label change. This proves equality for products
too. Internal rows end with identity on incoming reader data.

[`certify`](../php/walk_lake_reader_certificate.py) runs once on construction
of a cached `readout(d)`. It checks the stationary CSS prefix, the
comparison chains, time-reversed gate locations, live wire coverage,
noise placements and the full indexed row transfer. It propagates
the two generator sensitivities per wire and verifies the report
column for every reversed measurement. The construction separately
checks the positive signed input flows and compares the fixed detector
offsets. Support is checked with all noise channels enabled, independent
of the rate used by the solver. The proof relies on the prescribed
Clifford templates for all distances. Compiling a particular instance
also checks the actual inverse emitted for that distance.

## Removing a component of reader faults

1. Map actual station faults to the forward circuit as above. Use the
   [checked graph](../php/walk_lake_source_graph.py) and its complete
   physical labels. Group faults and selected edges by shared internal
   detectors, with separate local boundary stubs. Include each zero-hit
   fault as a singleton. Each component has zero internal syndrome.
2. A component with $k$ actual faults has $O(k)$ selected edges. The
   [short-component check](walking-lake-matching-review.md) charges at
   most eight per hit. With exact bounded positive integer costs replace
   the component by the bounded comparisons for its $k$ faults and use
   optimality. For the [bounded solver](walking-lake-buffer-bound.md)
   include each actual fault's bounded comparison chain and the local
   forest connectors in the grouping. That solver bounds selected
   edges plus connectors by four times the size of the comparison
   chain in each connected group, splitting all boundary stubs.
   Restoring canceled comparison edges and joining the pieces of each
   intact fault can only merge groups. The bound therefore sums to
   $O(k)$ here too. Comparison edges and connectors carry no correction
   labels. No argument here permits joining distant faults just because
   they touch a common virtual boundary.
3. Lift the selected edges to their matching physical responses,
   including both the port and sign labels. The sum in each component
   is internally silent with $h'\le C_2 k$ elementary contributions.
   For $k<\lambda d$ take $\lambda$ sufficiently small that $h'$ is
   below both the closed Y distance and $L=(d+1)/2$.

The [closed distance argument](walking-lake-launch-review.md#a-family-of-y-sign-representatives)
uses $d$ equivalent Y signs, with final row $r$, column $d-1-r$ and
old check product at extraction $\lfloor r/2\rfloor$. An elementary
fault changes $O(1)$ of them. With all internal and departure
comparisons zero, a wrong sign would change all $d$.

Take the **last** stationary CSS extraction in the forward suffix
untouched by this component alone. There must be one. The early
part through that extraction has silent comparisons, and its last
reports agree with its output data checks. Giving it an ideal
continuation closes the departure face. The closed distance bound
therefore makes its Y discrepancy zero. The remaining part starts from
a clean baseline and is internally silent too. Consecutive comparisons
force every late report change to vanish. Its residual check and Y
labels are exactly those of its final data Pauli. Each elementary
fault adds bounded data weight and existing data errors do not spread
to other data through intact stationary extractions. This gives the
required $P$ of weight $O(k)$ for the component. No clean round of
the actual computation has been assumed.

## Counting jointly with the incoming walk

A lifted component, including the auxiliary paths if used, is connected
after a constant local enlargement in a bounded-degree spacetime graph.
The last untouched extraction leaves at most $h'$ later rounds. Hence
a specified output site of $P$ is within $O(k)$ of the component.
There are at most $C^k$ choices rooted there, counting local types,
a bounded-length traversal per vertex and a polynomial choice for one
root offset. The entire station has $O(d^3)$ possible roots. Charging
components with $k\ge\lambda d$ anywhere gives $b_{\rm read}$.

For $n$ specified effective fault sites take the first still uncovered
site in a fixed order and record one witness contributing to it. Remove
all specified sites covered by that witness and repeat. A physical walk
fault can serve as a singleton even where a projected Pauli also lands.
Include [outgoing source witnesses](walking-lake-source-bound.md#counting-the-remaining-errors)
in this same enumeration. Each component covers at most $C_1 k$ sites.
Witnesses from the actual run have disjoint sets of **real** faults.
For $K$ real faults the ordered component sizes have at most $2^K$
choices and the contents have at most $C^K$ choices. Apply $p^K$ once
to their union and sum from $K\ge n/C_1$. This proves the joint strength
claim. Neither successful matching nor a particular branch is used to
condition the probability measure.

## Concurrent replacement

Both CSS sectors take their final ordinary comparison at $E$. [The
wall rule](../php/walk_lake_overlap.py) supplies no temporal absorber
for MY. Thereafter the old lifetime receives no further input. Its
previous switch was at least $H$ rounds away. By the usual age bound
the last descendants drain or trigger a sticky abort within the old
guard. Suspend at $E$ until the face is available and replay in logical
time with the original phase. [Buffering](walking-lake-buffer-bound.md)
must cover the actual delay. Any additional physical waiting rounds
would need their own noisy history.

The stationary instrument and its upstream runway stay reserved for
$P_{\rm time}=2d+2$ rounds. A pair returning to Z+ can start both fresh
lifetimes at $E+P_{\rm time}$, or at $E$ on the X-only branch. These
are disjoint quantum lifetimes and separate decoder graphs. Their old
and new signs, pending rows, messages, charges and delayed walls must
remain separate, including when both use the same physical slot name.
The vacant V bank under each recycled D slot carries the new state
during the overlap. No transverse or surgery link to the old lifetime
is active. The new patch gets its full $H$ before use. Thus a small
fault group that meets both cuts splits by lifetime for the isolated
motion argument. There is only a constant factor more local volume in
the witness count. Copying a pending row into a new lifetime or
resetting the old decoder on physical reuse would invalidate the proof.

## A failure if the wrong interval is shortened

Let $d=2m+1$. Reverse the [launch attack](walking-lake-launch-review.md#the-attack).
At check centers $(m,m+1)$ and $(m,m+2)$ in undoubled coordinates,
flip both resets in each of the $L$ initial CSS extractions and again
at the reversed transition. Use X on a Z reset and Z on an X reset.
Put a Z at the final walking idle of the central data site. The
$2L+3$ faults give no internal hits, a wrong Y sign and one residual
check per sector, X at $(m+1,m)$ and Z at $(m,m+2)$. Both isolated
charges exit low. Their two frame corrections cancel in Y, so the
reader returns the wrong result without rejecting. For a standalone
MY on a definite input, strike this set together with probability
$p^{2L+3}$ and otherwise strike nothing. This satisfies the local
stochastic bound. A bounded $L$ would therefore allow a fixed failure
probability at arbitrarily large distance. This attack alone leaves
open other growing lengths. The production length raises this
particular attack to $d+4$ faults. The saved time in concurrent
replacement comes **after** the instrument.

~~~sh
python -m php.walk_lake_reader_certificate 3 5 7 9 13 17 19
python -m unittest tests.test_walk_lake_reader_certificate tests.test_walk_lake_y_read
~~~

The compiler check passed at those seven distances. At $d=7$ it covered
411 internal rows, 48 input checks and 5,934 physical locations,
including 2,280 occupied idles and 34,180 nonidentity fault alternatives
in total. At $d=19$ the corresponding totals are 7,389 rows, 360 checks,
95,736 locations, 31,638 idles and 601,210 alternatives.

The [regressions](../tests/test_walk_lake_reader_certificate.py) inject
the attack at $d=7,9$ in all three drift phases with $L=0,1,(d+1)/2$.
They also move weight-14 Pauli patterns across the interface on 18 noisy
histories, covering both sites, pending comparisons, moving fields and
nonempty matching. A mutation multiplies the Y sign by an internal
detector. It still passes the signed ideal flow check and fails the
indexed noise check. Other mutations shorten the CSS prefix, omit
idles, change an adjoint gate and permute detector IDs.
