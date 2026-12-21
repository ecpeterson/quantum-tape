# The timer failure on a stationary patch

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

[Experiment](../php/walk_timer_origin.py) · [Recorded results](walk-timer-origin.json) · [Hierarchy](walking-hierarchy.md)

**Walking and rotation are unnecessary.** The bad schedule belongs to our first spatial hierarchy. Its timer can hand a defect up to its parent just before the push toward the open boundary. The slower parent then receives the defect at exactly the same phase of its own clock. Even two data faults suffice when the walking filter is removed.

## The smallest clean example

Use a stationary unrotated patch with distance 17. At tick 6 flip a single data qubit on each end of the same horizontal path between the two condensing boundaries. There are no other errors. In the coordinates of this decoder the two surviving endpoints are at columns 1 and 16. A path to the nearest boundary has length one at each end. The actual error crosses the selected right-hand cut once.

Feed the hits directly to level 0, bypassing the walking filter. The first hierarchy had four local updates before promotion, two more child periods in transit, a factor of two between clocks and outward pushes before local ticks 1, 11, 21, …. Times below start at zero.

| Check columns | Global tick of arrival | Local tick of arrival | What happens |
|---:|---:|---:|---|
| 16 | 6 | 6 | Promote at 10, before the push at 11 |
| 8 | 12 | 6 | Promote at 20, before the push at 22 |
| 4 | 24 | 6 | Cancel at 36, before the push at 44 |

For a charge that stays isolated, the parent receives it at local time ⌈(6 + 4 + 2)/2⌉ = 6. On any grid at least eight columns wide, the endpoints on row zero are too far apart to attract each other during their short residence. Each maps to the outermost column on its side. This repeats for every width in the family d − 1 = 2ᵐ down to width four. There, the charges at columns 1 and 4 are at 1 and 2 after local tick 8 and cancel on tick 9. No defect remains. Neither used an exit, so the inferred right parity is 0. The true parity is 1. Joining the wrong endpoints completes a logical string across the patch.

Keeping the same clocks while disabling spatial contraction makes the two-flip case correct at d = 9, 17 and 33. Keeping contraction and using a ten-update timer makes it correct on the **first** level at tick 11. These are controls for this input. The longer timer does not guarantee correct pairing in general.

## Why the earlier example used four faults

Our filter immediately removes unmarked hits in the first column next to either boundary. So the two-flip example above would already be solved before level 0. In the walking example we instead flip **two consecutive data sites at each end** at tick 4. This leaves one hit two columns in from each boundary. The filter waits two ticks and sends them to level 0 at tick 6. The first coarsening puts each on the outermost column of its parent. From then on the same timing problem applies.

I forced these four X errors in three gate circuits with no background noise. For the stationary unrotated control I used Stim's generated unrotated Z memory and mapped its vertical logical direction to the decoder's horizontal axis. For the two rotated controls I used [our circuit adapter](../php/walk_bridge.py) with the sliding step off and on and checked that each fault was an occupied idle. The top path gives identical events in all three circuits at each tested distance.

| d | Two surviving columns, all at row zero | True cut | Four-update prediction with two-tick delay | Ten-update prediction with same delay |
|---:|---|---:|---:|---:|
| 9 | 2, 7 | 1 | 0 | 0 |
| 17 | 2, 15 | 1 | 0 | 1 |
| 33 | 2, 31 | 1 | 0 | 1 |

