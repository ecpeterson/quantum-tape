# Erasing one isolated cluster in the ten-update hierarchy

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

[Chart update](../php/walk_hierarchy.py) · [Local rule](../php/walk_ca.py) · [Finite check](../php/walk_hierarchy_witness.py) · [Certificate](walk-hierarchy-witness.json) · [Tests](../tests/test_walk_hierarchy_witness.py)

**An even set of nearby inputs to one quiet chart cannot keep promoting through arbitrarily many levels.** This is a computer-assisted lemma for our exact timer, motion, parent map and clock phases. It concerns the input to `Hierarchy.advance`, after the filter and chart projection. The signed detector graph must still justify which clusters supply even parity on each chart. A corollary below allows certain mergers early in a cluster's lifetime.

## Statement

Take odd distance d and N = (d − 1)/2. Start all fields, queues and inboxes empty. Inject a finite set of bits into one chart at arbitrary comparison ticks. Count multiplicities mod 2, let X, Y and D be the ranges (maximum minus minimum) of their column, row and time coordinates, and b the last input tick. Put R = max(1, X, Y, D) and let S be the least power of two at least R. All bounds allow increasing R. The depth from the left or right edge is respectively x or 2N + 1 − x, counting the outermost occupied column as one.

* **Bulk.** If every input has depth at least 48S from both edges and the total input parity is even, no charge exits. The cluster clears by the level of stride 8S.
* **One edge.** If all inputs have depth at most R from one edge and N ≥ 16S, any parity clears by stride 4S. Any exits are at that edge. Their net parity equals the input parity.
* **Any position.** For even input and N ≥ 1024S, either the bulk result applies or the cluster has maximum depth at most 49S from one edge. In the latter case use the one-edge result with radius 49S and dyadic scale 64S. In either case the total right exit parity is zero.

Clearing by stride s means no promotions from that level, no later charges on any coarser level, and no fields, inboxes or pipes left by tick b + 23s. The signal footprint also has linear extent in R in comoving coordinates. The constants are conservative sufficient bounds. They are far too large for estimating the performance of distance seven. An odd cluster deep in the bulk is deliberately excluded. In the absence of other inputs its parity must escape somewhere.

**Singleton.** A lone charge on an otherwise quiet fixed chart exits on its original side. On the left, ordinary moves only decrease x or y, and a push moves left. On the right, a leftward move at the middle edge would require an east-growing message in the left half. No such message can get there from this source. The central message copies stay on their own side. The parent map preserves halves, and eventually an outward push on the last two-column grid expels the charge if it has survived that long. In particular, two nearby endpoints sent to *different* empty charts behave as independent singletons even if their combined physical parity is even.

## Motion and clocks

Let s be a dyadic stride. The half-width on that level is Nₛ = ⌈N/s⌉. Use centered column i = x − Nₛ − 1, so the two columns bordering the middle are −1 and 0. The parent coordinate is exactly floor(i/2), including at partial edge blocks. The parent row is floor(y/2).

Every charge entering a timed level is age zero. If several charges meet, cancellation can remove them. For an odd collision one can trace the survivor back through a youngest arrival. The first substep advances age, the two extra substeps keep it, and a charge promotes at age ten before any ordinary move. In particular a promotion has an ancestor born exactly ten local ticks earlier. This statement concerns charges. Other messages can change where the ancestor travels.

An intake at tick t of a local clock can therefore generate a parent intake at ⌈(t + 12)/2⌉, allowing two child firings in the pipe. The upper and lower endpoints of a nominal input window transform by this map even if some inputs cancel. At stride s the window length in local ticks is at most ⌈D/s⌉ and its last global tick is at most b + 13(s − 1). The row range is at most ⌈Y/s⌉. Charges can only move down in y, and the two message types attracting a charge down cannot grow below the original minimum. The growth vote can preserve an existing message but cannot create a signal there from nothing.

### Horizontal contraction

