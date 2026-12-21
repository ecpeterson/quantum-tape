# Can a bad local match hide in a good global solution?

[Source reduction](walking-lake-source-bound.md) · [Live certificate](../php/walk_lake_source_certificate.py) · [Adversarial tests](../tests/test_walk_lake_source_certificate.py)

**Yes, even with an approximation ratio tending to one.** An exact
minimum would have sufficed for the original proof. The adversary below
attacks a proposed weakening of that assumption. I found no such error
in PyMatching. The live source decoder now checks the actual correction,
so the proof need not assume anything about optimality at the fast
solver's effective floating-point or integer weights.

## A nearly optimal answer with the wrong T sign

Take the unit-cost source graph with open departure. In an ordinary
stationary extraction, put Z on each of the $d$ departing data idles of
the left column. The resulting internal X-check edges form a path
between the two spatial boundaries. Together they are silent and have
output label Z. Use a round away from either temporal boundary. The
first data idle alone gives one hit near the top boundary. The other
$d-1$ edges produce **the same hit and the opposite logical answer**.
Neither correction has a cycle.

Add $m$ unrelated report flips in another extraction, each with two
distinct endpoints. Keep their two comparison times disjoint from
the path. The direct solution has $m+1$ edges, minimum because there
are $2m+1$ hits. The wrong solution has $m+d-1$ edges, a ratio of

$$
  1+\frac{d-2}{m+1}.
$$

The [test](../tests/test_walk_lake_source_certificate.py) takes
$m=d^2-1$ and checks every label and endpoint on the actual projected
T graph at $d=11,13$, treating all its edges as unit cost. The ratio
is below $1+1/d$. Each wrong edge has a physical lift. The candidate
matches the syndrome, including every boundary parity required by
the decoder. Its only cost excess is in one physical component.

There is also a stochastic version, so the large background is not
itself a rare correlated fault assumption. Allow independent flips
of rate $p$ at those report positions and at the top data idle in
$\Theta(d)$ distinct other extraction rounds. Use the intact unit
graph and the indicated physical lifts for parallel choices. Interior
comparisons for different rounds are distinct. Each realized top
idle produces a singleton. With many singletons the hit lower
bound used above need not be tight.
For a uniform approximation guarantee use the lower bound $m$ for
the realized number of report flips, and upper bound the cost by
$m+2d$. Define a bad solver that recognizes this family, replaces
one present singleton with its complement whenever $m\ge d^{3/2}$
and otherwise solves exactly. Its worst-case ratio is at most
$1+2/\sqrt d$. At any fixed positive $p$, the probability of enough
reports and at least one singleton goes to one. In the bad case
the wrong logical sign survives with no departure syndrome. This
precludes deriving a uniform $O(p)$ mark rate from that global
guarantee. It does not predict the performance of an actual optimizer.

## The componentwise test

