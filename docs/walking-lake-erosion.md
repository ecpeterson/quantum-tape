# Linear clearance on one timed message plane

[Clock criterion for a stack](walking-lake-balance.md) · [Cell rule](../php/walk_lake_route.py) · [Checks and bound](../php/walk_lake_erosion.py) · [Results](walk-lake-erosion.json)

An isolated group can have arbitrarily many detection events, and they
can arrive in any order. After the last arrival, the time to **at most
one charge** is linear in the span of the state, provided the timer
has enough slack. An even group disappears, including its messages.
The constants below are proof budgets. The useful part for choosing
clocks is the **rate** in (1), even on a plane where charges promote
before they can finish.

## Which machine

Use one unwrapped X or Z memory chart, with the divider $0\mid1$.
Every $P\ge2$ comparisons, drift all sites with $x\le0$ one step left
and all others one step right. Also keep copies of the **messages** at
0 and 1. Allow no absorbing edge, other operation or outside influence
in the reachable region. Insulated top and bottom edges are fine.
Use full-resolution timed upper levels, with no range cap.

One comparison runs drift if due, an ordinary update and two extra
updates. Charges move west on a vote from NE or SE immediately west,
south on a vote from NE or NW immediately south, and stay otherwise.
Either priority suffices on ties. The arrivals participate in the XOR
at the ordinary destination. At a collision an odd number leaves one
charge of minimum age. Ages increase once per comparison. At age $T$
a charge leaves the level before movement. Each message field sends
one step in its two named directions on the ordinary update only.
A stationary bit needs a predecessor in the field or, for the two
secondary fields, a successful NE retention vote at that same site.
The coupling cannot create an absent secondary bit.

The one change here is `retain_departures=True` in
[the schedule](../php/walk_lake_overlap.py). Seed all three messages at
both the old cell and the new occupied cell on **each** update, keeping
the age. This adds a local source to the two extra updates on internal
upper levels. There is no new state, search, global decision or change
to a fine move. The flag defaults off. The special final level is
unchanged. The mathematical stack below uses this rule on *every*
timed message level.