Only the periodic split can increase a charge's column. It moves each half outward one site just before local ticks congruent to 1 mod 10. A charge lineage to a promotion sees exactly one split on each completed level. Birth is after that tick's split, and expiry is after the split ten ticks later. Parent rounding never increases the centered coordinate in fine units. Consequently, at intake on stride s, the maximum of s i is bounded above by the original maximum U plus s − 1.

For the lower bound one must account for a charge following *other* signals to the left. Trace the site of a left move backward to the attracting message at that destination. Such a message belongs to one of the two channels growing toward increasing x. A retained message requires an earlier message at the same site, and a fresh message can also be traced to its source charge. A downward move keeps x. Thus a backward path to an initial input exists whose only westward displacements in forward time come from splits and parent rounding. This path need not follow a fixed charge's age.

At stride u along that path, a local interval of length ℓ between intake and promotion contains at most ℓ/10 + 1 splits. The sum of uℓ over completed levels is at most D + 11(s − 1). Indeed the total elapsed time is at most D + 13(s − 1) and each link to the parent takes at least 2u. Summing the split allowances costs at most D/10 + 2.1(s − 1) columns in fine units. Rounding costs at most another s − 1. With L the original minimum, all intakes satisfy

~~~
L − D/10 − 3.1(s − 1)  ≤  s i  ≤  U + s − 1 .
~~~

At stride S the integer column range is at most 5, since (X + D/10 + 4.1(S − 1))/S < 5.2. The time and row ranges are each at most one. These inequalities apply to surviving intakes even if an earlier charge exited.

The bulk margins rule out such exits through stride 8S. During service on stride s, split motions can cost a further s(⌈D/s⌉/10 + 2) to the west, using the same attracting-message argument. A charge moves at most one further split to the east. Thus all charge positions, including any attempted exit, lie between L − 0.2D − 5.2s and U + 2s in fine units. At s ≤ 8S these displacements are less than 42S. Both absorbing columns lie at or beyond the original interval from −N to N − 1. All levels used have a timer.

### The last few levels

From stride S onward take the nominal intake window [a, a+1] in local ticks. Its successor can always use a′ = ⌈(a+12)/2⌉. There are at most two splits in (a, a+11]. If a is nonzero mod 10 there is only one. The lower column bound therefore loses at most two sites per level, or one in the latter case. The upper bound gains at most one by the charge lineage argument. For column range w, the new range is at most ⌈(w+3)/2⌉, improved to ⌈(w+2)/2⌉ in the one-split case. From w ≤ 5 a first step gives at most 4. Among the next two steps at least one has only one split, because a divisible by ten gives a′ congruent to 1 or 6 mod 10. Thus w ≤ 3 by stride 8S. Net parity between complete levels is conserved by movement, promotion and inbox XOR when there are no exits.

## The finite terminal check

An even intake now fits into four columns, two rows and two ticks. The [certificate generator](../php/walk_hierarchy_witness.py) packs all 2¹⁵ even subsets of these 16 slots into independent integer bit lanes. It runs the actual `Hierarchy.advance` on a fresh timed grid at all ten phases, with leftmost centered columns −5 through 1. These seven placements cover a window strictly to the left, touching the left middle column, three placements straddling the split, touching the right middle column, and strictly to the right. **All 2,293,760 cases clear without promotion.** The last nonempty charge field occurs at relative tick 8 and the last nonempty message field at tick 9. For comparison, the four inputs in the recorded five-column example leave two promotions at relative ticks 10 and 11. Shrinking to four columns matters.

Why do these placements suffice even when the surrounding grid is much larger or a row touches a transverse boundary?

* Above the input rows, only upward propagating messages can be present. Below, only downward propagating ones can be present. They cannot return, attract an in-range charge from outside, or become voters for a returning signal. The same argument applies horizontally with the direction of growth of each channel. In particular the coupling from the northeast channel can only preserve an existing message of the other type at the very same site.
* To check this horizontally through a split, track an interval enclosing the charge positions. Include the shifted images of its ends and any retained central copies in the updated interval. All images of one column precede all images of the next. Messages already outside and growing away stay outside. On the second intake tick include the original window as well. Before that first possible expansion by a new input, no message has grown beyond the original window, since the first growth substep sees an empty old field.
* An interval strictly separated from the two middle columns translates uniformly away from the middle, so its exact offset is irrelevant. Row coordinates have no split. This justifies using one representative height and a free row pair starting at y = 0 in the enumeration.

