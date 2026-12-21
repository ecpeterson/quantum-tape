# A constraint on the hierarchy clocks

The [follow-up calculation](walking-lake-balance.md) gives the exact
critical growth factor and a many-charge argument on timed planes.

[Motion rules](walking-lake-motion.md) · [Experiment and timing bounds](../php/walk_lake_drift.py) · [Circuit witnesses and trajectories](walk-lake-drift.json)

The guarded decoder has a **four-fault memory failure that persists
with distance**. The obstruction also survives a natural attempt to
grow the hierarchy. This is different from translating the earlier
`shifted_526` example. Here the placement follows the divider between
the two halves of the patch.

## The circuit

On the full distance-13 NARROW walk take the Z sheet of F2 at comparison
10. Its compressed row 3 contains this path. The four marked edges
are independently realizable gate faults.

```text
column          4       5       6    |   7       8       9
detector       8787---8800---8813    | 8826---8839---8852
after XOR        *              *    |   *              *
one tick later   *                   |                  *
```

The middle two charges meet at 11. The outer two are five columns
apart and the guarded rule reaches four. They promote at 17. Both
upper drift phases return mask **18** for truth **0**, with no rejection
or unfinished work. All 14 nonempty proper subsets pass in both phases.
Adding the missing middle fault gives exactly the two outer detections
already at 10. The [replay](walk-lake-drift.json) contains intact Stim
faults and distinct channel positions for each case.

There is a way to realize this for any odd $d\ge7$ in a **walking memory**
with no surgery. Put $k=\lfloor d/2\rfloor$ and choose compressed row
$r=\lfloor d/4\rfloor$. In the doubled coordinates of
[the circuit](../php/walk_circuit.py), remove the translation
$(t,t\bmod 2)$ of the moving patch. Z check $u$ on this row is at

$$
(2u,\;4r+2(u\bmod 2)).
$$

The data qubit $(2u+1,4r+1)$ touches precisely Z checks $u,u+1$.
Apply an X idle error there in the reset layer for each
$u\in\{k-2,k-1,k+1,k+2\}$. These are four different data sites. The X
operators commute with the X checks and miss the left-column logical Z.
Each toggles the two incident incoming Z checks. Subsequent checks
compare against the newly established signs, leaving no later hits
in an otherwise ideal run. Equivalently this follows from the
contraction and expansion flows used by `walking_memory`. XOR cancels
columns $k-1,k+2$. Relative to $k$, the four hits are
$-2,0,1,3$ and the surviving pair is $-2,3$.

`idle_witness` inserts only those four idle channels, checks the individual
Paulis, syndromes and observable in Stim, and sends the resulting hits to
the full two-dimensional memory decoder with noiseless cleanout. It uses
a Z preparation and Z read, so the Z decoder stays open. Time zero in
the trajectories is the hit row. The two simulation bits count exits
at left and right separately. The left one is the logical correction.
All 32 combinations of distances 7, 9, 11, 13, 17, 21, 33 and 49,
walking rounds 1 and 2, and the two drift phases gave opposite exits.
The last charges disappeared at $d+1$ or $d+2$ ticks from the strike.
These are memory tests. Only the separate NARROW cases establish
behavior in the presence of its later surgeries.

## The obstruction

Use the current full-resolution [message update](../php/walk_lake_route.py).
One tick has one ordinary send and two extra movement and erosion
substeps. The drift runs before motion every second tick, including
on the expiry tick. New arrivals enter after drift. Expiry precedes
attraction and only charges promote. Timed levels copy their two
central message columns on drift. The untimed top moves them without
copies. There are no further inputs.

**Row reduction.** The two east-going fields start from the same
sources. One can only send vertically up, the other only down. Neither
has a vertical predecessor on the source row. On this row their votes
are therefore identical west votes, including the coupling term. The
two fields that could make a charge step down never send to the row
below. Inductively the charges stay on their row. This also explains
why a one-row simulation is exact for these trajectories, though it
omits off-row message tails.

