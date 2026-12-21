# How long should a moving seam remember its old boundary?

[Results by phase](walk-lake-route.json) · [Moving ZZ experiment](../php/walk_lake_seam.py) · [Full NARROW lap](../php/walk_lake_route.py) · [Tests](../tests/test_walk_lake_route.py)

The [follow-up experiment](walking-lake-overlap.md) tests both sectors
through a full NARROW operation with 18 rounds between geometry changes.

**An error can start before the merge and end after it.** If its first end
has already disappeared into the old boundary, the decoder still owes its
other end a way to reach that same boundary. Selub, Bhardwaj and Lake
provide that route through the next level of their automaton. A direct
test on a moving, rotated patch reproduces the benefit of the delay.

There were two separate problems in our earlier experiments.

* The [atlas](walking-atlas-obstruction.md) sent two ends of one short
  string to independent automata because their available logical exits
  differed. Assigning cells by physical check and patch lifetime puts
  D2352 and D3240 in the same cell. They cancel in all ten drift phases.
* Even on one shared array, a decoder that retires the old boundary too
  soon can still get the merge bit wrong. This second problem occurs on
  an isolated moving ZZ measurement. The following experiment changes
  only the decoder on the very same quantum circuit.

## Following one error

The two patches walk throughout. They join at comparison row 7 and split
at 147. Coordinates following the patches are constant along one check.
Take three consecutive signed time edges from rows 4 to 7 at check
(x, y) = (6, 0). Only the two endpoints are visible. At drift phase 5
the decoder does the following.

| Row | What happens | Upper levels join immediately | Upper levels join in stages |
|---:|---|---|---|
| 4 | The first endpoint arrives | A defect appears one step from the seam | Same |
| 6 | Both inner halves drift toward the seam | Old boundary absorbs it | Same |
| 7 | The second endpoint arrives as the patches join | The fine level sees the merged patch | Same |
| 16 | Next drift | The defect reaches the seam | Same |
| 17 | Its age reaches ten | Level 1 keeps the defect | Level 1 still has the old boundary and absorbs it |
| 27 | Level 1 would join on the delayed schedule | The defect is still present | Nothing remains |
| 177 | Level 2 splits on both schedules | The new boundary absorbs the survivor | Nothing remains |

Absorption at the old boundary toggles the ZZ frame. Absorption at the
new one leaves it unchanged. The two old-boundary contributions cancel
in the staged run, leaving the detector sign contribution, which is the
correct mask 1. The immediate join misses one toggle. Both runs in this
table delay the split and leave the top level untimed. Their names in
the trace are `early_join` and `no_cap`.

## What the paper prescribes

