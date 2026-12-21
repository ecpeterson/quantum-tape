# When can the fine rule be changed without redoing the proof?

[Motion rules and trials](walking-lake-motion.md) · [Audit](../php/walk_lake_lift.py) · [Results](walk-lake-lift.json)

**Conditional reduction.** Suppose the upper decoder works under local
stochastic noise on the signed spacetime graph defined below. A bounded
fine layer then preserves this property, at a worse noise parameter,
if its elementary moves and circuit inputs admit uniformly short
representations on that graph. The upper hypothesis is substantial.
There is a [counterexample](walking-lake-drift.md) for some clock choices.

This statement is about the final signed record, including whether the
upper decoder rejects. We assume noiseless classical computation. It
doesn't justify releasing a bit early for feed-forward.

## 1. Specify the interface

Work over binary parity. A chain has two outputs, its odd endpoints at
live vertices and the XOR of its boundary labels. Each label is a
ten-bit mask in the final NARROW frame. A vertex specifies a patch
**lifetime**, sector, two comoving coordinates and a clock tick.
Reusing a slot does not identify two lifetimes.

At each tick use the first upper slice's actual delayed geometry.
A live vertex means that `Stage.wall` returns `None`. Take the following
primitive errors.

* A spatial axis link between two live neighbors at one tick has those
  two endpoints and label zero.
* A wait between successive live copies of the same site has two
  endpoints and label zero.
* A singleton on a live site next to a closed time copy has one endpoint
  and the closed copy's label. At a free longitudinal lip, the exposed
  live end has a singleton with that lip's current label.

This is an **undirected error graph**. A chain that goes forward to a
link opening and back down the other side is a possible explanation
of a syndrome. No processor sends a message backward in time. Edges
may be correlated, and a singleton need not be a possible individual
gate error. Using this graph for a theorem requires handling *every*
allowed primitive, including the temporal endpoints and the extra
cells kept open by the software outside nominal patch lifetimes.

Map every fine vertex to its counterpart on that upper slice **at the
same clock tick**. A live image contributes a vertex. A closed image
contributes only the label of the absorbing face. Map boundary labels
identically. This prescription agrees with the receiver cleaning newly
promoted charges. In [the model](../php/walk_lake_overlap.py) old fields
drift before arrivals participate in the update. A newly arrived charge
never takes that drift step. Shifting all vertex times by seven would
give a different map.

A lift of an elementary error or move is any chain in this graph with
the mapped endpoints and label. We require bounded support near the
original element. The audit insists on a connected path when both
images are live. When both are closed, their labels must agree. This
last test concerns the requested frame bits only. It does not identify
the two physical faces topologically.

## 2. Prove the parity and sign identity

Pay the raw tap $\phi_v$ at each detection $v$, exactly as in the
decoder. The signed circuit graph checks
$m_{vw}=\phi_v\oplus\phi_w$ on every two-ended edge. This leaves a
zero label for such edges and label $m_v\oplus\phi_v$ for each singleton.
For an intact gate fault take both sectors together. The audit checks
that their labels XOR to the actual fault mask, including faults with
up to four detections.

Form the sum of the following lifts.

1. Include the signed circuit errors after paying the entry taps.
2. For each actual fine trajectory include every wait and open axis
   step. A diagonal move consists of two such steps. When a wall closes
   on a charge, include the singleton at its last live copy with the
   fine wall's label.
3. End the trajectory at promotion. The map already implements the
   receiver's immediate absorption, if any.

Every raw hit cancels the beginning of a trajectory or another hit.
At a collision an even number of trajectories disappear and an odd
number leave one. A hold within a tick requires no step. At an expiry
coincident with an arrival, count the old promotion and the new trajectory
separately. These identities hold with XOR even when several substeps use
the same vertex. They are independent of how destinations were chosen.

The resulting chain $E'$ therefore satisfies

$$
\partial_{\rm live} E' = \text{live promotions after receiver cleaning},
$$

