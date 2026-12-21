# How closely can the walking tape space two surgeries?

[Full-lap experiment](walking-lake-overlap.md) · [Measured results](walk-lake-overlap.json)

**The ordinary geometry changes can overlap the previous measurement.**
The order of the changes works at the proposed spacing. The published
argument needs additional conditions on the lifetime of defects, messages
and frame records. Below is a sufficient condition for reusing the
single-operation argument, conditional on obtaining it for this walking
circuit. It gives no finite-distance threshold.

## Four clocks and one measurement

Use the full-resolution rules of Selub, Bhardwaj and Lake
[§8.2](https://arxiv.org/html/2609.11457v2#S8.SS2).
Count updates from the first joined update at 0. Split at D and start
the next merge at D + G. Let Δₖ be the sum of timeouts below level k
in a stack numbered 0 through K−1. Write Δ₀ = 0, A = Δ_{K−1} and
B = Δ_K. Each surgery has both sectors.
For the [rotated seam](../php/walk_surgery_locality.py) the new d+1
checks over d bridge qubits belong to the condensing sector, Z for
horizontal ZZ and X for vertical XX. The other sector changes existing
checks.

| Sector | Joins at | Splits at | Time joined | Time apart before same seam rejoins |
|---|---:|---:|---:|---:|
| Condensing | MΔₖ | D + Δₖ | D − (M−1)Δₖ | G + (M−1)Δₖ |
| Non-condensing | Δₖ | D + Δₖ₊₁ | D + tₖ | G − tₖ |

For a perpendicular next merge on the same patch, the sectors exchange
roles. The two times apart become G and G + (M−1)Δₖ − tₖ, respectively.
Use positive intervals if each intermediate geometry must actually run.
For increasing timeouts, K > 1 and M ≥ 1, D = MA and G = B suffice.
There is no requirement here that the *next physical* change wait for
the last delayed copy of the preceding change.

The [condensing measurement](https://arxiv.org/html/2609.11457v2#S8.SS2.SSS3)
commits at C = MB. Until the last update before commit the top is
temporarily timed. An expiry at the seam contributes to the old parity.
Expiry elsewhere rejects. The update starting at C−1 restores the untimed
rule. A physical split before C requires separate accounting for old
absorptions and the newly created boundary. Charging every absorption
through time C to the old parity would count new-boundary events.

For t = (3, 6, 12), M = 2, D = 18, the condensing top runs joined on
[18, 27), the dual top on [9, 39). The auxiliary absorber commits at 42.
All numbers below are updates from the first merge except the two gaps.

| G | Next physical merge | Earliest gap on any level, same seam | Earliest gap, perpendicular | Updates until old commit at next merge |
|---:|---:|---:|---:|---:|
| 21 | 39 | 9 | 18 | 3 |
| 18 | 36 | 6 | 15 | 6 |

The last column matters for two successive merges using the same
condensing decoder. The second would reset top timers still in use by
the first. A single unmodified timer protocol requires D + G ≥ C to
avoid that conflict, hence G ≥ 24 for D = 18. Even then the first split
still precedes commit. A perpendicular merge uses the other sector's
timer, so the specific reset conflict does not follow. A collision of
control rules alone establishes no low-weight logical failure.

The experimental implementation uses a different clock. It arms the
last slice at A and stops timing it at min(D + A, C − 1), including
the preparation that starts with the merge. At D = 18 this gives
[9, 27). At G = 18 the next such interval starts at 45. This removes
the shared-timer conflict for these windows. The earlier six-round
overlap of the two **frame records** is unchanged. The circuit model
checks their combined contribution to the final signs.

The timing argument below deliberately protects levels below the changed
top. A finite example shows why the original single-operation analysis
does not apply directly. A two-edge string ending just before a split
can be assigned to the old preparation wall at split +19. That same
string succeeds when the preparation is further in the past. The revised
clock removes this particular assignment. The measured agreement on
local strings does not establish uniform erosion at arbitrary scales.

## A sufficient separation argument

The paper assumes a sufficiently large constant times the patch width
between operations in spacetime. The reason is local. At a condensing
join, an early k-cluster can promote into an *absorbing* level k+1.
The proof compares its first input u plus C₀tₖ with MΔₖ₊₁, taking M > C₀.
In the late case the first input already sees all levels through k open.
At a [non-condensing split](https://arxiv.org/html/2609.11457v2#S8.SS2.SSS2)
the extra tₖ allows cross-seam activity to finish. Losing either interval
invalidates the respective comparison.

Here is one conservative way to keep both comparisons.

1. Assume the four isolated walking transitions have these erosion and
   correct-frame properties. Include circuit faults, drift, message tails,
   child-to-parent transfers and correction paths. In comoving coordinates
   bound a k-cluster's transient spacetime footprint by a box of radius
   Rₖ ≤ c tₖ around its first input, scaling space by a fixed speed.
   Include its source support. Allow immediate absorption on arrival at
   k+1. Persistent frame bits must be accounted for separately.
2. Keep clusters through level m ≤ K−2. Enlarge each operation's spatial
   support to include changed checks, corners and drift rules. Its relevant
   transition interval starts at its physical change and lasts at most
   Lₘ = MΔₘ₊₁, including the receiver for a possible final absorption.
   Include any additional timing skew in this interval. For each pair of
   operations require spatial separation > 2Rₘ **or** separation between
   physical changes > Lₘ + 2Rₘ. Use monotone bounds Rₖ. Then no retained
   cluster can encounter two transition intervals. Up to erasure or
   absorption, its local updates agree step by step with a static or
   single-transition history. This requires top timer changes to be
   invisible to those levels and frame records to stay valid.
3. The mixed-scale argument of [§6.5](https://arxiv.org/html/2609.11457v2#S6.SS5)
   also needs separation between *noise clusters*. At a common live level j,
   bound the propagation from a source through level j by Pⱼ, including
   waiting and transport. Require the sparsity buffer bⱼ > 2Pⱼ in the
   same metric. A j-cluster finishes before a larger cluster can interact
   with it there, and an immediate absorption one level up leaves no live
   state. This requires a uniform per-level residence bound even for pieces
   of larger clusters. Merely bounding isolated cluster lifetimes misses
   this step.

For geometric timeouts tₖ = t₀ nᵏ, take m = K−1−r with r fixed.
Then Δₘ₊₁/B ≤ n⁻ʳ and tₘ ≤ Δₘ₊₁. For D = MA and G = B or MA,
the smaller of the two candidate spacings divided by B tends to
min(M/n,1). Thus choosing
(M + 2c)n⁻ʳ < min(M/n,1) gives strict room asymptotically. A bounded
multiple of tₘ for additional transport can be included in c.
A full-patch pulse delay must be budgeted separately.

With nᴷ proportional to d, r can also make Rₘ a small fraction of d.
Under [§2.2 sparsity](https://arxiv.org/html/2609.11457v2#S2.SS2),
the probability of any omitted cluster in volume V is at most
V times a constant times (p/p*) raised to 2^(m+1), preserving the
stretched exponential. This loses a constant number of protected scales.
It gives no useful numerical guarantee for K = 3. Taking K of order
log log d invokes a different memory argument which §8.2 explicitly
leaves open for surgery.

One candidate implementation would flag any live promotion beyond the
protected levels, retaining the final immediate seam absorption. On the
specified good histories the flag never fires. This would avoid reliance
on the behavior of conflicting live top timers. It still needs a rule for
the frame and control pulses. The [constant-density hierarchy](https://arxiv.org/html/2609.11457v2#S7.SS3)
has physical delays for promotion and firing, so these full-resolution
numbers cannot be copied directly.

## Reuse on the actual tape

The first [NARROW windows](../php/walk_route.py) join F1 to W1 vertically,
then F0 to F1 horizontally, then F1 to W1 vertically again. Adjacent
edges touch at a corner. Extending the join alone leaves G = 0 there.
F1 is also read in X and prepared again in Z. Treat readout and
preparation as further changes, or prove a combined local rule.
[§8.4](https://arxiv.org/html/2609.11457v2#S8.SS4) assumes unmerged
patches at these steps. Reusing cells requires a separate lifetime for
in-flight old messages or a demonstrated drain before resetting them.

For the same seam, keep the non-condensing bridge corrections across
uses and fold in the split readouts. Preserve the old measurement's
parity and the stabilizer strip to the central logical representative
until collected, as required by [§8.3](https://arxiv.org/html/2609.11457v2#S8.SS3).
If their total lifetime is F, periodic starts every D + G require at least
ceil(F/(D + G)) simultaneous records under half-open reuse. Two records
cover 42 updates in both examples. This counts records only. It neither
duplicates the dynamics nor makes an adaptive answer available early.
The [full-lap test](walking-lake-overlap.md#did-one-fault-have-time-to-affect-the-next)
checks temporal separation of single projected edges at consecutive
changes. It finds a small set of surviving messages on the last level.
The two-edge simulation resolves these cases. Uniform walking erosion,
mixed-scale buffers and frame handoffs remain proof obligations.

In particular, the nominal gap does **not** separate a preparation from
its own join, or a readout from its own split. These simultaneous changes
must be treated as combined operations in step 1. One alternative for
an asymptotic construction is to move preparation and readout into the
gap by a fixed fraction of its duration, with a separate interval for
reuse. That would require checking the timing and frame rule for the
new schedule.
