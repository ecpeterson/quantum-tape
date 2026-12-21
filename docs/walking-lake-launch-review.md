# Adversarial review of the open T and Y sources

[Source reduction](walking-lake-source-bound.md) · [Adaptive argument](walking-lake-adaptive.md) · [Gate-level checks](../tests/test_walk_lake_launch_review.py)

**Keep the linear Y memory interval.** If $L$ noisy CSS rounds follow
the mixed transition, $2L+3$ faults can give an undetected wrong Y to
the current walking decoder. With no interval this costs three faults
at arbitrary distance. The live choice $L=(d+1)/2$ makes this example
cost $d+4$. This is an upper bound on the number needed for a failure,
with no claim of minimality.

In the other direction there is a direct linear-distance argument for
the Y sign when all check differences, including departure, vanish.
It works even for disconnected fault sets. Combined with a clean cut
inside a *single lifted component*, this gives a second proof of the
Y part of the open matching reduction. The remaining assumptions include
the signed launch identities, the circuit noise model, correct support
enumeration, and the [componentwise check of the selected correction](walking-lake-matching-review.md). No estimate of a practical threshold follows.

## The attack

Use the [Y launch coordinates](walking-y-scaling.md) with undoubled
integer check centers and $d=2m+1\ge7$. Use doubled coordinates for
data only where indicated.

1. Flip the two transition measurement reports at $(m,m+1)$ and
   $(m,m+2)$. These records form one entire old P product, so it
   sees even parity. Exactly the first record appears in the Y sign.
   Their new Q owners are the X and Z checks at the same centers.
2. Flip those same two check reports in each of the following $L$
   stationary CSS rounds. All comparisons remain zero, including the
   first one against Q.
3. On the final occupied data layer insert Z on the central data
   qubit at doubled coordinates $(d,d)$. For $L>0$ this is the
   final occupied idle. There is no subsequent measurement of that
   Pauli *inside* the source. It misses the top and left logical
   lines and changes the two X checks at $(m,m+1)$ and $(m+1,m)$.

Any positive-cost matcher chooses no edges. The true Y sign is flipped.
The departing checks are now X at $(m+1,m)$ and Z at $(m,m+2)$. In
particular, one check of each type lies in the interior. A data Pauli
with this syndrome has weight $\Omega(d)$, since the lone endpoint in
each sector must connect to an absorbing edge. With a short memory
interval the projection to $O(k)$ data sites per $k$ faults already
fails here.

This also gives an actual decoder failure. From [`site`](../php/walk_lake_channel.py)
both charges start at longitudinal coordinate $u=m$, the last column
on the low side of the divider. There is no other charge in either
sector. Fine leaves each alone. Every upper motion keeps $u$ fixed
or decrements it, and drift strictly decrements it every third tick
until the charge reaches the low lip. The sum of the message timers
is at least $6d$. Both charges therefore exit low during the source's
ordinary free walking guard, before the next operation. The two frame
changes cancel in the Y sign. The physical sign error survives.

Use that Y for FIX with a clean equatorial T resource. When the
consumer chooses S, the sign gives an extra Z on D4 before the return
CX04. In the ordinary request it becomes $Z_0Z_4$, word 544. All
factory checks pass. A stochastic model in which exactly this event
occurs with probability $p^{2L+3}$ and all other locations are clean
satisfies the local stochastic bound at strength $p$. The first dock
bit is independent of the later Y and selects S with probability
one half. Thus this model alone gives a wrong release probability
$p^{2L+3}/2$ in an otherwise ideal request with raw T error rate
$q=0$. A bounded $L$ would
prevent suppression with distance and $L=O(\log d)$ would allow
only polynomial suppression against this attack. The argument
excludes a projected constant weight per fault for $L=o(d)$.
It does **not** rule out some stretched exponential exponent at
$L=d^\alpha$ with $0<\alpha<1$.

