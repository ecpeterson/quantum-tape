# Why keep the upper planes at full resolution?

**Decision.** Keep the current timed stack as the reference for the walking
proof and simulator. Use spatial and temporal coarsening as a separate
hardware variant when bounding the classical area per moving patch.
The operation to preserve is the signed correction on a changing surface.

Selub, Bhardwaj and Lake give both constructions. Their
[§6](https://arxiv.org/html/2609.11457v2#S6) uses layers at the original
resolution. [§7](https://arxiv.org/html/2609.11457v2#S7) introduces a
hierarchy of coarser lattices and slower clocks to bound the local
classical resources. This is a real advantage. The issue here is adapting
the transfers between levels to the moving surgery boundaries. Their
[surgery discussion](https://arxiv.org/html/2609.11457v2#S8.SS2)
already makes geometry timing part of the problem.

## What the live implementation buys and costs

In [Calendar.scaled](../php/walk_lake_patient.py), Fine gets seven comparison
ticks. Message planes get $T_i=12\cdot3^{i-1}$ ticks with at least three
such planes and a final timer at least $6d$. Every plane sees the same
comoving check pitch. Promotion stays at that check. On each upper plane,
each comparison provides one directional send, three opportunities for
motion, and one outward drift every third comparison. The plane gets a
fresh field. A retained message carries age, without an amplitude or
attenuation factor. A vote can be lost by expiry, displacement, collision,
priority or a wall.

| Distance | Message timers | Total timer budget | Physical slot |
|---:|---|---:|---:|
| 7, 17 | 12, 36, 108 | 163 | 328 |
| 19, 53 | 12, 36, 108, 324 | 487 | 976 |
| 55 | 12, 36, 108, 324, 972 | 1459 | 2920 |

The dense equivalent is $\Theta(d^2\log d)$ field sites per patch.
A direct binary age per charge or message adds up to
$\Theta(d^2\log^2 d)$ bits since the bit width on plane $i$ is
$\Theta(i)$. These are layout estimates for that encoding. Sparse
Python dictionaries, gate count, controller pins and physical wire
density are different measures. A fixed external instruction alphabet
does not give bounded classical area per qubit.

In contrast, at pitches $a_i=b^i$ the site count is proportional to
$d^2\sum_i a_i^{-2}=O(d^2)$ for a stack up to patch size. Counts alone
do not route the wires or implement the transfers. Those are substantial
parts of §7.

## Which features could survive coarsening?

A hop of $a_i$ base spacings per $a_i$ comparison ticks has unit speed.
Scaling drift the same way preserves its mean velocity. This explains
why the slower clock need not weaken long-range communication. It says
little about **when the first useful vote arrives**. For example, the
[free pair calculation](walking-lake-balance.md) at the present growth
and drift factors gives first contact after asymptotically half a level
budget on the freely separating trajectory. That calculation excludes
walls, traffic and transfer time.

A naive coarsening of our exact proof can spend a fixed fraction of
that budget collecting a block and rounding its position. At pitch
comparable to the timer these are first-order effects. Three examples
explain why we have kept the reference on one grid.

1. A pair of children in one coarse bin may lie on opposite sides of a
   closed seam. XORing them would bypass two signed exits. Even on a
   connected chart an annihilation requires a legal correction path
   whose intersections with the logical lines are recorded.
2. A parent can receive an odd arrival **on the tick an older charge
   expires**. The [ancestry bound](walking-lake-threshold.md#clocks-and-ancestry)
   uses the exact delay, same-site transfer and youngest surviving age.
   Rounding time into a shared parent tick needs a new bound and a rule
   for children reaching the parent under different boundary conditions.
3. A transverse link deliberately outlives a split. A coarse hop can
   straddle its expiration. [The chart regression](../tests/test_walk_lake_chart.py)
   also shows what happens if live charge parity or the last pending
   expansion is omitted when changing a sign reference.

A plausible first variant keeps the lower planes unchanged, chooses
coarse pitches small compared with the respective timers, and gives
each transfer a path and a time interval within one valid chart. Split
bins by connected component and lifetime near switching faces. Bound
the cumulative displacement and delay, recheck erosion including the
divider and temporal walls, then prove that each path pays the same
signed boundary as its fine expansion. Only then can the
[adaptive argument](walking-lake-adaptive.md) use that stack. These
are design criteria. No impossibility result for coarsening is implied.
