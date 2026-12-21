# A threshold argument for the all-timed walking NARROW circuit

[Schedule and measurements](walking-lake-patient.md) · [Decoder](../php/walk_lake_overlap.py) · [Physical sign check](../php/walk_lake_certificate.py) · [Check results](walk-lake-certificate.json)

The [regression checklist](walking-lake-proof-checks.md) maps the
assumptions below to executable checks. Run `python -m tests.check_walk_lake_proof`
from the repository root after changes to this family.

For the adaptive two-ring processor see the
[extension to live decisions](walking-lake-adaptive.md). The
[choice of full-resolution upper planes](walking-lake-density.md)
is a proof and layout decision, with a cost that grows with distance.

The [erosion review](walking-lake-erosion-review.md) checks the
integer inequalities and gives an all-distance counterexample to
capping the transverse connection time after a split.

## Claim and scope

Consider one [NARROW](../php/walk_route.py) on five open patches,
with its ten contacts in seven windows, including the three parallel
windows. Use the odd-distance family `Calendar.scaled(d)` with the
default clocks, one syndrome row per tick, ideal port probes, and
faithful classical processing. Run through the final probe and drain.
Let $M$ count the physical fault locations. For any specified set of
$k$ distinct locations require probability at most $p^k$ that they
are all faulty. Allow arbitrary Paulis on the targets of a faulty
location and flipped measurement reports. One correlated CNOT fault
is one location, even across the two sectors.

**Proposed theorem.** There are constants $p_*>0$, $\eta>0$ and $c>0$,
independent of distance, such that for $p<p_*$ and sufficiently large
odd $d$,

$$
\Pr[\text{rejection or any wrong final frame bit}]
  \le M \exp(-c d^\eta),\qquad M=O(d^3).
$$

One can instead let $c$ depend on the margin below threshold. The
deterministic implication is useful on its own. A failed operation
requires $\Omega(d^\eta)$ distinct physical faults, even if the
placements follow the dividers and surgery times as $d$ grows.
The argument gives no useful numerical value of $p_*$ or minimum
experimental distance. The observed small-distance triples are
compatible with this claim.

This is a proof argument for the specified mathematical model. The
endpoint test is the signed Pauli transfer of the Clifford operation.
It includes rejection as a failure. It leaves open a live output
interface without perfect probes, individual adaptive meter deadlines,
non-Clifford resources, classical faults, and the constant-density
hardware problem. It uses a growing stack of full-width message planes.
There is no assumption that the device can postselect live data.