**Before contact.** Enter a timed slice at tick zero with charges at
$-a,1+a$ and empty incoming message fields. The left charge has no
message to its west. For the right charge to move, a signal from the
left must reach its west neighbor. Until then, after $j$ ticks both
charges have drifted outward by
$D_j=\lfloor(j+\delta)/2\rfloor$ with $\delta\in\{0,1\}$.

Even if signals never erode, the first arrival at column 0 takes at
least $2a-1$ ticks. Every drift on the negative half cancels that tick's
east step. At that first arrival $\tau$, the right charge's west neighbor
is at $a+D_\tau$. Eastward progress relative to it is at most one column
per tick, even after crossing the divider. Thus first attraction is no
earlier than

$$
\tau+a+D_\tau\ \ge\ 4a-2.
$$

Extra substeps can move a charge but cannot advance the signal front
before contact. A timeout $T\le4a-2$ **promotes before attraction**.
For even $T$ the next slice starts at $a'=a+T/2$ in either phase, with
fresh message fields. If $T'\le3T$,

$$
4a'-2=(4a-2)+2T\ \ge\ 3T\ \ge\ T'.
$$

Our pair starts at $a=2,T=6$, exactly at the obstruction. No number
of such timed levels lets it meet. If a physical lip intervenes first,
both charges exit on the same tick at opposite ends.

**The untimed top.** After at least one such promotion, the right
charge is at $R\ge6$. Write $L$ for the left one and $E$ for the
east field support on their row. At the end of a drift tick
$E\subseteq[L,0]\cup[R,\infty)$. At the end of a nondrift tick the
left interval can extend to 1. Both claims include initialization by
the two charges. On a drift without copies, the left interval moves
to at most $-1$ with a possible isolated bit at 2 from the old 1.
Columns 0 and 1 are empty just after drift. The send from $-1$ can
restore 0. The orphan at 2 can send to 3 but loses its own west vote.
The first extra substep then erases 3. At no substep is there a signal
at the current $L-1$ or $R-1$. A nondrift tick has just one east send,
closing the induction. Clipping at the far lips cannot add support.
The two charges exit oppositely. Continued cleanout cannot change
their sign.

**Consequence.** For this memory and policy, a distance-dependent
noise distribution that applies these four faults with probability
$p^4$ and otherwise does nothing is local stochastic with parameter
$p$. Any specified subset of $j\le4$ such faults has probability
$p^4\le p^j$, and every other nonempty fault set has probability zero.
So there is no vanishing uniform logical-failure bound for this clock
family under that noise hypothesis. This argument does not give a
distance-independent lower bound under i.i.d. noise.

Widening a fixed stencil merely changes the size of an analogous
example if it leaves an isolated charge stationary. Choose a fixed
odd separation larger than its entire interaction reach over the fine
lifetime and at least five. Fill *every* intervening zigzag edge with
one X idle. Only the outer hits remain. The same proof starts with
larger $a$. This extension assumes the same promotion timing and
unmodified upper dynamics.

## A constructive clock bound for this family

The obstruction depends on the clocks. With timed central copies,
period two and enough room, even a factor of **four** in the timer
sequence suffices for every fixed centered pair. This assertion is
only for an isolated row pair, with empty fields at entry and no
subsequent input.

To account for progress across promotions let $-a$ be the left position
and $b\le 1+a$ an upper bound on the right position. Unless there has
been a collision, each east channel contains a contiguous interval from
the left charge to its signal front. To see this, drift preserves the
interval by copying columns 0 and 1 at the cut. One send extends the
front and gives every interior position a west vote, which preserves
the interval through both extra substeps. The left charge refreshes
the start. Restrict this argument to ticks through $T-2$, before the
extra substeps can erase messages on age alone.