The delayed unrotated calculation feeds these isolated endpoints into its own (d − 1) × d hierarchy at tick 6. The walking calculation clocks the actual one-column filter and uses its (d − 1) × (d + 1)/2 hierarchy. They agree on arrival ticks, completion and predictions. With no filter delay the four-update version also fails on the stationary unrotated input at all three distances. At d = 17 the local arrival times then run 4, 5, 6. Using a two-column exit instead would handle this particular string in the filter, but discards useful evidence on [other inputs](walking-hierarchy.md#accuracy-on-the-moving-circuit).

A separate control keeps the same slow clocks and timers with no spatial contraction. It still misses the four-flip input at d = 9 and 17, and gets it right at 33. At 17 that artificial control only finishes at tick 808. It differs from the numerical benchmark below.

## Will waiting longer fix it?

This pattern tests two conditions. An isolated endpoint has to reach its own boundary in time. It must also be far enough from the other endpoint that their messages cannot divert them before then. Taking the timer from four updates to ten rules out missing every push. Another ten updates gives the endpoints more time to see each other.

I swept the two filtered endpoints over all even launch phases of a full clock period. The last column counts phases where a nonzero defect entered the first parent with the twenty-update timer. These are clock simulations after the filter. The injection experiment above checks the physical source at tick 4.

| d | Phases | Wrong with 4 | Wrong with 10 | Wrong with 20 | Reached parent with 20 |
|---:|---:|---:|---:|---:|---:|
| 9 | 20 | 16 | 20 | 20 | 0 |
| 17 | 40 | 16 | 16 | 24 | 16 |
| 33 | 80 | 24 | 0 | 0 | 0 |

For the same tick-4 input at d = 17, ten updates give the correct answer at tick 22. Twenty give the wrong answer at tick 84. At d = 33, twenty updates give the right answer at tick 21 without promotion. The interaction range and the residence time both matter. The [longer distance sweep](walking-hierarchy.md#a-timer-choice-that-fails-at-large-distance) keeps ten for the moving experiments.

## Why this particular family stops failing

For **every odd d ≥ 33** the ten-update hierarchy corrects the isolated pair entering a quiet level 0 at (2, 0) and (d − 2, 0), at any tick. This is a statement about the two specified inputs after the filter. It assumes no other defects or messages, including later ones, during their lifetime.

Consider one scale of width w ≥ 16 with one endpoint at most two columns from each side on row zero. In the [local rule](../php/walk_ca.py), a defect can follow a message from its left or from below. There is no row below. The channels that pull it left grow only toward increasing x. Its own messages in those channels cannot get to its left, since the outward push moves those messages with their source. Thus the first possible diversion would be a left-originating signal reaching the site immediately to the left of the right endpoint.

The initial horizontal separation is at least w − 3 ≥ 13. The signal would have to advance at least 12 columns. During ten local updates, growth can advance it at most ten columns in total. The extra movement passes do not grow the signal. One outward push can add at most one more column. Hence neither endpoint diverts. This argument uses the order of operations in [Hierarchy.advance](../php/walk_hierarchy.py). The arrival comes after any push on its birth tick. The next ten firings include exactly one push, even if it is just before expiry on the last firing.

The fine grid has width d − 1 ≥ 32. Its push moves the two charges from the second columns to the outermost ones. They promote there. The parent map sends those positions to the two outermost columns of a fresh grid of width 2⌈(d − 1)/4⌉ ≥ 16. Messages stay behind on the child. The same separation argument applies once more, so the first parent push expels both charges. Exactly one exits on the right, giving the correct parity. No grandparent is used.

For an arrival at fine tick t, the parent accepts at local tick h = ⌈(t + 12)/2⌉. Its first strictly later push is at local tick h + 1 + ((−h) mod 10). Double this to get the global exit tick. The [regression](../tests/test_walk_timer_origin.py) checks that prediction for all twenty relative phases at d = 33, 35, 37, 63, 65 and 129. The two levels suffice for this family only. Other rows, unrelated messages, more faults or a seam can invalidate the argument.

## Which rule did the paper study?

[Selub, Bhardwaj and Lake, §6.8](https://arxiv.org/pdf/2609.11457v2#page=76) used grids of unchanged spatial resolution, increasing timers 2, 4, 8, …, a push period of 10 and two extra movement passes. The [previously checked implementation](walking-lake.md) gets the stationary two-flip example right for all ten launch phases at d = 9, 13, 17, 19, 25 and 31. For four flips it gives seven wrong answers and one timeout in ten phases at d = 9, and ten correct at each larger tested distance. These are targeted tests with short quiet records. They do not estimate a threshold.

[§7.2](https://arxiv.org/pdf/2609.11457v2#page=83) introduces spatial coarsening with slower parents and a common timer measured in local firings. The [§7.3 argument](https://arxiv.org/pdf/2609.11457v2#page=90) chooses sufficiently large block and timer parameters for clusters to disappear before promotion. [§7.4](https://arxiv.org/pdf/2609.11457v2#page=91) extends the construction to open boundaries. We combined the numerical movement and push schedule with spatial blocks of two and a common timer of four, then ten. The argument in the paper supplies no guarantee for those choices. The first choice demonstrably lets isolated boundary defects outlive their local residence.

## Reproduce

Use the walking Python dependencies and a C++17 compiler for the full-resolution control.

~~~sh
python -m php.walk_timer_origin > docs/walk-timer-origin.json
python -m unittest tests.test_walk_timer_origin
~~~