The organization follows the spacetime clustering idea in Selub,
Bhardwaj and Lake [§6.5](https://arxiv.org/html/2609.11457v2#S6.SS5)
and their [surgery analysis](https://arxiv.org/html/2609.11457v2#S8.SS2).
The walking gates, signs, local moves, timers and terminal rule require
their own checks here. The two estimates imported from this repository
are the [rectangular circuit identities](walking-surgery-locality.md)
and the [one-plane motion bound (1)](walking-lake-erosion.md#two-histories-on-the-same-half).
Both are used below with their hypotheses specified.

The proof goes through three questions.

1. Which boundary, if any, must a small set of physical faults pay?
2. How high in the stack can its activity go when run alone?
3. When can we remove it from a continuously noisy run without
   changing what the decoder does to everything else?

The important distinction is between *where a decision came from*
and *where a bit can still exist*. Collisions can change a decision
through a long chain of influences. But for two groups to interact
for the first time, some occupied bits from each group must actually
meet. The timers bound this second distance even in a busy decoder.

## 1. The physical identity

All signs are ten-bit vectors and all sums in this section are XORs.
Work in a single CSS sector $b$. A sign on a Z measurement is sensitive
to X errors and conversely. For a fault let $m$ be its physical logical
mask, $D_f$ its detector flips, and $\phi_v$ the decoder entry tap. We
need to account for the residual

$$
R_f=m+\sum_{v\in D_f}\phi_v.
$$

We show that every fault has a bounded list of nearby *virtual*
endpoints on absorbing faces. Their label sum is $R_f$. In each sector
their parity equals the parity of the real detections. Contributions from
both sectors add for a single physical fault. An endpoint with label zero
still counts for parity.

### One extraction

Use the [rectangular substitution](walking-surgery-locality.md#why-the-substitution-works-on-all-signs-simultaneously).
Push a fault through the remaining CNOTs of its own round. Write $r$
for flips on ordinary departing measurements and $e$ for errors on
translated data, including bridge and destructive readout flips.
Identify output coordinates with input coordinates by undoing the walk.
For this paragraph $B$ is check incidence, $C,E$ the contraction and
expansion record matrices and $D$ the restriction of departures to
old data read in basis $b$. The formal endpoint lists are

$$
u=Cr,\qquad v=Er+Be,\qquad u+v=Bz,\qquad z=Dr+e.
$$

Here $u$ contributes to the input comparison and $v$ to the output
comparison, possibly a same-round terminal comparison. A missing
comparison gives a virtual endpoint. The transport corruption of any
parallel logical line $\ell$ is $\ell^Tz$. These are local identities
of the four CX layers. All later comparisons are insensitive to this
fault by composition of the check flows. The [local support proof](walking-surgery-locality.md)
covers both gaits and rectangular aspect ratios, including the bridges.
All items are within a constant number of comoving sites and at most
one comparison of the fault. No decomposition into statistically
independent edges is used.

### Why the sign is local

On a square write $L,H$ for the labels of the two longitudinal
absorbers, low and high. For this calculation advance the labels of
facing lips at **join** when assigning weights to check records.
The decoder exits themselves change epoch at **split**. In the
[geometry](../php/walk_lake_compact.py) the detector tap on that square
is $H$. The coefficient on transport of its low logical line is
$L+H$. To see this, trace the [record equations](../php/walk_tile.py)
backwards. The output representative or destructive read initializes
this coefficient. Passing a longitudinal join toggles one lip and
adds precisely that measured product's mask to each participant's
incoming frame. In the transverse sector both squares have the same
$L,H$. Transport is on the concatenated low line, including its bridge
datum. Opposite-basis preparation or retirement has $L=H$. The
[face equations](../php/walk_lake_signs.py) check these conditions on
all ten joins and eight reads.

Let $h$ be the vector of high-label weights on the checks and $\ell$
the weighted logical lines used in the rectangle. First imagine every
contraction and expansion counted with weight $h$. In this convention
the residual inside a round would be

$$
\ell^Tz+h^T(u+v)=(\ell+B^T h)^Tz.
$$

The coefficient $\ell+B^T h$ is exactly the two **outer** data lines
with their respective labels. On a square this follows because the
sum of all checks in that sector is the sum of the two outer lines.
For a transverse merge use the same strip identity on the extended
rectangle. For a longitudinal merge name the squares A and B and the
four labels $L,O,N,H$ in order of outside low, old seam, new seam,
outside high. The tap is $N$ on A and the new seam checks, $H$ on B.
The A checks together with the seam sum to the two low lines of A
and B. The B checks sum to B's low and high lines. Thus the internal
low line of B cancels against its transport coefficient $N+H$, while
A's coefficient $L+N$ leaves $L$ on the outside. This cancellation
matters even deep in a long merge.

The corrections to this calculation are exactly the missing endpoints.
Use $a$ for their input weights and $b'$ for their output weights,
zero on ordinary comparisons.

| Place | Extra weight |
|---|---|
| First seam contractions | $a=O$ |
| Last seam expansions | $b'=N$ |
| First contractions omitted at opposite-basis preparation | $a=L=H$ |
| Last expansions omitted at opposite-basis retirement | $b'=L=H$ |

At a seam birth the new checks enter the measured product with weight
$O+N$ instead of $N$. The A checks entering that product use their
**previous expansions**. Those expansions get $N$ from the detector
at the join and $O+N$ from the product, giving their previous weight
$O$. This uses the preparation padding. At the split the dropped checks
contribute no expansion record. In the transverse sector the shortened
checks include the measured bridge factors, and the low line includes
the first bridge read. This gives exactly the $Be$ and $\ell^Te$ terms
for those measurements. A same-basis terminal read uses the final data
parities and the low representative in the same way. At the ideal ports
the probe weights and the low representatives give the two outer lines.

Equivalently, the weighted input and output Pauli supports are
$\ell+B^T(h+a)$ and $\ell+B^T(h+b')$. The extra seam strip restores
the two facing lines with the old labels at birth and new labels at
death. The omitted full strip at an opposite-basis temporal face
cancels the two spatial lines. These supports therefore glue at every
cut, including the temporal faces. This check is necessary because
measurement coefficients alone would leave an ambiguity about the
propagated data error.

We obtain the actual residual and parity rule

$$
R_f=(\ell+B^T h)^Tz+a^T u+(b')^T v.
$$

Put a virtual endpoint at each contributing outer-line datum of $z$ and
each missing comparison in $u,v$. The formula gives exactly their
labels. For parity sum the relation $u+v=Bz$ over all checks. The only
odd-degree data are on the two outer lines. Removing the missing
comparisons therefore leaves the claimed real parity. This works also
for a silent fault, and for cancellations at coincident addresses.
The identities apply per rectangle at the fault time with its incident
comparisons. Parallel rectangles do not exchange data.

The [backwards audit](../php/walk_lake_certificate.py) accumulates the
physical observables and entry taps from the compiled record indices
plus a unit bit per sector for parity. It propagates these weights
backwards and compares **every wire** just before each measurement layer
against the formula. It also checks the input port. The [finite checks](walk-lake-certificate.json)
use short circuits with the same transitions at distances 3, 5, 7, 11
and 17, including an odd-duration variant. Across 980 rounds they cover
662,850 physical records and 610,532 detector taps. They test the algebra and
implementation. The strip identities and gluing supply the uniform
argument for arbitrarily long intervals.

## 2. What can one isolated group do?

**Target lemma.** There are fixed constants $A,\epsilon>0$. For a set
of physical faults of spacetime diameter at most $s$, $1\le s\le
\epsilon d$, run alone with empty fields, all ten signs are correct
and there is no rejection. All fields vanish by $A s$ ticks after the
first fault. More importantly, all the activity fits below a stack
cut whose **cumulative timer** is at most $A s$. No live promotion
leaves that cut. Neither constant depends on the number of faults
inside the set.

Use comoving coordinates and maximum distance including time, with
a fixed multiplicative conversion between doubled coordinates and
decoder cells. Unwrap the five active slots in their order along the
seven-slot tape. For a Z sheet a convenient chart concatenates $d$
longitudinal units per slot and $(d+1)/2$ transverse units per row.
It folds the two seam columns onto one site. For X interchange the axes.
Open neighbor links are unit steps and closed links delete edges.
Retirement uses the output half-step. Folded and raw coordinates have
bounded local distortion, additive constants and bounded density in
both orientations. There is no decoder edge from the last active
column to the first across the unused slots.

### Clocks and ancestry

The [implementation](../php/walk_lake_patient.py) has a live-charge plane
of duration $F=7$, with three bounded local moves per tick, followed by
timed planes $T_i=12\cdot3^i$, $i\ge0$, each with three motion substeps,
one send and synchronized drift every third tick. Central message copies
and retained departures apply even on the last plane. Write

$$
\Delta_i=F+\sum_{j<i}T_j=1+T_i/2.
$$

This is an absolute delay from the physical input. An input at $\tau$
can reach level $i$ at $\tau+\Delta_i$. On promotion between message
planes, the lower plane takes any drift due that tick and the upper
plane accepts arrivals after drift. A promotion from the drift-free
fine plane misses that tick's drift.
Timers are tested before motion. Old arrivals can expire on the very
tick that a new hit enters the same site.

At every collision with odd parity choose a youngest incoming ancestry.
The [minimum-age rule](../php/walk_ca.py) makes the surviving age exactly
that ancestry's age. At even parity there is no surviving charge. No
charge ever branches. A message inherits a charge age or a previous
message age. A retention vote, including a coupled vote, requires the
retained bit itself. A central copy inherits its parent's age. Thus an
occupied site of age $j$ on plane $i$ after tick $t$ has a real hit
ancestor at $t-\Delta_i-j$. For the fine plane use delay zero. This is
true even in a dense background. It bounds where activity can exist,
without requiring the choice of ancestry to depend only on that hit.

For an isolated group, use $[a,b]$ containing all source comparisons,
including virtual endpoints, and bound both its temporal width and the
sum of its two spatial spans by an integer $w$. Increase $w$ by fixed constants
for the fine layer, so $w+1=O(s)$. In particular include every entry
into the first message plane with its fixed delay subtracted. Fine
motion and parity cancellation are local and a wall collects precisely
the charge it removes. There is no other way for the fine layer to
change parity. Even when a younger history wins, every entry on plane
$i$ lies in $[a+\Delta_i,b+\Delta_i]$.

### Interior erosion for the chosen clocks

First work away from longitudinal boundaries. Insulated transverse
ends are allowed. Suppose total input parity is even and there are
no absorbers in range. Only the transverse links discussed below may
change. For a large timer $T=T_i$, look just after $b+\Delta_i$.
Earlier levels are empty. Nothing could yet have gone higher. On the
next

$$
J=T-w-2
$$

comparisons every surviving charge has enough age slack for the
[trail and triangle estimates](walking-lake-erosion.md#two-histories-suffice).
Each such charge seeds all three directions at its site. At every move
the retained departure seeds its old site as well. On the resulting
west/south staircase each interior site gets a northeast retention vote
from its successor. Coupling retains the other two fields there.
The copies at columns 0 and 1 fill any gap stretched by drift.
Old fields from loading may remain. They do not invalidate a forced move.

Here is a finite version of the [stack argument](walking-lake-balance.md)
specialized to $P=g=3$. Put $U=w+1$ and choose $T\ge 50000U$.
This number is for bounding inequalities only. Follow two end survivors
backwards over this interval. They are disjoint paths. Put the divider
at $0\mid1$. Vertical charge span remains at most $w$, since the minimum
over charges and north-going fields cannot decrease and the highest
charge cannot go higher. This statement is about the charges, even when
other fields have spread beyond the interval. Each trajectory has at
most $w$ vertical moves.

For an input box containing column 1, both positions at interval start
satisfy

$$
|x|\le r=T/6+2U.
$$

Indeed the minimum over charges and east-going fields moves left by at
most one per drift, and the maximum charge moves right by at most one.
The elapsed time since the earliest upper input is at most
$T/2-6+w$. Use the same bounds over all levels, since messages are
discarded on promotion and the charge sees each drift once.

**Same half.** Suppose neither path crosses the divider. If both stay
on one half, let $X$ be their initial separation in columns, $M'$ their
combined voluntary moves and $V'$ the vertical moves. The one-plane
estimate gives

$$
J\le X+256U+\tfrac{10}{11}M'+1024V'.
$$

The proof of (1) only uses the vertical range of the two trajectories
for its height parameter, so $w$ suffices here even if unrelated
messages have spread farther. It permits arbitrary other votes.
On the right the two starting columns sum to at most
$2r-X$, so $M'\le 2r-X+2\lceil J/3\rceil+2w$. On the left, subtract
the common drift and use the translating lower envelope. The budget
there is at most $2r-X+2w$. With $X\le r$ and $V'\le2w$, either bound
implies $J\le(61/66)T+2320U$, a contradiction. If the initial box is
wholly at $x\le0$ or $x\ge2$, use the translating frame of that
half from the beginning. During loading different input times add
at most $\lceil w/3\rceil$ relative motion. The relevant envelope
then bounds $X\le2U$ and $M'\le6U$, giving the same contradiction.
On the right the exclusion of column 1 in this last case matters
because central copies can stay behind there.

**Opposite halves.** Take $m=T/4+8U$ sends. The left charge's initial
root projects left by at most $\lceil m/3\rceil$. Its NE and SE
triangles reach columns 0 and 1 on every possible charge row since
$m\ge r+1+\lceil m/3\rceil+w$. Their covered intervals remain filled
back to column 0 and now gain one column per send plus every right
drift. The target can gain only the drift. Within another $m$ sends,
since $m\ge r+\lceil m/3\rceil+1$, its west neighbor stays covered.
The remaining $3(J-2m)$ substeps force moves, yet the right charge
can make at most $r+\lceil J/3\rceil+w$ without crossing. This too
is impossible.

Consequently any pair surviving a protected interval must include a
right-to-left crossing. A trajectory can cross that way only once and
cannot cross back. Follow a putative pair at the end of the **third**
consecutive such interval backwards through all three. Three required
crossings exceed the two available. At this instant total parity is
still even and all charges would be on that plane, so none remain.
The last messages expire by $b+\Delta_i+T_i$ for this third plane.
The first eligible timer is less than $150000U$. Two more factors of
three and the preceding geometric sum still cost $O(U)$. In particular
this proves a bound on the highest occupied plane, even for arbitrarily
staggered arrivals and all drift phases.

### Static boundaries

Choose a constant $K$ bounding the time, cumulative timer and spatial
reach just used, including the fine stage and local stencils, in units
of $U$. If the source box is farther than $KU$ from every longitudinal
edge or seam, the previous calculation cannot reach one. Otherwise
take the one such edge within range and choose $d$ sufficiently large
relative to $U$ that its neighborhood excludes the nearest divider and
other longitudinal edges. At $b+F$ all relevant ancestral activity lies
within an integer $R=O(KU)$ columns of this edge. Earlier drift, loading,
and the bounded fine spread are included.

Drift now points **towards** the edge. In coordinates with the edge
at zero, the lower bound of charges and east-going messages on the
left, capped at zero, advances by one on each drift. A west move needs
a signal west of it. The upper bound of charges on the right, floored
at zero, contracts at least as fast. This [squeeze](walking-lake-erosion.md#a-condensing-seam)
holds simultaneously on all planes through promotions. After $3R$
comparisons all survivors lie on the seam, or have paid the one
accessible absorbing lip. This includes the one-sided case. For a
closed seam use separate patches.

Choose the first plane with $\Delta_i-F\ge3R+w$ and $T_i>3w+3$.
At an absorbing lip, even the earliest possible entry is late enough
for absorption. On a static joined seam at $b+\Delta_i$ every survivor
is on this plane at column zero. If two remain through $2w+1$ more ticks,
follow their paths back to that instant. They are vertically ordered,
since steps are at most one per substep and they cannot coincide.
After $w$ sends the lower root's NE field covers the upper charge's
south neighbor and continues to do so. It would have to descend past
the lower envelope or collide. There is no west step available.
Even parity forces extinction before promotion. At an absorbing lip
all exits have the same label, so parity alone determines the sum
of exits. In either case the required sum of timers is $O(U)$.

### A switching boundary

The contact interval in hardware is $[J_0,S)$. On a plane of delay
$\Delta$ and timer $T$, the condensing seam and the transverse links
respectively exist on

$$
[J_0+2\Delta,S+\Delta),\qquad [J_0+\Delta,S+\Delta+T).
$$

At an opposite-basis preparation $P_0$ the patch is absorbing before
$P_0+2\Delta$. At an opposite-basis destructive read $E_0$ it absorbs
at and after $E_0+\Delta$. These are the actual [wall and link
tests](../php/walk_lake_overlap.py). Closing walls remove existing
charges and new arrivals before drift or expiry.

Here is how to choose the neighborhoods without circular reasoning.

* First fix the interior bound, then the spatial cutoff for being
  near a longitudinal lip, then the static boundary bound. Let $K_0U$
  dominate all these static durations and cumulative timers, including
  initial loading and final message expiry.
* If there is no change of physical geometry within $4K_0U$ of the
  source time interval, all copies used by the static proof see fixed
  geometry. Even the largest relevant delay or grace is at most
  $2K_0U$. For such a group first use the static proof.
* Otherwise include the nearby switch time in $[a,b]$ and increase
  $w$ to cover the new interval. The new $w+1$ is still $O(s)$.
  Apply the interior spatial cutoff again at this new width. In a
  near-lip case take $R$ large enough to cover the longitudinal spread
  up to $b+F$. All the timers chosen below are still $O(s)$.
* Finally choose $\epsilon$ sufficiently small. Every enlarged region,
  including its doubled delays, is then much shorter than a slot and
  much narrower than the distance from a longitudinal lip to a divider.
  More explicitly we may demand all such radii be less than $d/100$,
  counting dilation from the physical coordinates. The
  [calendar](walking-lake-patient.md#what-moves-and-when) separates
  distinct switch times by at least $3T_{\rm last}+4$ with
  $T_{\rm last}\ge6d$. The required timers exist strictly below the
  top of the finite stack. This argument requires only sufficiently
  large $d$ and a sufficiently small fixed fraction of it for $s$.

At a given switch consider components of the **union of the before
and after patch connections** in this time neighborhood, retaining
patch lifetime IDs. The components are single patches or disjoint
pairs. Two simultaneous operations can have corners within a few
lattice sites of one another. They still have no common gate,
comparison or decoder link. Partition the group's faults among
these components and analyze each sector separately. A measurement
or data fault at a terminal layer belongs to the rectangle that
generated it. The parity identity of section 1 applies on each such
component. XOR the results at the end. In particular we never assume
a single boundary label on a Euclidean ball containing multiple
disconnected corners.

**Transverse join or split.** In this sector the horizontal dividers
align in the two-patch chart. The change only adds or removes vertical
links. It never moves a charge, changes the monotone envelopes, or
pays a sign on its own. Since $a\le S$ and $b\ge J_0$, the interval

$$
[b+\Delta,\ a+\Delta+T-2]
$$

is wholly inside the connected interval on that plane. This covers
the protected interval used for each pair estimate, including its
starting sites. Earlier disconnected motion is harmless. Use parity
on the **union**, even if each half is odd. This step includes groups
wholly after the physical split whose older geometry is still active
on some planes. Near an outer absorbing edge the two halves share
the same lip label, and the one-sided squeeze is unaffected by changing
vertical links. This covers the endpoints of the transverse seam.

**Condensing join.** Away from the seam, use the ordinary interior
or outer-lip bound. Near the seam choose a stored plane with

$$
\Delta-F\ge 3R+w,\qquad \Delta>w.
$$

The earliest entry is at least $a+\Delta\ge b+F+3R$. The squeeze
has completed by then. The latest entry is at most $b+\Delta<
J_0+2\Delta$, before that plane opens the seam. Thus every remaining
charge immediately meets the old lip. Any prior boundary exit in
this neighborhood has the same old label. The facing lips agree.
The squeeze allows openings on earlier planes and does not require
that a joined seam stay closed.

**Condensing split.** Away from the seam apply the ordinary interior
or outer-lip bound. Near the seam choose a stored plane as above
with $T>2w+2$.
The physical hold $S-J_0>\Delta+w$ ensures that on each relevant
plane the join precedes the first possible entry. Only the new lip
can absorb. Entries on the chosen plane are squeezed onto the seam.
Those arriving before $S+\Delta$ cannot expire before it, since
$a+\Delta+T>S+\Delta$. The wall catches them at the split and catches
later arrivals on entry. The same analysis holds in a clipped chart
at either end of the seam.

**Preparation and retirement.** In the opposite sector choose a plane
with $\Delta>w$ and $T>2w+2$. At preparation all entries on it arrive
before $P_0+2\Delta$. At retirement they are caught no later than
$\max(b,E_0)+\Delta$, before the earliest expiry. The spatial lip
and the temporal wall agree at their intersections because both lips
have the temporal label. In the measured or prepared sector there is
no missing temporal comparison. The ordinary memory argument applies
on the old or new patch, continuing in the retired lifetime when
necessary. Reuse is later than the entire protected interval. The ideal
port probes likewise provide comparisons and require no extra wall.
There are no new detector inputs after the last probe.

In every case in this list, if a boundary can be used, all real exits
and virtual endpoints of the component in that sector have one common
label. If no boundary can be used, the input parity is even by section 1.
The decoder preserves parity through motion, collision and promotion
except for the counted exits. Consequently the total label paid is
exactly $R_f$ summed over the group. With the entry taps restored, all
ten physical bits are correct. The last messages vanish by the end of
the last used timer because they do not promote. This proves the target
lemma. The proof never needs to assume that an arbitrary single charge
escapes the divider. Such a charge can indeed be pinned. In an interior
box an unpaired survivor violates parity, and in a boundary box the
local geometry for the argument cannot also contain a divider unless
the temporal wall covers the patch.

## 3. From isolated groups to continuing noise

### Deletion in an arbitrary background

Fix a group of diameter at most $s$ in the protected range. The last
level needed by its isolated proof has cumulative time through expiry
at most $As$. The same lower levels in **any** run have a support bound
through these timers. Every nonempty site traces back to a real hit
by the age rule. A charge travels at most three steps and one drift
per tick on an upper plane. A message travels at most one send and one
drift. Promotion is at the same site. Include a constant allowance per
level for substeps on an entry tick, the two bounded fine neighborhoods
used for readiness and motion, and the radius of the physical fault
map. There are at most $As$ levels below the cut. Thus there is a fixed
$D$ such that every occupied site **and every local read or write that
could couple it to another occupied site** is within spacetime radius
$Ds$ of some physical fault, through that cut. Use the bound on both
sides of each local computation. This argument bounds occupied support,
even if a long sequence of votes helped determine which bit is present.

Suppose all remaining faults are farther than $Bs$ from the group, with
$B>2D+2$ fixed. Compare the combined run to the two runs made separately
from empty initial fields at their actual clock phases. Up to a first
interaction, the two histories coexist unchanged. A first interaction
below the cut would require sites from the two histories to enter the
same local computation, contradicting the two support bounds. This
includes cancellations of raw hits and collisions with arrivals. The
group's isolated run has **no promotion** through the cut. Higher
planes consequently get exactly the remaining run's inputs. There is
no downward feedback and neither the XOR registers nor the rejection
latch controls any cell or changes this program.

Deleting the group therefore leaves the remaining run unchanged up to
the XOR of the group's correct sign. Both the final discrepancy and
the rejection status are unchanged. This is an identity between whole
histories, including any late interference among the remaining faults.
It does not require independent detector noise, empty intervening
rounds or an algorithm that discovers the groups online.

### Counting real faults

For completeness, apply the [spacetime counting argument](walking-threshold.md#counting-witnesses-without-independence)
to these deletions. Fix an integer $Q>4(B+1)+1$ and scales
$s_j=s_0 Q^j$ with $s_0\ge1$ fixed. At step $j$ connect remaining
faults within $Bs_j$. Delete whole components of diameter at most $s_j$.
Each deletion is legitimate by the preceding result. For the next
step reason about the **remaining physical fault set from the start**.
These proof scales can skip many actual timers.

Use $J$ steps, all scales with $s_j\le\epsilon d$. A failure implies
a surviving fault. For any $x$ surviving step $j$, its component had
diameter greater than $s_j$. Walk along a connecting path from $x$
to the first $y$ farther than $s_j/2$. Then

$$
s_j/2 < \operatorname{dist}(x,y) \le (B+1)s_j.
$$

Both $x$ and $y$ survived the previous steps. Recursing on them produces
two subtrees of radius at most $(B+1)\sum_{i<j}s_i<s_j/4$, so their
leaves are disjoint. A final survivor therefore has $2^J$ **distinct**
physical fault witnesses. Location density in two space coordinates
and time is bounded, including the six layers and the two gate targets.
For a fixed root at most

$$
\prod_{j=0}^{J-1}
\left[V((B+1)s_0 Q^j)^3\right]^{2^{J-1-j}}
\le C_0^{2^J}
$$

trees are possible for fixed constants $V,C_0$. The inequality uses
convergence of $\sum (1+j)2^{-j}$. Apply the local stochastic bound
once per tree and take a union bound over roots. This gives

$$
\Pr[\text{failure}]\le M(C_0p)^{2^J},\qquad
2^J=\Theta(d^{\log_Q 2}).
$$

For example $p_*=(2C_0)^{-1}$ gives a distance-independent positive
constant in the exponent. The area is $O(d^2)$ and the fixed calendar
takes $O(d)$ rounds. This proves the claimed asymptotic estimate.

## What the argument buys us

The schedule can be slow without requiring an error-free waiting period.
All the additional rounds count towards $M$. We need growing depth
and separation, local upper dynamics, and a fixed linear lower bound
on the largest timer. None of the proof constants sets an operating
distance. In particular 17 is useful as a regression case because it
cleared the [translated four-fault tests](walking-lake-patient.md#what-actually-failed).
Smaller examples remain useful for architecture development when
we can tolerate their higher observed failure rates.

The lab-frame sign check is separate from the [finite comparison of the
translated Stim implementation](walk-lake-repeat-audit.json). Neither
test is a machine-checked proof. To reproduce the supporting checks in
the walking Python environment, run

```sh
python -m php.walk_lake_certificate
python -m tests.check_walk_lake_proof
python -m unittest tests.test_walk_surgery_locality tests.test_walk_tile
```