For a [condensing merge](https://arxiv.org/html/2609.11457v2#S8.SS2.SSS3)
the first seam outcomes initialize the seam frame, with previous
corrections included. Subsequent differences supply detectors.
Let Δₖ be the sum of the timeouts of the levels below k. In the
full-resolution construction the join reaches level k after MΔₖ
updates. Inner drift still points toward the seam. Each absorption there
while the old boundary is active contributes to its interpretation.

The normally untimed top level temporarily gets a timeout too. An
expiring defect on the seam contributes to the same parity through an
auxiliary absorbing boundary above the top. Expiry elsewhere raises a
rejection flag. After MΔ_K updates the decoder can commit the measurement
and the top is untimed again. In their [hierarchical design](https://arxiv.org/html/2609.11457v2#S8.SS3)
parents combine the children's seam parities as the join advances.
A second pulse collects the stabilizer parities between the seam and
the logical representatives.

The [split](https://arxiv.org/html/2609.11457v2#S8.SS2.SSS4) reaches
level k after Δₖ updates. If the physical join lasts D updates, that
level sees a joined interval of length D − (M − 1)Δₖ. A zero or negative
value means the isolated-operation schedules overlap in the wrong order.
The paper [assumes sufficient spacetime separation](https://arxiv.org/html/2609.11457v2#S8.SS2)
between surgeries. The timing problem is already visible with D = 7,
M = 2 and a first timeout of 10. Relative to the join, level 1 would
split at 17 and join at 20. Waiting longer to read the answer leaves
that ordering unchanged.

## What was tested

The [isolated experiment](../php/walk_lake_seam.py) uses three
full-resolution levels at distance seven. Each runs a synchronous
[local rule](../php/walk_ca.py) with one defect register and three
directional message fields per cell. A normal update is followed by
two extra movement steps. Timed levels prefer the younger signal.
Every tenth update shifts the two halves toward their boundaries.
The coordinates travel with the patches. A signed circuit calculation
provides the detector and exit contributions to the ZZ and two terminal
Z frame bits. This tests the correction to the measurement in one sector.
The raw measurement circuit and the parity collection pulses of §8.3
are outside this decoder model.

For a 140-round merge the timeouts are 10, 20 and 40. At M = 2 the
levels join at 7, 27 and 67. The commit boundary is 147. The levels
split at 147, 157 and 177. The 140 rounds are a control chosen to fit
those illustrative timeouts. This gives no lower bound on the required
duration.

| Decoder on the 140-round circuit | Wrong out of 2,480 strings | Wrong out of 150 early singletons | Wrong out of 150 late singletons |
|---|---:|---:|---:|
| All levels switch together | 24 | 150 | 0 |
| Only split is delayed | 24 | 150 | 0 |
| Both transitions staged, untimed top | 0 | 0 | 0 |
| Both transitions staged, temporary top absorber | 0 | 0 | 0 |

There were no rejections or pending defects in this table. The strings
are all 248 straight paths of three temporal circuit edges starting at
rows 4 through 8, each tested at ten drift phases. The singletons are
the 15 one-ended signatures on the inner boundary at row 8 and the
corresponding 15 at row 146, also at all ten phases. The [regression
test](../tests/test_walk_lake_route.py) checks each of these singletons.
Among all 43,727 projected single-fault signatures at each of phases 0
and 5, simultaneous transitions missed 98 and 64 respectively. The
staged rule passed both sets.

## When the temporary absorber matters

For a 42-round merge take timeouts 3, 6 and 12 and keep M = 2.
All three runs below use the same 15,503 projected signatures at all
ten phases. A projected signature is one distinct set of Z-check
detector changes and logical signs from the [circuit calculation](../php/walk_surgery_distance.py).
Each counts once per phase, regardless of its physical probability.

| Rule | Wrong answers / 155,030 | Rejections | Still pending |
|---|---:|---:|---:|
| Simultaneous | 802 | 0 | 0 |
| Staged transitions, untimed top | 20 | 0 | 0 |
| Staged transitions and temporary absorber | 0 | 0 | 0 |

The 20 wrong cases without the absorber are exactly the ones that used
it in the staged run. For example, at phase 2 a single signature fires
D764 and D859 in this circuit. Level 1 absorbs the first at row 11.
With a temporary absorber, the other expires on the seam at row 30
and contributes to the **old** parity. Without that absorber it waits
until row 58 and falls into the **new** boundary. All three rules were
also run against the 2,480 strings. There were 24, 0 and 0 wrong answers
respectively.

Reducing the timeouts can also be costly. With 28 rounds, timeouts
2, 4 and 8 and M = 2, the temporary absorber fixes 40 of the string
tests and all pass. On the single-fault scan, 21 of 11,471 signatures
in each of phases 0 and 5 time out **away** from the seam and are
rejected. Counting only wrong accepted answers would hide these failures.
With seven rounds, timeouts 1, 2 and 4 and M = 1, the staged rule misses
96 of the string tests. It gives 83 wrong accepted answers and 178
rejections in 10,846 single-fault checks over phases 0 and 5. These
are finite schedule tests. In particular M = 1 is a compression stress
test outside the paper's large-delay argument.

## What is running on the packed lap

The [second model](../php/walk_lake_route.py) takes both CSS sectors of
the entire distance-seven NARROW lap, with ideal incoming and outgoing
probes. It uses the original seven-round contacts and the spatial
[walking hierarchy](../php/walk_hierarchy.py). Here the purpose is to
test the physical addresses and the existing short schedule. It does
**not** implement the isolated protocol's distinct join and split delays
or its timed top.

* Each check is assigned a patch lifetime, sector and comoving cell.
  Reuse after destructive readout starts a separate lifetime.
  Joining two patches turns on neighbor links or a shared seam column
  depending on sector. The two staggered seam columns of the rotated
  circuit fold onto that column. The transverse connections get one
  extra local tick at split.
* An offline traversal checks that every internal edge label is the XOR
  of two endpoint labels. This succeeds on all six components of the
  30,960-detector circuit. Each hit contributes its label once. A defect
  reaching an absorbing face contributes that face's remaining label.
  This lets two defects annihilate even when their possible exits differ.
  The live cell update uses nearest neighbors and parent links. There is
  no online search. The compiler still stores a whole lap's geometry and
  the frame XOR reduction is idealized.
* Levels fire every 1, 2 and 4 comparisons, group cells by twos along
  both axes and allow two child cycles for transport. Their copies of the
  physical schedule lag by 0, 14 and 42 comparisons. Each delays the
  join and split equally, so a contact still lasts seven comparisons.
* The optional input stage buffers one comparison, cancels pairs along
  physical circuit edges in eleven disjoint-link phases, then absorbs
  remaining one-ended hits on the expiring row. The direct model sends
  hits directly to the fine level.

| NARROW front end | Wrong / 570,813 intact signatures at phase 0 | Reached level 1 | Reached level 2 | Wrong / 8,400 three-reset checks |
|---|---:|---:|---:|---:|
| Direct | 4,015 | 13,433 | 96 | 24 |
| One-row cancellation and absorption | 0 | 0 | 0 | 320 |

The [fault generator](../php/walk_lake_faults.py) keeps each distinct
intact Stim signature, including joint X and Z effects. The reset scan
uses 840 triples on two patches overlapping the first ZZ window at
ten fine-level drift phases. All reset cases resolve below level 1.
The original atlas witness passes under both rules. Neither scan leaves
a pending defect after the fixed drain. The single-fault success of the
one-row stage says nothing about the upper decoder, since it consumes
every one of those inputs itself.

The [spaced lap](walking-lake-overlap.md) brings the staged boundaries
and timed top to both moving sectors and tracks the first failing fault
and its absorption history. A single long ZZ test cannot
establish compatibility with rapid patch reuse, adaptive execution or a
constant-density hardware layout. The [box decoder](walking-box-decoder.md)
belongs to an earlier design. The [current two-ring RTL](walking-lake-spatial.md)
uses moving Lake decoder banks.

## Reproduction

From the repository root with the walking dependencies installed, run

```sh
python -m php.walk_lake_route_trials > docs/walk-lake-route.json
python -m unittest tests.test_walk_lake_faults tests.test_walk_lake_route
```

The report gives phase counts, traces, masks and examples. A pending
bit means a surviving defect or a charge in transit after the drain.
The bitsets in the simulator represent independent trials. Expected
logical masks are used only to score the outputs.