The [tests](../tests/test_walk_lake_launch_review.py) change the real
report channels and insert the data fault in Stim. They check
$d=7,9,17,19$ at $L=0,1,(d+1)/2$. The resulting packet for a fixed $d$
is identical for all three choices. At 7 and 9 feeding this packet to
the actual consumer with dock coin one gives a released wrong gate in
all three drift phases, with conditional entanglement fidelity below
$10^{-15}$. This negative control leaves the ordinary launch interval
in the live machine unchanged.

## A family of Y sign representatives

Consider a **closed** source error sum, with both internal and departure
checks zero. The closure will be removed below. We may XOR any detector
row into the Y-sign discrepancy. For each $0\le r<d$ choose

$$
 c=d-1-r,\qquad t_r=\lfloor r/2\rfloor .
$$

Number the old extractions from 0 (startup) through $m$ (last ordinary).
Let $K_r$ comprise the old Z checks in the southwest rectangle
$a\le c,\ b>r$ and the old X checks in the northeast rectangle
$a>c,\ b\le r$. Build the following functional of the original output
sign and comparisons.

* Shift the final X line to row $r$ and Z line to column $c$.
  Add the full chain of comparisons, including departure, for the
  new X checks with $b\le r$ and new Z checks with $a\le c$.
  This leaves the shifted output Pauli and the corresponding Q records.
* For the old checks of $K_r$, add the comparison chain from old
  extraction $t_r$ through the last old comparisons and the transition P
  comparison. Its two ends are the selected old reports at $t_r$ and
  their P products.

All transition records cancel. For a transition record $v$ with P
owner $p(v)$ and Q owner $q(v)$, its coefficient before adding P is

$$
 [a_v+b_v\le d] + [q(v)\text{ is X},\ b_{q(v)}\le r]
                    + [q(v)\text{ is Z},\ a_{q(v)}\le c].
$$