Let $C$ be the set of chosen edges after XOR reduction, $S$ the observed
internal syndrome and $\partial C$ its odd internal vertices. Every
edge must be present in the checked graph. We require $\partial C=S$
and derive the predictions by XORing the **labels of these edges**.
For an empty syndrome return no edges. Otherwise
[PyMatching supplies an edge list](https://pymatching.readthedocs.io/en/stable/api.html#pymatching.Matching.decode_to_edges_array).
The prediction never comes from a separate solve, since two minimum
answers can disagree on labels.

For each connected component $D$ of chosen edges, using **separate
boundary stubs**, try the elementary bound

$$
 |D|\le 8\,|S\cap V(D)|.
$$

The constant eight is a choice. If every component passes, adding
the actual fault nodes to form a component of the
[source proof](walking-lake-source-bound.md#component-argument)
can only merge whole chosen components. Each hit needs a physical
cause in that same component. Thus $k$ actual faults with at most
$h$ hits each pay for at most $8hk$ selected edges. A long
correction with few hits needs a different proof. Failure of this
test triggers verification and possible repair, never a source
rejection or a cutoff on pairing range.

## An integer certificate for long corrections

For this optimization only, identify boundary stubs with one vertex
$\bot$. Add $\bot$ to the terminal set $S$ if the syndrome is odd.
An edge subset with exactly these odd vertices is a $T$-join, where
$T$ denotes the augmented terminal set. The merged vertex is **never**
used to connect fault witnesses. The required parity there follows
from all internal parities.

Assign integer cost one to each proposed edge and five to each other
edge. Five allows slack above the preferred graph's nominal cost ratio
of four. No assumption about the proposal is needed. With an unusable
proposal all edges get equal cost. Find a minimum join and its
certificate. Keep the proposal if it passes the same certificate.
Otherwise check and use the replacement. For a verified answer,
replacing only one physical component by the comparison paths of its
$k$ actual faults is feasible and has cost $O(k)$. Global **exact**
optimality at these new bounded costs implies the componentwise bound.
The costs can depend on the observed syndrome and proposal, because
they are frozen during this comparison.

### Why the verifier suffices

Imagine subdividing each edge of cost $w$ into $2w$ unit segments.
A join uses either every segment of an edge or none, by evenness at
internal subdivision sites. It suffices to exhibit as many edge-disjoint
odd cuts as chosen segments. Any feasible join crosses each of these
cuts at least once, by summing the vertex parities inside the cut.

The certificate is one integer $a_v$ per original vertex. Check
$|a_u-a_v|\le w$ on every edge. Give the original endpoints heights
$2a_u,2a_v$ and interpolate along the subdivided path by going **up**
in unit steps to $a_u+a_v+w$ and then down to the other endpoint.
This takes exactly $2w$ steps, with either slope allowed to be empty.

At integer height $t$, form the connected components on vertices of
height at most $t$. Each segment crosses the cut of exactly one such
component at exactly one height, namely the lower endpoint's component
at its own height. Check that no component cut has two or more
chosen segments. Every cut having one must be odd since the answer
has boundary $T$. This is exactly the required packing. It proves
optimality by counting, even for labels supplied by an untrusted
optimizer. `verify_cuts` sorts edge peaks, merges the original endpoints
when each peak is reached and checks only the chosen segments at their
lower heights. This works because any path between original vertices
must traverse each subdivision it uses in full.

### Why a certificate exists

For completeness use Sebő's distance-component theorem as stated in
[Kita, Theorem 2.8](https://arxiv.org/pdf/2503.23973#page=2).
Apply it to each connected component of the subdivided graph, which
is bipartite since every old edge now has even length. For a minimum
join, negate the weights on its selected unit segments. There is no
negative simple circuit, since toggling one would improve the join.
For a root $r$, shortest signed **path** distances give height labels
whose sublevel components have at most one selected edge leaving
each. These are the cuts above.

Here is a way to compute those labels without a signed path algorithm.
Let $\tau(T)$ be the integer minimum cost before subdivision. For old
vertices take

$$
 a_v=\tau(T\mathbin{\triangle}\{r\}\mathbin{\triangle}\{v\})-\tau(T).
$$

Toggling a path proves one inequality. Conversely the symmetric
difference of the two optima decomposes into a path and circuits of
nonnegative signed cost. This proves equality with signed distance
after doubling. At a subdivision point $j$ steps from $u$ the
modified join must use the partial path from exactly one endpoint.
Removing that piece gives the lower bound by the smaller of
$2a_u+j$ and $2a_v+2w-j$. Toggling either piece gives the upper bound.
This is the peak interpolation used by the verifier.

Compute $\tau$ by taking shortest positive paths between terminals and
a [minimum-weight perfect pairing](https://networkx.org/documentation/stable/reference/algorithms/generated/networkx.algorithms.matching.min_weight_matching.html)
of that complete metric. Pair paths XOR to a join and a join
decomposes into pair paths and cycles, proving equality of the optima.
Choose $r\in T$. To find every $a_v$, pair the newly added $v$ with
one $x\in T\setminus\{r\}$ and minimize

$$
 \tau(T\setminus\{r,x\})+\operatorname{dist}(x,v)-\tau(T).
$$

A duplicate terminal can pair at distance zero. Thus there are at
most $|T|$ integer matching problems per nonempty connected component,
including the original one. A component without hits takes zero labels
and no edges. Integer and path arithmetic use ordinary Python integers.

## Scope

The certificate is about the returned edge set. It assumes the graph
and internal detector record are correct, the classical verifier runs
faithfully, and the integer algorithm can finish. If the second answer
also fails verification, the simulator raises an error instead of
publishing a frame. A correct integer solve always has a passing
certificate by the argument above. The construction is polynomial but
potentially very slow at high occupancy. There is no claim of a
constant latency or a small classical footprint. The two clocks that
matter for erosion and the Y launch are unchanged.

The [regressions](../tests/test_walk_lake_source_certificate.py) exercise
a 49-edge legitimate path, corrupt candidates, a failed fast solve,
exhaustive comparisons on a small graph including a closed component,
and 2,048 comparisons with the original batch predictions on T and Y
shots. These tests concern this source decoder alone. The walker
continues using the timed cellular automaton.
