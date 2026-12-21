# When do the messages catch up?

[Exact travel time and traces](../php/walk_lake_balance.py) · [One-level proof](walking-lake-erosion.md) · [Stack simulator](../php/walk_lake_stack.py) · [Four physical faults](walking-lake-drift.md)

The [full surgery experiment](walking-lake-patient.md) takes $P=g=3$,
grows the timed stack, and separates changes to the physical geometry.
The [threshold argument](walking-lake-threshold.md) specializes the
erosion estimate to these clocks and includes ongoing circuit noise.

**The critical growth factor is $(P+1)/(P-1)$.** Here $P$ is the
number of comparisons per outward drift, and $g$ multiplies successive
message timers. A useful dimensionless quantity is

$$
C=\frac{(g-1)(P-1)}{2}.
$$

It is the limiting ratio of the time provided to the time needed
for first contact if an isolated centered pair keeps separating freely.
At $C=1$ there is no uniform slack. Even the phase of the drift can
matter forever. We want $C>1$ to guarantee local clearance, with
enough levels for the size of the input.

| Drift period $P$ | Critical $g$ | Smallest strictly sufficient integer $g$ in this model |
|---:|---:|---:|
| 2 | 3 | 4 |
| 3 | 2 | 3 |
| 4 | 5/3 | 2 |
| 5 | 3/2 | 2 |

There is a second constraint at the physical boundary. In the
isolated condensing geometry, drift clears a strip of depth $R$
toward the absorbing seam within $PR$ ticks. Raising $P$ helps
communication across the divider and makes this guarantee slower.
Raising $g$ leaves drift alone but increases the delays needed before
a surgery can change geometry. There is no universal optimal point
along a line of constant $C$.