Substituting the [owner maps](walking-y-scaling.md#three-maps-of-the-final-records)
gives $[p(v)\in K_r]$. More explicitly, for an old Z owner the bit
is $[r<\min(b,d-a)]$, and for old X it is
$[r\ge\max(b,d-a)]$. Northwest of the anti-diagonal old and new
types exchange, and southeast they agree. On a P pair the first
record gives $1+[d-a\le r]$ and the second gives $[a\le c]$, equal
because $c=d-1-r$. The extra Q records on the east side attach to X
checks at the same height. Those on the south attach to Z checks in
the same column. This is the complementary
choice of lines that cancels **every** P pair at once.

The functional is now just the Pauli discrepancy on the final shifted
lines plus the change in the product of old reports of $K_r$ at $t_r$.
These are differences in signs, so fixed ideal offsets cancel. Each
elementary fault changes only a bounded number of the $d$ functionals.

1. A single fault propagates to a bounded number of final data sites.
   An old data Pauli persists locally in all later old rounds, spreads
   by bounded depth at transition and then persists locally in the CSS
   suffix. The [launch circuit identities](walking-y-scaling.md#locality-and-cleaning)
   supply these facts. Each final site meets at most two choices of $r$.
2. Direct report changes during an old faulty extraction can hit at most
   two choices, since at most two $r$ use the same $t_r$. Choosing one
   common extraction for all representatives would lose this property.
3. In later intact old extractions a propagated data error flips the
   selected report product exactly when it anticommutes with the
   product of the old checks in $K_r$. That product has support only
   on row $r$ or column $c$ of old data. Indeed, away from those two
   cuts the four candidate neighboring centers of a data site are
   uniformly inside or outside each rectangle. Inside, two selected
   checks of the relevant type cancel. The west and south sides
   retain the Z centers and north and east retain the X centers.
   The missing southwest corner datum is absent, and the northeast
   corner center is of the opposite parity from X. Thus one old
   data site affects at most two choices of $r$ by this route too.

For a wrong sign with zero internal and departure checks all $d$
functionals must be one. The bounded incidence per physical fault
therefore requires $\Omega(d)$ faults. This includes arbitrary sums
of physical locations and of the signed lifts of selected matching
edges. There is no geometric connectedness assumption in this step.

The reverse calculation on the emitted circuits found a maximum of
five changed representatives per fault at the tested $d=7,9,13,17$.
Sharing the same final old extraction instead gave all 17 changes
from a single fault at $d=17$. The all-distance argument only needs
a constant bound.

## Removing the closure

Take one internally silent component after lifting its selected edges.
Suppose it contains $h$ elementary contributions including lifts.
For $h$ smaller than a sufficiently small multiple of $d$, there is
a stationary CSS extraction in the suffix untouched by that sum.
It need not be clean in the physical run. Split the sum immediately
after that extraction and consider the two parts by linearity.

The early part alone has all comparisons through that round zero.
Its output data checks agree with the last stationary reports, so
replacing the rest by a clean continuation also gives zero further
comparisons and zero departure discrepancies. By the preceding
argument it has zero Y discrepancy. Consequently the late part is
itself internally silent. It is confined to the ordinary stationary
CSS circuit, with a clean baseline. The comparison chain from that
baseline shows its last report changes are zero. Its departure
syndrome and sign are precisely those of its actual final data
Pauli. Ordinary stationary data errors do not spread from round to
round, so this Pauli has weight $O(h)$. Thus the projected weight
bound itself holds without a geometric connectedness hypothesis for Y.
The [probability argument](walking-lake-source-bound.md#counting-the-remaining-errors)
still uses connected components to count the possible witnesses.

The same clean-cut reasoning for T must retain the two seed directions.
An initially silent T mark need only be localized to the corner by the
[deterministic wedge](walking-tip-audit.md#inclusive-diagonal-preparation).
For a small connected component missing the first extraction, untouched
initial checks supply a full baseline, ruling out a logical sign before
the clean cut. For a component touching the first extraction, the
alternate diagonal representatives force a sign-changing component
to come within its diameter plus a gate-range margin of the seed.
The independent-input error floor remains.

## Checking the physical response model

The [live response calculation](../php/walk_lake_source_response.py)
and [review suite](../tests/test_walk_lake_launch_review.py) propagate
X and Z sensitivities backwards from every detector and sign through
the primitive circuit, using explicit Clifford XOR rules. The calculation enumerates
all single- and two-target Pauli alternatives at the actual noise
locations before comparing with the undecomposed model. At $d=3,7,9$
both T and Y have exact support equality in both directions, including
all output labels. This comparison is independent of the graph
projection and of the model's probability decomposition.

There is a useful algebraic reason for expecting equality. For a
uniform depolarizing error on $j$ qubits let $G=4^j$. Its nonconstant
Pauli characters have expectation $1-Gp/(G-1)$. The same law results
from applying each nonidentity Pauli independently with probability
$u$ satisfying $(1-2u)^{G/2}=1-Gp/(G-1)$, since precisely $G/2$
Paulis anticommute with any fixed nonidentity Pauli. At the positive
support-check rates all these elementary terms are present. Mapping
linearly to detector and sign differences and merging identical
responses preserves nonzero support. The physical fault unit for
the probability bound remains the original gate. This identity
does not certify arbitrary software transformations or arbitrary
noise channels.

Finally, the same reverse calculation carries independent X and Z
tags for every final data site. On the T stationary suffix following
the first round and the entire Y CSS suffix, telescope each check
from the preceding baseline through the departure probe. For every
elementary fault this result and both relevant signs agree exactly
with the syndrome and low-line intersections of the tagged data
Pauli at $d=7,9,13$. The largest data weight is at most four in
these checks. Linearity verifies the identity for all combinations
of those faults.

~~~sh
python -m unittest tests.test_walk_lake_launch_review
~~~