The front reaches 0 by $2a$ and 1 by $2a+1$ unless it has already
reached the right charge. At that time the right charge is at most
$b+a+1$. Once on the positive side, the front closes the remaining gap
at least one column per tick. It suffices to budget

$$
h=3a+\max(b,0)+2
$$

ticks to contact. Once connected, the entire intervening interval
survives drift, so the right charge takes three steps left per
subsequent full tick until collision. If the pair survives an even
timeout, the next positions obey

$$
a'=a+T/2,\qquad b'=b+T/2-3\max(0,T-2-h)
$$

where $b'$ is still an upper bound. A nonpositive $a'+b'$ rules out
survival. This is [`pair_budget`](../php/walk_lake_drift.py). A simpler
single-slice condition for $b=1+a$ is $T\ge7a+6$. Contact occurs by
$4a+2$, when the gap is at most $6a+3$. In $m$ more ticks it is at
most $6a+3+2\lceil m/2\rceil-3m$, nonpositive at $m=3a+2$.

For $T_i=6\cdot4^i$, a surviving left endpoint has
$a_i=a_0+4^i-1$. For sufficiently large $i$ the recurrence gives
$b_{i+1}\le13a_i+16-5T_i/2<0$. On the following slice
$a'+b'\le10a+12-2T<0$ since $T/a$ tends to six. Each fixed initial
pair thus needs only finitely many timed levels and a finite buffer
to the lips. For $a_0=2$, the bound gives $b_3\le-3$ and guarantees
collision by the fourth timed level at $d\ge517$. This is a conservative
sufficient size. The direct simulation already succeeds at 257.

| Growth | Timed slices before the untimed top | Phase 0 | Phase 1 |
|---:|---|---:|---:|
| 2 | 6, 12, 24, 48 | Opposite exits at 251 | Opposite exits at 252 |
| 3 | 6, 18, 54, 162 | Opposite exits at 251 | Opposite exits at 252 |
| 4 | 6, 24, 96, 384 | Meet at 133 | Meet at 113 |
| 5 | 6, 30, 150, 750 | Meet at 53 | Meet at 40 |
| 6 | 6, 36, 216, 1296 | Meet at 40 | Meet at 36 |

Here the clock starts on entry to the first message layer in a d = 257
memory. For growth four and phase zero the pair enters the successive
slices at $(-2,3),(-5,6),(-17,11),(-65,-59)$. Partial progress matters.
The table reports loss of the last charge, independently of message
drainage. The [tests](../tests/test_walk_lake_drift.py) compare full
and reduced trajectories and check the clock inequalities.

## What this constrains in a larger design

The memory argument of Selub, Bhardwaj and Lake
[§6.5](https://arxiv.org/html/2609.11457v2#S6.SS5) chooses clocks for
linear erosion and budgets the accumulated residence on earlier slices.
Its theorem does not prescribe period two with doubling, or the top
policy here. Our obstruction concerns those implementation choices.

For example, suppose an upper proof supplies an arrival and settling
bound $c_0 w_j + c_1\sum_{i<j}T_i$ for an isolated cluster of width
$w_j$, including the spread accumulated below it and during loading.
A clock design must make this less than $T_j$. For
$w_j=w_0 n^j$ and $T_j=A w_j$, it suffices to take
$n>1+c_1$ and $A>c_0/(1-c_1/(n-1))$. Rounding and a finite base delay
can be included in $c_0$. This is a design inequality, **conditional on**
the width bound. The row calculation illustrates why $c_1$ cannot
simply be discarded.

A many-charge bound must include unequal arrival times, stale signals,
arbitrary rows and both kinds of boundaries. Enlarging the timeouts
also changes delayed surgery clocks. In the current schedule a
condensing join would be overtaken by the split if the sum of the
lower timers reached 18. The large-timer rows above are deliberately
memory experiments. They are not a drop-in 18-round NARROW solution.

```sh
mkdir -p build
python -m php.walk_lake_drift > build/walk-lake-drift.json
```
