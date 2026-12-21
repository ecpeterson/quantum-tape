# From open source matching to walking errors

[Adaptive bound](walking-lake-adaptive.md) · [Launch circuit](../php/walk_lake_sources.py) · [Graph check](../php/walk_lake_source_check.py) · [Tests](../tests/test_walk_lake_sources.py)

The decoder inside each source uses matching on **internal detectors
only**. The launch leaves a signed open port. A decoder that guesses
the wrong output checks can create errors for the walking hierarchy.
A probability bound on the logical sign of a source with a closed
output face would miss this effect.

The live compiler checks its preferred weighted graph once on
construction. If the projection fails or the graph fails a sufficient
test, it warns and uses a [unit-cost graph](../php/walk_lake_source_graph.py)
made from intact circuit responses. Both routes support the component
argument below. [Physical gate propagation](../php/walk_lake_source_response.py)
supplies the permitted responses independently of the detector model.
The [correction certificate](walking-lake-matching-review.md) checks the
actual edge set before using any of its labels. This removes two
assumptions about library behavior, concerning the completeness of the
decomposed graph and the optimality of the fast solver. The remaining
inputs include the signed circuit identities and faithful classical
verification.

## What must be reproduced at the departure

For `SourceShot` XOR the raw and predicted bits. An equivalent Pauli
$E$ on departing data must have check syndrome `checks`, and its
intersections with the left Z and top X representatives must give
`x,z`. For Y only the XOR of the intersections matters. For T also
allow a separate logical Pauli mark. Inserting $E$ at the start of
the first walking comparison is then exactly the same signed input
to `Channel.source`. For Y, changing both representatives' signs
together adds a stabilizer of the prepared state. The
[packet check](../php/walk_lake_flow_check.py) verifies that only the
product is consumed.

These output checks are discrepancies between the last extraction
and an ideal cut probe used in the simulation. The probe cancels
against the first walking comparison by the ordinary strip identity.
The source matcher never observes it. Later walker faults superpose
by linearity. No clean round is inserted into the running computer.

## Graph hypotheses