## Clearing near an edge

Suppose every input on a level lies within r sites of one edge and this strip excludes the two middle columns. On the left, x cannot increase. On the right, the attracting channels cannot grow left of the minimum input x, and the split pushes all these sources to the right. Thus charge depth cannot exceed r. A partial parent block gives the conservative bound r′ ≤ 1 + floor(r/2). Inductively, at stride s the depth is at most 2 + max(0, R−2)/s. This excludes the middle columns through 4S since N ≥ 16S, and gives integer depth at most two by stride S.

In a window with only one split, the push is after both possible births and before or at the first expiry. A strip of depth two then loses its outer column and all remaining charges have depth one. In the right strip the minimum x of the attracting signals moves with the split, so this depth bound continues to hold. The parent of an outermost column is outermost even with a partial block. By the phase calculation, either stride S or 2S has this common push. Once every intake is at depth one, every surviving charge exits on its next push before promotion. This also covers the exceptional window with two pushes. The right exit bit follows by parity conservation.

## Corollary for early chart mergers

For the bulk conclusion, allow inputs to several charts, all within the **same** coordinate and time box. Each involved chart starts empty. Allow any number of the [factory transfers](../php/walk_hierarchy_factory.py) through global time a + 12(S − 1), where a is the first input tick, including a transfer before the update of that tick. Then hold the charts fixed through clearing. Assume the transfers are legal, no outside chart state enters, and each input carried forward through the subsequent transfers either disappears or contributes to a final tag with an even total number of inputs. Under these conditions no charge exits any chart. Clearance by stride 8S still holds.

Indeed, a transfer leaves coordinates and clocks fixed. The merger XORs colliding charges, pipe bits and inboxes. A surviving age is always an age already present. Messages are combined channel by channel with an existing age. Deletion can remove a lineage but cannot create one. All coordinate and time bounds up to stride S therefore apply jointly to the several charts. In particular the bulk margins preclude exits. Transporting labels through the transfers commutes with counting charge parity in the final tags. Any two charges cancelled earlier have the same subsequent tag, and erasing a chart removes all of its contributions together.

The earliest possible firing with any intake at stride S is at least a + 12(S − 1). This follows by summing ten child firings and two child periods of transit on each link. Pending inboxes are allowed. No charge or message has begun evolving at that scale or above before the transfers finish. From stride S on, each final chart receives an even set in the bounded intake box, so the last few levels and terminal check apply independently. This condition requires parity **per tag**, stronger than merely requiring the XOR of the tag masks to vanish.

## Time, isolation and scope

Messages age and expire on the timed grids. Even after a collision, a retained age traces to some original intake of that level. Growth increments age once per firing, and the extra moves never decrease it along the selected lineage. With no further intake, all fields vanish within ten local ticks of the last nominal intake. Earlier pipes deliver by the nominal parent window. This gives the stated time bound. For a spatial footprint bound, each firing has at most one split hop and three nearest-neighbor substeps. Following the ancestry of any nonempty field costs at most four units of distance per elapsed fine tick, plus at most four local hops at each level's first tick and one local unit per parent rounding. These extra costs sum to less than 10s through stride s. The extent of the entire support about the inputs is therefore at most 4(D + 23s) + 10s in each coordinate.

The argument holds in the patch frame. Uniform register translation on the lab tape just transports these fields. A quiet chart means no other source affects this evolution. For a noisy run one must still establish separation or stability in the presence of other clusters, handle the filter and any graph projection, and account for changes of chart conventions outside the corollary. The isolated result alone gives no threshold.

~~~sh
python -m php.walk_hierarchy_witness > docs/walk-hierarchy-witness.json
python -m unittest tests.test_walk_hierarchy_witness
~~~
