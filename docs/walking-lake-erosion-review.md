# Adversarial review of erosion and the last transverse link

[Single plane](walking-lake-erosion.md) · [Timed stack](walking-lake-threshold.md) · [Physical and symbolic tests](../tests/test_walk_lake_erosion_review.py)

**Result.** I found no distance-independent obstruction to the current
erosion argument. I did find one to shortening the time a plane remembers
a transverse connection after a split. Any fixed cap on that grace gives
a bounded number of circuit faults that flips a protected NARROW output at
arbitrarily large distance. The current grace equals the plane's timer
and avoids this mechanism. A change to how upper layers transfer messages,
keep time or represent a seam should revisit this example.

## A physical string across a split

Run NARROW with empty initial fields. Its first horizontal ZZ contact
joins F0 to F1. Write $S$ for the physical split. X checks on the
two halves compare independently again at $S$. In the decoder their
transverse connection on a plane of delay $\Delta$ and timer $T$ remains
until $S+\Delta+T$, exclusive. For a negative control change only this
endpoint to $S+\Delta+\min(G,T)$, where $G$ is a fixed nonnegative
integer. All later operations, including the first F1 read and the
terminal probe, still execute.

Let $k=(d-1)/2$, $R=\max(3,G)$ and $p=(k-1)\bmod 2$. Take $d$
large enough that $k\ge R+3$. In half coordinates of the joined
rectangle use the two X checks

$$
 (d-2R-p,k-1),\qquad (d+1+2R+p,k+2).
$$

Connect them with $L=4R+1+2p$ steps, each a unit to the right and a
unit up or down. Alternate up and down for $L-3$ steps, then go up
three times. The parity of each check is odd. In the final layer
of the last joined extraction, for a step from $(x,y)$ to
$(x+1,y+\sigma)$ put Z on the occupied idle at doubled coordinates
$(2x+2,2y+\sigma-1)$. At $x=d$ this is a bridge MX report flip.
The final extraction here has displacement $(1,-1)$.

Each fault changes just the two indicated outgoing X comparisons. The
touched data qubit belongs to precisely those two X checks. A bridge
read flip enters the same two expansions. None touches the top logical
line. Thus every interior contribution cancels and the raw packet
discrepancy is zero. The [test](../tests/test_walk_lake_erosion_review.py)
checks each actual location and its full gate response before injecting
it. The only incoming events are at $S$. In local $(u,v)$ coordinates
they are

$$
 (k-1,k-R)\text{ on F0},\qquad (k+2,R)\text{ on F1}.
$$

Both are $R$ transverse steps from their seam-adjacent row. The
distance between their rows in the connected chart is $2R+1>5$, beyond
Fine's largest sensing radius. Fine leaves the pair fixed.

**Why a cap fails at every sufficiently large distance.** On entering
each message plane, both charges arrive at $S+\Delta$, after that
plane's drift. They bring no previous messages. Even the earliest
possible field cannot cross the seam in the available $G$ ticks.
Drift is longitudinal, each send advances at most one transverse
row, and the two extra motion passes send nothing. The same holds
inductively on every later plane.

To justify the induction, each charge therefore sees just its own
fields. Those giving west votes travel east, those giving south
votes travel north. Neither can appear behind the lone charge in
its drifting frame. The initial columns $k-1$ and $k+2$ are already
outside the two central copying columns. All east-going fields of the
right charge move right under drift. East-going fields of the left
one remain at or to its east, even when they reach the divider. No
north-going field can get below the row that seeded it. Thus neither
charge voluntarily moves. A promotion takes exactly one drift on a
drift tick. The charges reach their respective opposite lips in time
since each needs at most $k$ drifts and the largest timer is at least
$6d$. Both exits occur during the split guard.

The low lip pays a Z on F0 and the high lip pays zero. This flips
the transverse product sign. The packet bit is still present after
the entire route as mask 32. One can follow it directly since F0
survives untouched after that ZZ. The receiver reports no timeout.

For any fixed $0<p_{\rm phys}<1$, a local stochastic adversary may
insert this whole string with probability $p_{\rm phys}^L$ and
otherwise do nothing. The probability of any specified $j$ faults
is at most $p_{\rm phys}^j$. This rules out suppression with distance
for a fixed cap. A cap $G(d)=O(\log d)$ permits at best a polynomial
guarantee under this noise model. More generally $G(d)=o(d^\eta)$
cannot give the proposed polynomial-volume times $\exp(-c d^\eta)$
bound. This is a necessary condition for this particular modification.
It does not give a sufficient grace or rule out a different transfer
algorithm.

### Distinguishing experiments

All three drift phases were exercised for both string lengths at
$d=33$. The comparison uses the full live NARROW packet.

| $d$ | Number of faults | Grace cap | Unchanged stack | Capped stack |
|---:|---:|---:|---|---|
| 33 | 15 | 3 | all three correct | wrong Z on F0 in all three |
| 33 | 23 | 5 | all three correct | wrong Z on F0 in all three |

At $d=17$ the unchanged stack itself fails the 15-fault example at
phase zero. This is a finite-distance control. At $d=33$ the two
charges get more time to meet before reaching the lips. The negative
control removes their chance to meet on *every* level.

With zero grace a **single central bridge MX report flip** suffices to
show the problem. Its two hits are adjacent across the seam, straddling
the longitudinal divider. With ordinary grace they cancel on Fine.
With zero grace the left singleton exits low. The right singleton
is initially in the copying column. If its first message-plane expiry
coincides with drift it promotes one column farther out and exits high,
giving a wrong product. Otherwise the central copy keeps pulling it
back on every drift. The timers are multiples of three, so this
phase repeats and the receiver rejects. This control uses the live
contact alone at distances 7, 9 and 19 in all three phases.