Assume local stochastic Pauli circuit noise of strength $p$, including
the source and ordinary walk in the same model. Allow independent
or jointly bounded raw input marks as a separate contribution if
desired. Use the signed stationary CSS identities, the
[inclusive T wedge](walking-tip-audit.md#inclusive-diagonal-preparation)
and the [local Y transition](walking-y-scaling.md). Each elementary
fault has bounded spacetime support on the detector comparisons,
even if it contributes to a logical sign. The number of elementary
locations in a constant-radius neighborhood is bounded. Retain a
two-qubit fault as one cause, including effects on both sectors.

On the final projected matching graph require the following with
distance-independent constants.

1. Every selectable edge has a local lift. Its internal endpoints,
   predicted departure checks **and** predicted Pauli signs together
   are realized by an intact elementary circuit fault or a bounded
   local sum. A one-ended edge has its own local boundary stub.
2. Each elementary fault with internal hits has a bounded-cost
   comparison chain with those endpoints. The weighted graph check requires at most
   four hits, partitionable into graph edges and singletons ending
   on the boundary. Its output labels can be arbitrary.
3. The selected chain has the observed syndrome and admits the
   componentwise size bound in the [matching review](walking-lake-matching-review.md).
   A global approximation ratio tending to one is insufficient.

The [physical response calculation](../php/walk_lake_source_response.py)
propagates the detectors, probe and logical signs backwards as sparse
XOR sets through the actual Clifford gates. At each channel it emits
the individual Pauli responses, including all 15 nonidentity products
at a two-qubit location. A silent seed strike needs no edge. The
[launch review](walking-lake-launch-review.md#checking-the-physical-response-model)
checks equality with the undecomposed detector model at several sizes
and supplies an independent set of Y sign representatives.

[`check_graph`](../php/walk_lake_source_graph.py) checks the stronger
single-fault lift against those physical responses **after** PyMatching
has combined parallel edges. It checks the induced comparison chains
and a maximum cost ratio of four on the exported graph. A mutation
of just one edge's predicted port label fails. The support test enables every ordinary noise channel
at fixed positive rates, including occupied idles. The weights of
the preferred graph still use the requested simulation rates. The
[command](../php/walk_lake_source_check.py) audits that graph directly,
so an unexpected switch cannot make the test pass. With `--reference`
it applies the same stronger finite test to the alternative.

~~~sh
python -m php.walk_lake_source_check 3 5 7 9 13 --p 0.001
python -m php.walk_lake_source_check 3 5 7 9 13 --reference
python -m php.walk_lake_source_check 7 17 19 --p 2e-6
~~~

For the last command, with occupied idle rate $p/10$,

| $d$ | T edges | Y edges | Largest internal hit count | Largest ratio over the two graphs |
|---:|---:|---:|---:|---:|
| 7 | 1,691 | 1,971 | 4 | 1.549 |
| 17 | 27,326 | 29,026 | 4 | 1.549 |
| 19 | 38,465 | 40,593 | 4 | 1.549 |

The ratio column rounds upward. The weight check is retained as a
graph quality check. The proof uses the checked edge count or the
separate integer certificate, independent of the fast solver's rounding.

## A graph that admits comparisons by construction

Project each **undecomposed** elementary response to its internal
detectors. For each distinct nonempty support of size one or two keep
one complete record of its output labels and install a unit-cost edge.
A singleton ends at the boundary. If there are parallel responses
with unequal labels, any one is a valid local lift. This is the whole
[alternative builder](../php/walk_lake_source_graph.py). A response
with three or more hits contributes no edge directly.

To see why matching is nevertheless feasible, propagate a fault
through the remainder of its extraction, startup or transition.
At that cut it is a bounded set of flipped reports and single-data
X and Z Paulis. Each generator has at most two internal hits.

* A report in an ordinary extraction changes at most its incoming
  and outgoing comparisons. A missing comparison at initialization
  only shortens this list. An old Y meter can have its successor
  in the P comparisons. A transition report enters exactly one P
  and one Q product.
* A data X or Z on a CSS cut changes at most two checks in the next
  comparison, after which the new values repeat. The old Y code has
  the same incidence bound and ordinary propagation property. The
  last old data error enters P, then a clean transition cancels its
  Q and logical discrepancies. A new data error just after the
  transition is already on a CSS cut.
* These generators occur among the physical responses. Each measurement
  has report noise. At a round boundary each surviving data site has
  a last gate or an occupied idle with Pauli support on that site
  alone. If the last operation is a reset, a component stabilizing
  the reset has zero effect. The open T input precedes the entire
  first extraction. Its independent logical fault is accounted for
  separately.

XOR the corresponding edges, ignoring generators with zero internal
support. The comparison has the original syndrome. Its labels are
irrelevant. Intermediate endpoints can cancel, so it can use short
paths through other detectors. The size and diameter are bounded by
the constant depth and range of a single source round. This proof
requires neither an induced pairing nor a four-hit maximum for an
arbitrary intact fault. In particular there is a uniform constant for
the alternative even if the stronger finite test were to fail.
Every internal detector participates in a report comparison, so
the graph contains all detector indices.

For either graph an empty syndrome uses zero edges. The normal path
for nonempty syndrome does one matching solve and checks the selected
components. A long or invalid proposal can trigger a more expensive
integer calculation. Support enumeration is a compilation cost. The reference graph
may have different finite-distance performance. At $d=7$ it has
1,919 T and 2,161 Y edges. The [tests](../tests/test_walk_lake_sources.py)
force a damaged predicted label and separately force the alternative
through a noisy rejection and successful retry.

## Component argument

Draw a node for each actual faulty location with all its hits, and
a node for each selected edge. Connect nodes sharing an internal
detector. Do **not** join distant edges via a common fictitious
boundary vertex. Faults with no internal hits stand alone. These
objects have bounded degree and local incidence. Each component is
silent on the internal detectors, since matching reproduces their
syndrome and all contributions at a detector lie in the same component.

Consider a component with $k$ faulty locations. On the short-component
path each selected component uses at most eight edges per internal hit.
Summing the check gives $O(k)$ edges since each hit has a physical
cause in this same component. On the long path the returned correction
is certified minimum for fixed integer costs between one and five.
Replace its chosen edges in this component by the XOR of the $k$
comparison chains. This is a feasible global correction. Any overlap
with the remainder cancels and can only decrease the comparison cost.
Optimality bounds the cost of the selected edges in the component by
that of the replacement. Again there are $O(k)$ selected edges.
Neither path allows a component consisting solely of selected edges.

Lifting the selected edges makes
the signed residual an internally silent physical sum of size and
diameter $O(k)$, connected after a constant enlargement. For a
one-ended edge its one real endpoint anchors the lift. No bound on
how far the solver looked to choose an edge is required.

Fix a small constant $\lambda$ so all spans below for $k<\lambda d$
are shorter than the stationary CSS suffix and the cleaning margins.
Use the following cases on the **lifted component alone**. A clean
round in this argument means a round outside that sum, even if other
components of the real run have faults there.

* **Touches departure.** Include in this case every component whose
  last affected extraction or data can contribute to a departure
  discrepancy. A small such component lies entirely in the stationary
  CSS suffix. There is a clean preceding comparison there. Silence
  forces all measured check differences after that baseline to be
  zero. Hence the residual departure syndrome is just that of the
  final data Pauli. An existing stationary data Pauli persists
  without spreading to other data in later extractions. Each new
  fault adds bounded data support, so the final Pauli has **weight**
  $O(k)$, even though a box enclosing it could have area $O(k^2)$.
  Its low-line signs give the residual frame. The same reasoning
  applies to a fault on the last occupied idle.
* **T with a clean extraction afterwards.** The subsequent comparison
  chain has no departure discrepancy. If there was a clean initial
  baseline too, a silent effect commutes with every check and can be
  removed by choosing parallel representatives outside the box.
  Otherwise multiply the top line by the deterministic X checks to
  obtain the diagonal. Multiply the left line by the deterministic
  Z checks to obtain the seed and first subdiagonal. A nonzero sign
  must reach both corresponding representatives. Thus the component
  lies within $O(k)$ of the initial corner in space **and time**.
  Charge one raw mark at this launch.
* **Y with a clean extraction afterwards.** A clean transition fixes
  the new checks and Y relative to the reported signs for arbitrary
  input. A small component meeting the transition has a clean old
  comparison before it. By the [P and Q identities](walking-y-scaling.md)
  the transition record changes that survive the P comparisons come
  in adjacent pairs on the anti-diagonal. A pair at $a$ changes the
  shifted Y sign by $1+[d-a\le r]+[a\le c]$ modulo two. Choose the
  row $r$ and column $c$ on opposite sides as in the cleaning argument,
  avoiding the local output errors and canceling every pair. Carry
  those lines through the stationary suffix. At the subsequent clean
  extraction the comparisons permit the shift back. Thus the source
  contributes no residual Y sign.

A box missing the departure has a clean final extraction in the
isolated history. A box containing the transition and extending
to departure would violate the diameter bound. The actual Y launch
reserves $\lceil d/2\rceil$ stationary CSS rounds for this separation.
T uses $d+1$ stationary rounds. The
[explicit attack](walking-lake-launch-review.md#the-attack) costs
$2L+3$ faults with $L$ Y suffix rounds and fails the actual consumer.
The [closed Y distance argument](walking-lake-launch-review.md#a-family-of-y-sign-representatives)
also gives a proof of the projection without requiring connectedness
until the stochastic counting step.

## Counting the remaining errors

A bounded-degree connected set of size $O(k)$ rooted at a specified
cell has at most $C^k$ choices, by counting bounded-length depth-first
traversals and local node types. Include in the connected set the
short paths from lifts to detector endpoints. The temporal projections
of departing data errors to the final cut can be connected with a
single $O(k)$ path from the component to **one** specified departing
site. For that count it suffices that the root is within $O(k)$ of
the component. The polynomial number of possible offsets is absorbed
in $C^k$. The construction need never draw a length-$k$ path for
each output site.

* A component with $k\ge\lambda d$ anywhere in any launch costs
  at most $O(A d^3)\sum_{k\ge\lambda d}(Cp)^k$. Put this in $b$.
* For a specified T launch with a mark the root is the initial corner.
  Summing from $k=1$ gives $O(p)$. For several specified launches
  the witnesses occupy distinct physical slots. The same enumeration
  gives $q^m$ for $m$ specified launches with $q=O(p)$.
* For $n$ specified nonidentity outgoing Pauli sites, root one
  contributing component at the first still uncovered site in
  a fixed order. Record the entire lifted component, remove every
  specified site it covers and repeat. Each component covers at
  most $C_1 k$ sites. Selected components from the actual witness
  have disjoint sets of real faults. For $K$ total faults there are
  at most $2^K$ ordered compositions of their sizes, and at most
  $C^K$ choices of their contents. The next root is determined by
  the previous choices. Sum from $K\ge n/C_1$. Include designated
  walking faults as singleton witnesses in the same union bound.
  This gives joint strength $\rho=O(p^{1/C_1})$ after increasing
  constants.

A correction lift counts toward the size of the animal but costs
no extra random fault. Use the local stochastic hypothesis once
on the union of **real** locations. Pre-index the possible launches
as in the [adaptive argument](walking-lake-adaptive.md#5-continuing-noise-and-the-probability-bound).
The union bounds do not select clean actual rounds or condition on
matching or delivery. Together the estimates give the desired source
reduction if the hypotheses hold uniformly. The exponent for $\rho$
is deliberately crude.