$$
m(E')=m_{\rm physical}\oplus m_{\rm entry}
\oplus m_{\rm fine\ walls}\oplus m_{\rm immediate\ upper\ walls}.
$$

Run the remaining decoder on those live endpoints with the same switches,
clocks and empty initial state. Its subsequent evolution is identical by
induction on ticks. Thus it gets $m(E')$ right exactly when the whole
decoder gets the physical mask right. Rejections agree too. For a
finite run allow time to finish the fine layer and the same upper
cleanout. A truncated run with live fine charges would need an extra
terminal boundary term.

## 3. Prove the noise statement without a mixing assumption

Use the local stochastic convention
$\Pr[F\subseteq\text{faults}]\le p^{|F|}$
for any specified finite set of physical fault locations $F$. A location
is an intact channel, including its X and Z effects. Assume bounded
space and time density of locations and primitive graph edges, bounded
footprints per fault and uniform locality of the lifts.

An occupied fine cell of age $j$ has a real hit ancestor $j$ ticks ago.
Trace it back through a move. At an odd collision choose a contributing
youngest input, as the simulator does. No two outputs choose the same
input. New age zero comes only from an actual hit. This proves the
claim inductively even when a collision rejuvenates an old charge. The
implemented rules have seven ticks of residence, no newborn movement
and at most three diagonal substeps per comparison. Before promotion
an ancestor travels at most 18 cells per coordinate, or 36 axis links.
All activity on this layer ends by seven ticks after the last input.

Every primitive in $E'$ consequently has at least one nearby real
fault witness. This is a statement about *occupied support*. The choice
of which path occupied that support need not have a short causal history.
Even if inclusion of an edge depends on faraway events, cancellation
cannot add an edge absent from all the summands.

Let $U(f)$ be the set of all possible primitive edges within the resulting
fixed neighborhood of a location $f$, counting all its Pauli alternatives.
Let $b$ bound $|U(f)|$ and $a$ bound the number of possible witnesses
for any one primitive edge. The assumptions make both constants independent
of distance and runtime. For a set $S$ of output edges, assigning each to
a witness takes at most $a^{|S|}$ choices. Each assignment uses at least
$|S|/b$ distinct locations. A union bound gives

$$
\Pr[S\subseteq E']\le \left(a\,p^{1/b}\right)^{|S|}.
$$

No independence of projected errors, sectors or individual motion decisions
is required. This deliberately loose bound establishes closure as $p$ tends
to zero. It says little about useful finite rates. For an upper threshold
$p_*$, any $p<(p_*/a)^b$ suffices under these hypotheses. Repeating this
loss at a growing number of levels would defeat the conclusion. Use it
once for the fixed fine layer.

## 4. Audit the moving geometry

The [checker](../php/walk_lake_lift.py) tries routes in the one-cell
endpoint box. For a live pair it can wait on both legs until a spatial
crossing is open. For a singleton it follows the same cell to a lip or
adjacent time wall with the required label. It checks every projected
edge, both signs of the neighbor relation, every possible fine axis move
and every live wait or absorption through the last possible expiry.
This includes unreachable moves, which makes the check independent of
a particular shot or rule. A separate pass through Stim's undecomposed
detector model verifies intact sector factorization and comoving extent.

| d | Preparation pad | Intact model terms | Projected edges | Moves, waits and absorptions | Delayed crossings, raw / motion |
|---:|---:|---:|---:|---:|---:|
| 7 | 0 | 1,723,193 | 465,626 | 400,380 | 1,010 / 420 |
| 9 | 0 | 2,558,255 | 685,922 | 581,294 | 1,390 / 560 |
| 11 | 0 | 4,610,337 | 1,230,074 | 1,054,600 | 1,770 / 700 |
| 13 | 0 | 7,536,713 | 2,004,002 | 1,731,594 | 2,150 / 840 |
| 7 | 9 | 1,851,031 | 500,234 | 409,308 | 1,010 / 420 |

The 18-round contacts and 18-round gaps include simultaneous operations.
The extra d = 7 schedule prepares nine comparisons early and reads nine
late. In all five cases, intact terms spanned at most one comparison
and two uncompressed comoving coordinates along either axis. Stim
coalesces identical signatures. The term counts are not fault-location
counts.

All **9,063,034** projected edges and fine operations admitted lifts.
The maximum length was 16 primitives and the maximum time offset from
the earlier endpoint was eight comparisons. The two maxima need not
occur together. At the first transverse join a fine crossing appears
seven ticks before its upper counterpart. Its path takes seven waits,
one crossing, and seven waits back. A test disallows the seventh wait
and verifies that this route fails. Other negative controls change a
label and truncate the available time range.

These are exhaustive **finite geometry** results. A uniform theorem
still needs the circuit and switch construction to guarantee the same
type of local representation and bounded witness multiplicity for the
whole growing family. It also needs an upper proof on the specified
graph, including joins, splits, simultaneous operations, temporal
boundaries and the actual top policy. Verifying a raw single-fault
table alone would miss the detours for fine *motions*.

```sh
mkdir -p build
python -m php.walk_lake_lift > build/walk-lake-lift.json
```