This comparison is directional. In either half a translating coordinate
system removes drift and messages travel in ordinary Manhattan cones.
The interface continually inserts two columns of separation, and
promotion discards each level's signals. One can change sides of the
inequality by changing only the clocks on the very same lattice.
This argues for a **propagation speed** interpretation over intrinsic
spatial curvature. A related idea in the theory of monotone automata
is the [speed of a moving edge](https://link.springer.com/article/10.1007/s10959-026-01508-2).
Here XOR annihilation violates monotonicity, so that theory supplies
motivation only. The criterion below is derived for this decoder.

## The exact two-charge calculation

Use the [timed memory update](walking-lake-erosion.md), with drift speed
$v=1/P$. Load $(-a,0)$ and $(1+b,h)$, $a,b\ge1$, $h\ge0$, at tick 0
in an empty level. Until first contact the lower-left charge cannot
be pulled by the upper-right one. Neither can pull itself. Write
$\delta=(\mathrm{phase}-1)\bmod P$ so the number of drifts after
loading through tick $j$ is $D_j=\lfloor(j+\delta)/P\rfloor$.

The left signal first reaches column 0 when $j-D_j=a$. This takes
$u=a+\lfloor(a-1+\delta)/(P-1)\rfloor$ ticks. The copy at 0 lets it
enter column 1 on tick $u+1$ even if there is a drift then. In the
right half both target and leading front drift together, so each
further send gains a full column. There are $b+D_{u+1}-1$ horizontal
steps left to the west neighbor and $h$ vertical steps. Reaching
the south neighbor, when possible, costs the same. Moving vertically
before crossing cannot reduce either drift count, and all vertical
steps can be taken afterward. Hence the earliest pull is

$$
E=a+b+h+
\left\lfloor\frac{a-1+\delta}{P-1}\right\rfloor+
\left\lfloor\frac{a+\delta}{P-1}\right\rfloor
=\lambda a+b+h+O(1),\qquad \lambda=\frac{1+v}{1-v}.
$$

This is the first extra substep at tick $E$ **if $E<T$**. The check
at $E=T-1$ can use the last send. At $E=T$ promotion wins. It is a
first pull, not necessarily a collision. The [504 direct checks and
56 row traces](walk-lake-balance.json) use actual cell updates.
A row suffices for the equal-height charge paths by the
[row argument](walking-lake-drift.md#the-obstruction).

Take $T_i=\lceil T_0g^i\rceil$, $T_0\ge2$, $g>1$, and
$\Delta_i=\sum_{j<i}T_j$. For a centered pair starting with $a=b=a_0$
that has never moved voluntarily, both offsets at level $i$ are
$a_i=a_0+v\Delta_i+O(1)$. Then

$$
\frac{E_i}{T_i}\ \longrightarrow\
\frac{(\lambda+1)v}{g-1}=\frac{\lambda-1}{g-1}=\frac1C.
$$

Equivalently let $L_i=E_i-T_i$ be the number of ticks by which a
signal misses the deadline, with zero counting as a miss. While
the pair remains untouched,

$$
L_{i+1}-L_i=(\lambda-g)T_i+O(1).
$$

One more timer's worth of drift adds $(\lambda+1)vT_i$ to the
travel time. The next timer adds $(g-1)T_i$ to the available time.
The sign of their difference tells us whether an existing delay is
amplified, carried along to leading order, or paid back. This is
the useful sense in which the middle case is flat.

Below or at balance, choose a **fixed** sufficiently large $a_0$.
Uniformly in phase,
$E_i\ge(\lambda+1)a_0+(\lambda-1)\Delta_i-O(1)$.
When $g\le\lambda$ the middle term is at least $T_0(g^i-1)$,
so $E_i\ge T_i$ for every $i$. Induction gives no contact at any
timed level. No limit in which the number of input faults grows
is needed. A fixed horizontal string of data idles can realize the
endpoints on the [walking Z sheet](walking-lake-drift.md#the-circuit)
outside the fine cell's finite reach.

For $T_0=6$, $a_0=2$, both critical choices illustrate the boundary.

* $P=2,g=3$ gives $E_i-T_i=3,1$ for phases 0 and 1 respectively
  at every level. This pair is exactly the residual of the four-idle
  construction.
* $P=3,g=2$ gives gaps $1,-1,0$ for phases 0, 1, 2 on the free
  trajectory. The timers are multiples of three so the phase repeats.
  In phase 1 the first pull actually occurs at 5 and the charges
  annihilate at 54. In phases 0 and 2 they never interact.

## Why the positive side also works for many arrivals

**Claim for the idealized stack.** Start with empty, unwrapped memory
planes with no physical absorber or change of geometry in range. Use
the same synchronized periodic drift on each level, central message
copies, the retained departures of the [one-level argument](walking-lake-erosion.md)
and the above timers. Give the first timed plane an arbitrary *even*
finite input in a spatial box of horizontal plus vertical span at most
$w$ over ticks $[0,w]$. For fixed $P,g,T_0$, all charges and messages
clear in $O(w+1)$ comparisons uniformly in phase and location **if and
only if $C>1$**, in the sense of a guarantee for every such input.
The stack must extend through the levels used in the proof. There is
no final no-copy layer in this statement.

Here is the sufficiency argument. Assume $g>\lambda$ and set
$\alpha=v/(g-1)<(1-v)/2$. A promotion carries just the charge after
drift. It arrives after the receiving level's drift on that same
tick. Trace any late pair backward by youngest ancestry. Each selected
history entering level $i$ did so at $\tau+\Delta_i$ for some original
input time $\tau\in[0,w]$. At a collision the younger path is the one
whose expiry clock survives. Thus **every** entry into level $i$ is
in that window, even after arbitrary staggered collisions.

Compare states immediately after the updates at
$s_i=\Delta_i+w$ and $s_{i+1}=s_i+T_i$ for levels with $T_i>w+2$.
At $s_i$ all extant charges are on level $i$. On their next
$J=T_i-w-2$ comparisons the two histories have the full trail
guarantee on this level. During the remaining $w+2$ comparisons we
only use the directions of motion and synchronized drift. A charge
cannot duplicate or cross the divider back to the right. At most two
whole level intervals in the entire history contain a change of half.

The vertical span stays at most $w$. The global minimum of charges
and east-going messages is bounded below by the original minimum
minus cumulative drift, and the maximum charge column by the original
maximum plus drift. Thus for a box meeting the divider or touching
column 1, at $s_i$ we have

$$
|x|\le(\alpha+o(1))T_i,\qquad
\Delta_i\le T_i/(g-1)+i .
$$

The error in each normalized estimate below is bounded by a constant
times $(w+i+1)/T_i$. For a box entirely at $x\ge2$ the lower envelope
translates right after loading, so both histories together have only
$O(w+1)$ voluntary moves remaining in that frame. For one entirely
at $x\le0$ the corresponding lower envelope translates left. In either
case (1) of the [one-level proof](walking-lake-erosion.md#two-histories-on-the-same-half)
rules out a surviving pair as soon as $T_i$ is a sufficiently large
multiple of $w+1$. It remains to handle the near-divider cases.

### Both on the right

Write $z_i=(x_p+x_q)/T_i$, $x=|x_p-x_q|/T_i$ at $s_i$, so
$x\le\min(z_i,\alpha+o(1))$. By (1) of the one-level proof, with
$c=11/10$, the two histories make at least
$c(1-x)T_i-O(w+1)$ horizontal moves in the protected part. There are
at most $2w$ vertical moves to subtract. If neither crosses during
this interval,

$$
g z_{i+1}\le z_i+2v-c(1-x)+o(1).
$$

Use $z_i\ge x$ to get
$g(z_i-z_{i+1})\ge c-2v+\min(0,(g-1-c)\alpha)-o(1)$.
The leading margin is at least $c-2v>0$ when $g\ge1+c$.
Otherwise it is $c(1-\alpha)-v>0$ by $\alpha<(1-v)/2$ and $v\le1/2$.

### Both on the left

Measure both horizontal coordinates from the original lower envelope
translated left by cumulative drift. They are nonnegative, absorb
the common drift, and their normalized difference is still at most
$\alpha+o(1)$. The preceding estimate holds with the $+2v$ removed,
which only improves the decrement.

### Straddling the divider

Write $x_p=-aT_i$, $x_q=bT_i$ at $s_i$ with $0\le a,b\le\alpha+o(1)$.
Use the **initial site** of $p$, even if it later moves. Its projected
triangles cover column 1 on all relevant rows within
$aT_i/(1-v)+O(w+1)$ sends. The radius then covers the full distance
from the drifted root, including at most $w$ vertical steps. From then
on the covered intervals extend to the right by one each send and
one each drift. The target could have drifted an additional
$vaT_i/(1-v)+O(w+1)$ columns before that crossing. Thus by

$$
(\lambda a+b)T_i+O(w+1)
$$

the west neighbor of the right history is covered for the rest of
the protected interval. Its own voluntary moves can only help this
bound. Since $(\lambda+1)\alpha<1$, there is a positive fraction of
the timer left. Every one of the remaining three substeps per tick
forces motion. At most $w$ steps are vertical. Unless it crosses,

$$
g b_{i+1}\le b+v-3(1-\lambda a-b)+o(1).
$$

Hence $g(b-b_{i+1})$ is at least
$3(1-\lambda\alpha)-v+\min(0,(g-4)\alpha)-o(1)$.
For $g\le4$ the leading term is $3(1-(\lambda+1)\alpha)>0$.
For $g\ge4$ use $\lambda\alpha\le\lambda v/3\le1/2$.

### Closing the argument

Choose a starting level beyond a fixed index, with $T_i$ at least
a sufficiently large constant times $w+1$, so all errors are below
half the respective strict margins thereafter. The first such level
still has $T_i=O(w+1)$ by geometric growth. Within each phase the
nonnegative quantity just defined is uniformly bounded above and
decreases by a fixed amount per full level. There are at most three
phases and two crossing intervals. A pair surviving a constant number
of additional levels would contradict these bounds on its backward
histories. At the corresponding $s_j$ all charges have disappeared
by parity. Messages do not promote and all of them expire by the next
such deadline, since no age is refreshed to a younger age without an
actual younger source. The sum of the elapsed timers is $O(w+1)$.
The hidden constant can grow rapidly as $C$ approaches 1.

This proves a deterministic isolated-input property for the specified
model. The negative direction uses only first contact. The positive
direction needs the trail invariant, (1), and the faster motion after
contact. A speed comparison by itself would miss these requirements.


## Finite depth

[Four-level results and continuations](walk-lake-stack.json) use $T_0=6$.
Overflow means at least one charge reached the next level, even if
the total parity was zero. Each entry counts overflow lanes over all
drift phases. The two larger input sets use the same 2,048 seeded
histories for each phase. They mix sparse and dense occupancy. The
smallest box enumerates every even history and had no overflow for
any clock. The table includes 2,162,688 trials across all three boxes.

| $P$ | $g$ | $C$ | Four timers total | $5\times4\times4$ | $10\times6\times5$ |
|---:|---:|---:|---:|---:|---:|
| 2 | 2 | 0.5 | 90 | 353 / 4,096 | 704 / 4,096 |
| 2 | 3 | 1 | 240 | 331 / 4,096 | 611 / 4,096 |
| 2 | 4 | 1.5 | 510 | 0 / 4,096 | 8 / 4,096 |
| 3 | 2 | 1 | 90 | 260 / 6,144 | 741 / 6,144 |
| 3 | 3 | 2 | 240 | 0 / 6,144 | 0 / 6,144 |
| 4 | 2 | 1.5 | 90 | 0 / 8,192 | 452 / 8,192 |

The two rows at $C=1.5$ illustrate the limits of this parameter.
With $P=2$ all eight unfinished cases cleared on the fifth level,
the last at tick 677. With $P=4$, 452 reached the fifth, 34 reached
the sixth, none reached the seventh and the last cleared at tick 332.
For $P=3,g=3$ the last charge cleared at 201 in the largest box.
The clock counts start at tick 0 with the first inputs. The four-level
runs also measure message drainage in the insulated slab of input rows.
Continuations stop when charges are gone. All of these are synthetic
syndrome trials in the upper machine.

## A transverse surgery window

The grace period in [the delayed geometry](walking-lake-overlap-proof.md)
has a particularly useful interpretation. Work in time relative to the
first timed plane, subtracting the delay $F$ of any preceding fine
levels. A merge from $J$ to $S$ on the physical tape connects the
transverse edges of level $i$ on

$$
[J+\Delta_i,\ S+\Delta_i+T_i).
$$

Take an isolated even input in the two-patch chart in a window
$[u,u+w]$ intersecting $[J,S]$, allowing an endpoint to coincide.
The required part of every sufficiently large level interval is

$$
[u+w+\Delta_i,\ u+\Delta_i+T_i-2].
$$

It lies entirely inside the joined interval since $u+w\ge J$ and
$u\le S$. During that time the two patches are one taller rectangle
with aligned horizontal dividers. At other times the transverse split
merely removes vertical links. It preserves the coordinate envelopes,
the charges and their ancestry. Every charge has seeded its fields
when the protected interval begins. **The same positive-margin proof
therefore works across this isolated transverse join or split**, with
no extra factor in $g$. This requires a common coordinate chart,
unchanged other ports and no competing absorption or external activity
in range. The input needs to be even on the union, not on each side.
An input window can be enlarged by a fixed fine delay if necessary.

The [two-patch control](../php/walk_lake_transverse.py) uses the actual
transverse switch on two insulated half-boxes, with $P=3,g=3$ and
timers 6, 18, 54, 162. The last input coincides with the join in one
run. The first input coincides with the split in another. All 131,072
even histories in a $3\times2\times3$ box cleared in each run in each
phase, as did all 2,048 sampled $5\times4\times4$ histories. Removing
the grace period at the split left exactly 65,536 and 987 overflows
per phase respectively. These counts exhaust the cases with odd
parity in each patch, which cannot clear once disconnected. See
[the recorded runs](walk-lake-transverse.json). The controls use
arbitrary syndrome inputs without any assumption about how likely
they are under circuit noise.

The condensing sector instead has a [local squeeze toward a seam](walking-lake-erosion.md#a-condensing-seam).
For the current join multiplier two, the same operation is joined on
$[J+2(F+\Delta_i), S+F+\Delta_i)$ in physical time. Requiring a
nonempty interval gives $S-J>F+\Delta_i$. An 18-comparison merge
with $F=7$ and a first upper timer of 6 has room for the current
top delay of 13. With the next timer 18 a further delayed join would
start too late. Increasing depth requires revisiting contact durations,
other simultaneous switches and the final timed absorber.

## What the full lap says

The [matched runs](walk-lake-erosion-trials.json) retain the 18-round
merges and gaps, fine timer 7, intermediate timer 6 and special top
with temporary timer 8. Of 8,192 phase-zero NARROW laps at distances
7, 9, 11, 13, rates $10^{-4}$ and $10^{-3}$ and seed 371149, the
retained rule recovered one failure and introduced none. At distance
13 and the higher rate this changed 551 failures to 550 out of 1,024,
with 18 rejections in both. Changing drift to period three as well gave
551 failures including 51 rejections. The four-fault centered witness
still failed in **every phase** of all three finite schedules. A local
trail change alone does not solve the timer obstruction.

Selub, Bhardwaj and Lake [§6.5](https://arxiv.org/html/2609.11457v2#S6.SS5)
budget the spread on lower levels and choose a timer large enough to
finish a cluster on one level. Here a group may make partial progress
on several levels. The critical ratio depends on the exact speed,
copy and expiry conventions used here. This analysis supplies no
stochastic threshold, guarantee for the original departure rule, or
proof for the processor's special top. A fault-tolerance argument
also needs isolation under ongoing noise, a bound on interaction
between groups, signed correctness across overlapping operations,
temporal boundaries and a compatible finite-depth schedule.

## Reproducing the calculations

Run from the repository root in the walking Python environment.
The last command also needs the walking circuit inputs.

```sh
python -m php.walk_lake_balance
python -m php.walk_lake_erosion
python -m php.walk_lake_tail
python -m php.walk_lake_squeeze
python -m php.walk_lake_stack
python -m php.walk_lake_transverse
python -m php.walk_lake_erosion_trials
```