This is motivated by the persistence and directed growth arguments of
Selub, Bhardwaj and Lake [§5.2](https://arxiv.org/html/2609.11457v2#S5.SS2).
We allow two extra moves while the signals do not spread. A proof
assuming a send on every move cannot simply be reused. For example,
load $(0,0),(-4,1)$ far from a divider in a translating frame. After
the first extra update at tick 4 the charges are at $(-1,0),(-4,0)$.
At the origin the old rule leaves (NE, SE, NW) equal to $(0,1,0)$.
The new rule leaves $(1,1,1)$. This is a counterexample to the trail
invariant of the argument below. It leaves open whether the old rule
also clears in linear time.

## Two histories suffice

Begin immediately after the last loading comparison. Write $B$ for
horizontal plus vertical span of an enclosing rectangle of **all**
fields, $H$ for its vertical span. Use a time interval where the
maximum initial charge age plus elapsed comparisons is at most $T-2$.
This slack covers the extra message checks, which test age plus one
even on a pass with no increment. Every charge initially seeds all
fields at its own age or younger. Other old messages may expire freely.

Suppose two charges remain at the end. Follow each backward, choosing
a youngest predecessor at every odd collision. The histories are
disjoint because there is no branching. A projection of an earlier
site means applying only the subsequent drifts to that site.

* Every projected site of either history connects to its present charge
  by a west/south staircase occupied in all three fields. At a move the
  old site is seeded. At the next update every interior site has an NE
  retention vote from its successor, sustaining all three fields. Drift
  stretches the edge across the divider to a chain through $-1,0,1,2$.
  The two copies fill the gap. This induction also preserves age slack.
* From each projected site the three corresponding closed quadrant
  triangles of Manhattan radius $r$ are occupied, where $r$ counts
  ordinary sends since that site. The staircase sustains the root.
  Each other point has a predecessor in its triangle. A send extends
  the triangle by one. Drift stretches horizontal rows without leaving
  holes and preserves the claimed minimum radius. An extra update
  cannot erode the interior. Clip at insulated vertical limits.
* Thus if a projected ancestor $z$ is **not** coordinatewise at least
  $q$, and $\|z-q\|_1\le r+1$, a charge at $q$ must move. If $z$ is
  farther west use the west neighbor and NE or SE. Otherwise use the
  south neighbor and NW. Other signals may change its choice of step.

The minimum $x$ over charges, NE and SE can fall by at most one per
drift. The maximum charge $x$ can rise by at most one per drift.
The minimum $y$ over charges, NE and NW cannot fall. Maximum charge
$y$ cannot rise. These are the relevant bounds even when other
messages spread further. If initially entirely at $x\ge2$, the lower
horizontal bound translates right with drift since east-going fields
cannot cross it westward. An entirely left group stays left. Otherwise
the initial box contains the divider or touches column 1.

## Two histories on the same half

Over $J$ full comparisons on one half remove the common drift. Both
coordinates of both trajectories are now nonincreasing. Let $X_0$
be their initial horizontal separation, $M$ their combined number of
moves, and $V\le2H$ their combined vertical moves. We claim

$$
J\ \le\ X_0+256(H+1)+\frac{10}{11}M+1024V. \tag{1}
$$

The coefficient of $X_0$ matters when the histories begin a new level
already far apart. The coefficient of $M$ leaves room for an outward
drift every other comparison.

Scan the remaining prefix backward in substeps. A suffix of length
$n$ includes the tested endpoint. Position $n$ is just **before**
the first update in that suffix, after any drift. At least
$\lfloor(n-k)/3\rfloor$ sends precede position $k$ from position $n$.
Write $M(n),V(n)$ for counts in that suffix.

1. Remove a moving endpoint at cost $1/3\le10M(1)/11$. For an idle
   endpoint let $X,Y$ be absolute coordinate differences there and
   $D=X+Y>0$. If some available $n\le96D$ has
   $M(n)\ge1.1 n/3$, remove it and pay $n/3$ from $10M(n)/11$.
   In what follows all these suffixes are lighter.
2. If fewer than $96D$ steps remain, put $j$ equal to their count
   divided by three. We can stop and pay $j\le X_0+256(H+1)$ once.
   Indeed, otherwise $D>j/32>8(H+1)$, so $X>7H+8$. Trace the
   western history back toward the eastern endpoint's fixed column.
   If still west of it at the start, the horizontal gap there is at
   most $X_0$ since the eastern history never moved east. With vertical
   gap at most $H$ the available sends force the endpoint to move.
   If it reaches that column, it was one column short at some position
   $n\ge X$. There are at least $\lfloor(X-1)/3\rfloor\ge H$ sends
   from there to the endpoint, again forcing motion.
3. Otherwise a full $96D$ steps are available. If $V(96D)\ge D/32$,
   remove them at cost $32D\le1024V(96D)$. In the remaining case
   $Y\ge D/16$. To see this, if $Y<D/16$ the western ancestor
   $96D$ steps back must reach the eastern column, since if still
   west its distance is at most $D+V(96D)<32D$. With a one-column
   gap the available $\lfloor(X-1)/3\rfloor$ sends cover the integer
   vertical gap at most $Y+V(96D)<3D/32$, since $X>15D/16$.
   Both alternatives contradict idleness.
4. Let $p$ be the lower endpoint, $q$ the upper. Every $p$ ancestor
   in the block stays strictly below $q$ because $V(96D)<D/32$.
   At positions $96D$ and $24D$ its distance to the fixed $q$ must
   be at least $32D+1$ and $8D+1$ respectively. Otherwise $q$ moves.
   Going backward reduces the vertical gap, so $p$ made at least
   $31D+1$ and $7D+1$ horizontal moves respectively. Lightness
   leaves $q$ at most $4.2D$ moves in $96D$ steps. For every
   $24D<k\le36D$, $p(k)$ is east of $q(96D)$ by at least
   $7D-D-4.2D>0$. Their distance is at most
   $D+13.2D+4.2D=18.4D$, and at least $20D$ sends intervene.
   Thus $p$ moves on all $12D$ such steps. Together with its last
   $24D$ steps, this contradicts $M(36D)<13.2D$.

All payments are disjoint. This proves (1) independently of the
number of other charges and of the detailed tie rule.

## One long timer

Each selected trajectory can change from right to left at most once.
The phases are both right, mixed, both left, possibly skipping some.
Charge a whole comparison for each crossing. Restart the estimate
with $B'=B+2\lceil t/P\rceil$ after $t$ elapsed comparisons, using
only the relevant bounds above. Write $W=B'$ at a phase start.

* On the left $M\le2W$ because the lower bound drifts left at the
  same rate. Equation (1) gives at most $2400(W+1)$ comparisons.
* On the right $M\le2W+2\lceil J/P\rceil$, using column 1 as the
  limit, or the translated minimum for a distant group. Substitution
  in (1) gives $J\le26000(W+1)$.
* In a mixed phase start from the left history at $(x_0,y_0)$.
  After $m=4(W+1)$ sends its projected triangles cover column 1 on
  every possible charge row, since
  $1-x_0+\lceil m/P\rceil+|y-y_0|\le 1+W+\lceil m/P\rceil\le m$.
  These intervals persist by west votes and the triangle behind
  them. Their right ends now advance with each drift **and** send.
  By $8(W+1)$ comparisons the right charge must move every substep,
  since its west neighbor stays covered. In $12(W+1)$ comparisons
  this would exceed its total budget $W+\lceil12(W+1)/P\rceil$.

The [bound calculator](../php/walk_lake_erosion.py) includes a final
comparison to contradict survival. Its constants deliberately compose
very loose phase bounds. A state produced by inputs over a window of
width $w$ in an initially empty plane has span at most its original
box span plus $4(w+1)+2\lceil(w+1)/P\rceil$ by finite propagation.
Loading does not require aligned arrivals.

## The last message

With no charge or future arrival, give field $(d_x,d_y)$ rank
$d_x x+d_y y$. In an uncoupled field the ordinary update raises the
minimum by at least one and the maximum by at most one. Each extra
update raises the minimum by at least one without raising the maximum.
Drift can add two to the span. Thus each two comparisons decrease
span by at least two. With initial span bounded by $B$, NE disappears
in $N=2(\lfloor B/2\rfloor+1)$ comparisons. During those comparisons
the other fields can grow to span at most $B+2N$, including coupling.
They then vanish in at most $3N$ more. At the last charge disappearance
use the enlarged box span $B+4t+2\lceil t/P\rceil$. Expiry only helps.

This argument tolerates erasures and deleted links that preserve a
single unwrapped chart. A directed cycle can defeat it.
[Source-free tests](walk-lake-tail.json) cover 4,160 boxes and a wrap
control. The [trajectory checks](walk-lake-erosion.json) exercise
1,062,882 forced paths and 4,829,184 initial field and arrival trials.
The former force all stay/west/south choices for nine substeps to test
persistence independently of attraction. Small occupancy patterns are
exhaustive, ages sampled. For $P=2,3,4$ the largest times to at most
one charge were 11, 8, 6 comparisons from the last input. Even lanes
lost all signals within 68, 46, 38 respectively. These are bounded
diagnostics for the proof, not estimates of a logical error rate.

## A condensing seam

In a neighborhood of a single seam use $x=0$ for the seam, with
drift **toward** it from both sides, and no patch divider in range.
Suppose charges and relevant messages at the last input lie in
$[-R,R]$ and a vertical interval of span $H$. At each drift the lower
bound of charges and east-going fields moves toward zero until it
reaches zero. The upper bound on charges contracts symmetrically or
faster. A westward step needs a signal west of the charge, so cannot
break the lower bound. Within $PR$ comparisons every survivor is on
the seam. If it is closed they have all been absorbed. At an ordinary
absorbing lip the same one-sided argument applies.

While joined, no survivor can leave column 0. With $2H$ further
comparisons of timer slack two distinct surviving histories would
remain vertically ordered. After $H$ sends the lower one's initial
NE triangle covers the upper one's south neighbor and continues to do
so. In the next $H$ comparisons the upper would have to descend past
the bottom of the interval or collide. Thus at most one can promote.
A split erases the seam and pays the new absorbing label. A promoted
odd residue can instead pay the old label if the parent seam has not
yet joined. The timing and label hypotheses matter.

The [seam tests](../php/walk_lake_squeeze.py) check the squeeze,
separate absorption labels, parity and the last message on
[317,440 lanes](walk-lake-squeeze.json), including old fields, joins
and splits. They also run the original rule as a control. This covers
an isolated chart. See the [stack discussion](walking-lake-balance.md)
for the transverse sector and the remaining surgery obligations.

