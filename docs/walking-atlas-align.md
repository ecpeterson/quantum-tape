# Keeping the same meaning of an exit across gates

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

[Solver and audit](../php/walk_atlas_align.py) · [Edge counts by handoff](walk-atlas-align.json) · [Projection](../php/walk_parity_atlas.py)

A pending defect represents two ways its correction packet could finish. If the decoder has already applied a mask B and carries a difference mask M, a left exit adds nothing and a right exit adds M. A later Clifford gate transforms M. The two charts involved in a handoff also need to agree on **which completion is called left**.

The raw compiler ranks possible boundaries separately for each connected component. In the d = 5 transition CX0 → XC1, an outgoing edge from detector 10418 to incoming detector 25 carries mask 0. The old chart assigns base 64 and difference 64. The new one assigns base 0 and difference 192. Conjugating 64 through XC1 correctly gives 192. But applying the same conjugation to the old base gives 192 too. The sets of possible completions agree and their order is reversed. A lone short edge would ordinarily be consumed by the filter. This audit concerns the consistency of later decisions for surviving endpoints.

For each ordinary data port the solver imposes a neutral base at entry and matches the base at the adjacent outgoing detector to the signed edge leading into the port. A reversal exchanges B with B XOR M and reflects the grid column x to d − x. All sites in that chart use the same choice. The solver raises an error on incompatible constraints. The table is compiled without samples and the live decoder retains its ordinary Pauli transfer rule.

For a signed edge E across a handoff let F be the successor's Pauli update. Whenever F(M) equals the new nonzero difference M′, the audit checks both equalities.

~~~
F(B XOR E)       = B′
F(B XOR M XOR E) = B′ XOR M′
~~~

The 17 resident handoffs give the following counts. A failing edge is counted once even when both choices disagree.

| d | Ordinary data edges with common nonzero difference | Other data edges | Disagreements before | After |
|---:|---:|---:|---:|---:|
| 5 | 4,340 | 490 | 105 | 0 |
| 7 | 9,548 | 1,078 | 231 | 0 |

The three ordinary reversals at both sizes are chart 64 in CX0 and charts 6 and 64 in XC1. The running T decision example through SWAP3 is unchanged.

## The mixed Y dock

The Y state is prepared before the machine knows whether to consume it. Its remaining sign uses mask 8192. Consumption by S maps this sign to the Z frame of data slot 4, mask 512. DUMP discards it. The solver can therefore use the static S input as a reference for the outgoing Y chart, independent of the eventual branch. For each edge where F(M) = M′ = 512, it evaluates the first equality above and orders the two Y completions to agree with it. The second equality follows by linearity. The constraints all require a reversal of chart 8192 in WAIT+Y. This counts as a fourth reversal at each size.

| d | Dock branch | Common nonzero difference | Other dock edges | Disagreements before | After |
|---:|---|---:|---:|---:|---:|
| 5 | S | 21 | 60 | 21 | 0 |
| 5 | DUMP | 0 | 81 | – | – |
| 7 | S | 44 | 127 | 44 | 0 |
| 7 | DUMP | 0 | 171 | – | – |

The combined comparison covers 4,361 edges at distance five and 9,592 edges at seven. These checks concern the selected signed detector edges in the graph model. A transition with a vanishing or different difference mask falls outside the two-choice comparison. At the Y dock this excludes every DUMP edge and most S edges. The audit does not show that a chart preserves every possible path through a three-boundary component, or that the decoder chooses the correct completion.

## Does any completion still agree on the remaining edges?

For every edge outside the two-choice comparison, the audit forms the old set {F(B XOR E), F(B XOR M XOR E)} and the new set {B′, B′ XOR M′}. Either set can have just one element. An edge passes this weaker check if at least one packet occurs in both sets. Reversing a chart preserves its set, so an empty intersection cannot be fixed by reordering the sides.

The table gives the number with nonempty intersection divided by all edges in each class. **Single** means the old chart already had just one completion. **Erased** means the successor maps two old completions to one. The destination column describes the number of choices available at the receiving detector.

| Handoff | Source | Destination | d = 5 | d = 7 |
|---|---|---|---:|---:|
| Data at INIT → CX0 | Single | Two | 175 / 175 | 385 / 385 |
| Data at CHECK and REJECT entry | Erased | One | 315 / 315 | 693 / 693 |
| Y dock → S | Single | Two | **22 / 36** | **45 / 78** |
| Y dock → S | Two, different nonzero differences | Two | 24 / 24 | 49 / 49 |
| Y dock → DUMP | Erased | One | 45 / 45 | 93 / 93 |
| Y dock → DUMP | Single | One | 36 / 36 | 78 / 78 |

At d = 7 there are 9,592 edges passing the two-choice test, 1,343 additional edges with a shared raw packet, and 33 with no common raw packet. At d = 5 the counts are 4,361, 617 and 14. Every disjoint case is a single-to-binary transition at the S dock. For example, at d = 7, WAIT+Y detector 27057 has base and difference zero. Its edge into S detector 243 has mask 8192. Transport through S gives the packet {512}, while the receiving chart permits {0, 1024}. This raw discrepancy survives any change of orientation.

## Which packets give the same frame update?

When retiring **S**, the [software controller](../php/walk_logical.py) and [frame RTL](../rtl/walk_frame.sv) XOR packet bits 9 (Z₄) and 10 (S measurement a) into the same outgoing Z₄ frame bit. Holding all other inputs fixed, a correction on either bit has the same effect. The audit therefore repeats the intersection test on raw disjoint edges after folding bit 10 into bit 9 by XOR and clearing bit 10. It preserves all other fields. This rule applies only to S. In particular, T uses bit 10 to choose whether to consume the Y state.

All 14 disjoint edges at d = 5 and all 33 at d = 7 have exactly the raw sets in the example above. After folding, the sets are {512} and {0, 512}. Thus **4,992 of 4,992** edges at d = 5 and **10,968 of 10,968** at d = 7 allow at least one pair of completions that agree in the controller. The receiving choice 0 still disagrees in the example. The audit establishes neither that the decoder will choose 512 nor that choices on different edges fit together into a consistent correction.

These counts use one copy of each distinct resident handoff. The short filter normally removes an isolated edge before projection. These local checks alone say nothing about the sampled logical failure rate.

Use the walking environment with its Y-source circuits available.

~~~sh
python -m php.walk_atlas_align > docs/walk-atlas-align.json
python -m unittest tests.test_walk_atlas_align
~~~
