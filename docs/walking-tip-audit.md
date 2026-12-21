# The parked T input needs a wedge

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

[Audit code](../php/walk_tip_audit.py) · [Complete counts](walk-tip-audit.json) · [Tests](../tests/test_walk_tip_audit.py) · [Existing preparation](../php/walk_inject.py)

The original 35-lap machine grows each T resource from a single corner qubit. Its **entire top data row is vulnerable to silent phase errors at initialization**. Even perfect decoding cannot turn that row into a single noisy input with a distance-independent small error rate. Changing a triangle of local reset bases and the associated first comparisons repairs this particular obstruction.

The [live two-ring T launcher](../php/walk_lake_sources.py) now uses the inclusive wedge below. The older 35-lap circuit and its audit data remain historical controls. The [source argument](walking-lake-source-bound.md) explains how the wedge enters the bound for the live machine.

The change preserved the [CCZ record](walk-lake-sequence.json) and the 62 [signed parity runs](walk-lake-program.json). Re-recording the two-ring viewer changed only T-internal detector numbers. To recover the old numbering, subtract three from each `internal` index at zero-based source positions 8 and 20 in the direct run and 4, 18 and 36 in the retry run. Both handoff variants inherit the direct run's source records. The decoder edges, decisions, results and variant deltas were unchanged.

## Counterexample for every odd distance

Number data sites by column and row `(i,j)` from 0 to d−1. Leave the raw T at (0,0). In the original preparation all other sites on row 0 start in |+⟩ and every lower row starts in |0⟩. The resource's logical X is the top row, its logical Z the left column. On the prepared state these restrict to the seed X and Z.

Allow only independent Z errors of probability p on the d−1 nonseed top-row resets. This restricted noise model satisfies the local stochastic condition at rate p. No initially deterministic X check sees them. Subsequent extractions repeat the new signs. A single such error flips the logical X sign, which the injection transmits to the Z frame of D4, packet bit 9. It leaves the T branch sign unchanged.

Even retaining every random first measurement gives no extra information. Take any nonempty product of the X checks. In the greatest selected check-center row r, the selected X checks have disjoint, nonempty footprints on data row r. Here r ≥ 1 since the upper-edge checks are Z. No earlier row touches that footprint. Multiplication by Z checks can change X to Y there, leaving zero expectation in |0⟩. Thus all joint moments containing X checks vanish. The remaining moments are purely Z and insensitive to the faults. The full first-round outcome distribution is independent of the hidden parity.

For each observed syndrome the projection onto that stabilizer sector commutes with both logical operators. Their restrictions to the input are still the seed X and Z, apart from the hidden sign on X. Consequently the conditional encoded state has an unknown logical Z of probability

\[
q_d=\tfrac12\bigl[1-(1-2p)^{d-1}\bigr].
\]