## Rechecking the growing-stack argument

The vulnerable parts of the [proof](walking-lake-threshold.md#2-what-can-one-isolated-group-do)
are the persistence of a moving source, the cost of inactivity when
two sources are both moving, and the transition from one protected
interval to the next. The optional integer audit below checks the
inequalities for unbounded coordinates and spans. The correspondence
with motion is a mathematical argument.

### A drift cannot tear a protected triangle

Use $0\mid1$ for the longitudinal divider. Let $D$ shift columns
outward. The two central message copies give a predecessor for every
post-drift column,

$$
 P(x)=\begin{cases}x+1&x<0,\\ x&x=0,1,\\ x-1&x>1.\end{cases}
$$

Then $P(D(x))=x$ and $0\le P(x+1)-P(x)\le1$. For any directed quadrant
around a projected root, the predecessor of a point in its triangle is
on the required side of the previous root and no farther away. This
also covers an edge stretched from columns $0,1$ to $-1,2$.
On the [real update](../php/walk_lake_route.py), every departure along
a surviving history seeds its former cell, including on both extra
passes. Every nonterminal point of the staircase has a west or south
predecessor sustaining its NE field and thereby both secondary fields.
A younger competing seed can only increase the time available. At
an odd collision choose a youngest charge ancestor. All its required
seeds are at most as old as that ancestor's continuing clock. The last
comparison of the protected interval leaves age at most $T-2$, so the
extra tests of age plus one still succeed.

### A stationary endpoint cannot hide behind arbitrary earlier motion

In the translating frame of two histories on the same side, count
backward in substeps, including the tested idle endpoint as position 1.
From position $n$ at least $\lfloor(n-1)/3\rfloor$ sends intervene.
Add one for the neighbor queried by the charge. Thus an ancestor
strictly west or strictly south of an idle endpoint must be beyond
that Manhattan reach. Other votes can change which step is taken.
They cannot make a forced charge stay. Use $D=X+Y$ for the terminal
gap in this calculation.

The [backward deletion proof](walking-lake-erosion.md#two-histories-on-the-same-half)
uses this constraint three times.

* If little history remains and the initial separation allowance has
  been exceeded, the earlier western site is within reach. If it has
  passed the endpoint's column going backward, use the last one-column
  gap instead. There are at least $X$ available positions there.
* With $96D$ available positions and few vertical moves, the same
  alternative rules out a small vertical gap. For a large gap the
  lower charge remains strictly below the upper endpoint. Its ancestors
  at $96D$ and $24D$ must have moved far enough horizontally to miss
  the two reach tests.
* Denote those horizontal counts by $a,b$, the other charge's total
  moves over $96D$ by $q$, and both charges' moves over $36D$ by $m$.
  For $24D<k\le36D$ the lower ancestor is east of the other charge's
  ancestor at $96D$ by at least $b-X-q>0$. Their separation is at
  most $D+m+q$. The earlier signal forces a move at each such $k$.
  The required $b+12D$ moves exceed $m$.

Moving endpoints and heavy or vertically expensive suffixes have
disjoint payments. Thus the single-plane estimate can be applied with
the vertical span of the trajectories even if unrelated messages
extend well outside that span. The integer checks include the short
suffix case, the one-column alternative, both large-gap reach tests
and the payment inequalities.

### Why the same pair spans three protected intervals

For inputs in $[a,b]$ of temporal width at most $w$, the protected
interval starts just after tick $b+\Delta$ and lasts $J=T-w-2$
comparisons. Each history picked at the end of the third protected
interval has a backward continuation entering every preceding plane
at $\tau+\Delta_i$ for some input time $\tau$ in $[a,b]$. This
follows by selecting the youngest predecessor at each odd collision.
Following a charge that lost that collision instead could give a
spurious early departure. No path branches, so the two selected
histories stay disjoint. Their earliest possible promotion is
$a+\Delta_i+T_i$, strictly after that interval ends. Both therefore
span all three intervals, including in the presence of arrivals at
different times.

Each transverse switch near the group is included in $[a,b]$. The
actual link interval contains the **whole** protected interval,
including its initial sites. Disconnected motion before it respects
the same longitudinal and vertical envelopes. The same-side budget
and mixed-side first-contact estimates now force each of the three
intervals to contain a divider crossing by one of the two selected
histories. Both can cross only once, always from right to left.
Even parity then gives clearance. This last argument requires the
protected interval to fit inside the grace in the post-split case.
The physical counterexample above shows why a constant cap cannot be
dismissed as an adjustment to the proof constants.

The longitudinal seam uses a different argument. Its drift squeezes
toward the seam. After the squeeze, a plane with delay larger than
the whole input window still sees the **old** absorbing lip at a join.
At a split the delayed closure instead wins before expiry. At a
preparation and a read the analogous two inequalities apply to the
temporal wall. The symbolic checks cover these timing inequalities
and the two common-half budgets, as well as the mixed-half calculation.

## Reproduction and limits

~~~sh
python -m unittest tests.test_walk_lake_erosion_review
python -m tests.test_walk_lake_erosion_review --symbolic
~~~

The second command requires the `z3` executable. The final four groups cover the [one-pitch contact](walking-lake-short.md) and its [L1 split rule](walking-lake-seam-time.md). Each of 16 groups of
linear integer premises is checked for satisfiability and then checked
again with a negated conclusion. All gave satisfiable followed by
unsatisfiable. No maximum distance or trajectory length enters those
checks. They do not verify the entire cellular automaton or its mapping
to a circuit. They check implications used by the derivation. The
physical controls exercise the actual motions and signed output on
specific trajectories.