For fixed 0 < p < 1/2 this tends to 1/2. With all other operations perfect and the normal ideal frame convention, the 15 independent phase flips approach a uniform binary vector. The [15 parity masks](walking-factory.md#the-loop-is-the-routing-algorithm) span five bits. Four independent check bits therefore accept 1/16 of attempts in the limit and the remaining Z bit is unbiased even on acceptance. Postselecting the distillation checks alone does not rescue the growing row.

Even redesigning the classical processing of those records cannot produce asymptotically perfect magic at constant yield from these same 15 resources. For each known initial syndrome the resource is a mixture of the orthogonal states T and ZT, at trace distance |1−2p|^(d−1)/2 from the maximally mixed logical qubit. Substituting maximally mixed inputs one at a time changes the complete output including all classical flags by trace distance at most 15 times this quantity. This uses contractivity and also works for a sequential adaptive circuit. With those substitutions all available states and operations are stabilizer preparations, Clifford gates, Pauli measurements and classical feedforward. Even a postselected one-qubit output is a mixture of stabilizer states. Its fidelity with T is at most (1+1/√2)/2 by maximizing the overlap over the six Pauli eigenstates. At acceptance bounded away from zero the change in conditional fidelity from the substitutions vanishes. This upper bound applies to arbitrary such processing. The specific 1/2 limiting error and 1/16 yield above describe the resident protocol.

## Inclusive diagonal preparation

Use |+⟩ on i ≥ j except the seed, and |0⟩ on i < j. This changes neither the initial representatives nor the Clifford layers after reset. Measure the same stabilizers. On the first stationary extraction compare each check whose data all start in the matching basis. Continue ordinary comparisons thereafter. The opposite treatment of the diagonal, |+⟩ only on i > j, is also included below.

There is a local statement for arbitrary Pauli fault sets **confined to the stationary resource with at least one clean stationary extraction after them**. Suppose the detectors from that interval all vanish. Write E for the net Pauli on data at the clean extraction relative to the fault-free Pauli frame. The stationary circuit is a nondemolition stabilizer extraction. Preexisting data X can spread to Z-check targets only and preexisting data Z to X-check controls only. Neither propagates onward through those gates onto other data. A new ancilla fault can affect its own neighboring data, so the support of E lies within a constant enlargement of the faulty region. Agreement of all initially deterministic comparisons forces E to commute with each initially deterministic check. The stationary logical flows require no measurement byproducts.

Multiplying the original representatives by all the initially deterministic checks of their own type gives

\[
X_{\rm top}\,\prod X_{\rm det}=\prod_{i=0}^{d-1}X_{i,i},
\qquad
Z_{\rm left}\,\prod Z_{\rm det}= Z_{0,0}\prod_{i=0}^{d-2} Z_{i,i+1}.
\]

To see the first identity, number check centers by integer lattice corners from 0 through d. In each center row r = 1,…,d−1 the deterministic X centers have columns r+1, r+3, … through d when present. Their footprints partition the suffix i ≥ r of data rows r−1 and r. The suffixes cancel except for the diagonal and the original top line. In each center column c = 1,…,d−2, deterministic Z centers have rows c+2, c+4, … through d when present. Their footprints cover j ≥ c+1 on data columns c−1 and c, giving the second identity.

A syndrome-free E that changes the X sign must therefore touch both the top and the diagonal. A change to the Z sign requires both the left column and the seed or first subdiagonal. In either case a set of spatial diameter R can act nontrivially only within distance O(R+1) of the corner. If the first extraction was clean too, comparisons with that clean baseline force E to commute with **all** checks. A logical error then needs support spanning the patch, since each row and each column supplies a parallel representative. Thus a small stationary fault set changing the injected resource must also reach the initial round.

This argument controls the stationary input region. See the [interface proof](walking-cleaning.md#parked-t) for faults extending into the moving merge. Correcting visible syndromes requires a separate [decoder argument](walking-box-decoder.md).

## Intact fault audit

The audit starts from the physical lap including its input and output comparison ports. It retains each complete simultaneous detector and observable flip pattern from Stim with decomposition disabled. A silent Pauli has no detector and a nonzero logical label. An ambiguous group is one **nonempty** detector pattern permitting at least two logical labels at single-fault order. The JSON also counts pairs of Pauli alternatives at distinct circuit locations that cancel such a pattern and leave a nonzero XOR. Pair counts exclude combinations of individually silent faults. No probability weights enter the counts.

| Preparation | d | Silent Paulis | Silent nonseed top resets | Ambiguous groups | Max radius, silent / ambiguous |
|---|---:|---:|---:|---:|---:|
| Top row | 5 | 51 | 4 | 29 | 8 / 9 |
| Top row | 7 | 67 | 6 | 43 | 12 / 13 |
| Top row | 9 | 83 | 8 | 57 | 16 / 17 |
| Strict wedge i > j | 5, 7, 9 | 36 | 2 | 18 | 4 / 8 |
| Inclusive wedge i ≥ j | 5, 7, 9 | 18 | 0 | 11 | 2 / 6 |

Radii are maximum Chebyshev distances in the lab's integer coordinates from the physical seed to any target of the noisy instruction, including the second wire of a two-qubit location. Neighboring data sites are two units apart. Silent alternatives occur through elementary tick 5 and ambiguous alternatives through tick 11. Every silent mask and every ambiguous XOR lies in {512, 1024, 1536}, affecting the resource's phase, injection parity or both. The inclusive wedge leaves 3, 12 and 3 silent alternatives respectively. It still needs distillation.

The T-only audit runs at all three distances. The bundled Y source permits the full T+Y variants at 5 and 7, with the same ambiguity and silent counts. The circuit audit alone covers one and two faulty locations. The stationary argument above supplies the independent geometric reason for preferring the inclusive wedge.

~~~sh
python -m php.walk_tip_audit > docs/walk-tip-audit.json
python -m unittest tests.test_walk_tip_audit
~~~
