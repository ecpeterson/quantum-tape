# Fault tolerance of the walking double tape

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

[Resident 35-lap circuit](walking-signed-rtl.md) · [Exact calculations](walk-factory-theory.json) · [Revised circuit audit](walking-port-rank.md) · [Proof for a proposed decoder](walking-local-lift.md)

**The factory as built cannot have the desired scaling.** Its T preparation spreads one raw input's vulnerability along an entire row. Even perfect decoding leaves an input whose phase becomes a fair coin at large distance under an allowed noise model. Separately, the decoder can tear apart an ordinary three-reset error at a surgery. Both failures occur with ideal classical circuitry and unlimited classical speed.

For the **revised** factory see the [multiscale box argument](walking-box-decoder.md). It combines a local correctability proof for the revised circuit with a different hierarchical decoder. For the original walking automaton itself we obtain a computer-assisted circuit-level threshold argument on a single closed memory with the actual factor-two grids, promotion age ten and walking filter.

| Part | Result | Scope |
|---|---|---|
| Walking memory | [Stretched-exponential upper bound](walking-threshold.md) | Closed Z sign, local stochastic circuit faults, faithful classical steps |
| Existing T preparation | [All-distance counterexample](walking-tip-audit.md) | No faulty seed, no other noise needed |
| Existing chart projection | [Three actual reset faults](walking-atlas-obstruction.md) | d = 5, 7, 9, 11 on all three routes. Scaling argument conditional on the local stencil |
| Diagonal preparation | [Cleaning argument](walking-tip-audit.md#inclusive-diagonal-preparation) | Stationary initial region followed by a clean extraction |
| Revised factory | [Local correctability](walking-cleaning.md) and [box decoder](walking-box-decoder.md) | Large odd distances, faithful and sufficiently fast classical processing, ideal final scoring |
| Receiver | [Another encoded T and adaptive S](walking-consumption.md) | Terminal X statistic without an ideal end probe |
| Handoffs | [Finite binary rank check](walking-port-rank.md) | All 11 output-path templates and 13 joins, d = 5 and 7, specified windows |
| Classical system | [Data dependencies](walking-causal-support.md) and [reliability bounds](walking-control-bound.md) | Separate scheduling, connectivity and noise assumptions |

The deployed RTL, recorded traces and production reset bases are unchanged. The audit circuit is an offline variant.

## What has to scale

A single stage of 15-to-1 distillation with imperfect raw inputs has a residual error even with perfect logical gates. A reasonable target is a probability of *additional* logical failure tending to zero with distance, plus the damage explainable by a bounded number of exposed raw inputs, each with a small distance-independent effective noise strength. We bound the probability of acceptance times output infidelity, then divide by acceptance. This includes partially wrong rotations. Counting every wrong S as a lost output can be quite misleading.

Throughout the quantum analysis, for any specified set of k physical locations the probability all fail is at most pᵏ. A failed gate can apply a correlated Pauli on its targets. The definition allows many sites to be noiseless. Consequently a counterexample on selected sites defeats a uniform bound of this type. It does not by itself estimate failure under homogeneous independent depolarization. All recorded timing is in comparison steps except where physical ticks are named.

## The first obstruction persists with a perfect seed

The [original initialization](../php/walk_inject.py) prepares the other d−1 sites of the top row in the X basis. A Z flip at any one of these resets changes the encoded phase. Even the full distribution of random first-check results is independent of these flips, as shown by the [stabilizer argument](walking-tip-audit.md#counterexample-for-every-odd-distance). Give just these locations independent Z faults at rate p. Write a = (1−2p)^(d−1). The phase error per resource is q = (1−a)/2.

Here the accepted answer can be computed at every d. The four-bit check columns are all 15 nonzero binary vectors. Every nonzero linear combination of checks has weight eight. For zero check syndrome the output phase flip equals the parity of all 15 input flips, since each five-bit mask has odd weight. Expand the zero-syndrome indicator in its 16 characters. The trivial character gives 1, and multiplying by the total error parity complements each selected subset. This gives

\[
 P(A)=\frac{1+15a^8}{16},\qquad
 P(A)(1-2P(Z_0\mid A))=\frac{a^{15}+15a^7}{16}.
\]

The [exact evaluation](../php/walk_factory_theory.py) for p = 0.001, with **only those resets noisy**, is

| d | Input phase error | Acceptance | Error given acceptance |
|---:|---:|---:|---:|
| 7 | 0.00597 | 0.91410 | 0.00000758 |
| 31 | 0.02915 | 0.64233 | 0.000950 |
| 101 | 0.09072 | 0.25147 | 0.03482 |
| 501 | 0.31624 | 0.06281 | 0.49324 |
| Limit | 1/2 | 1/16 | 1/2 |

The limit has accepted error mass 1/32 at every fixed 0 < p < 1/2. A constant-rate distillation guarantee with an arbitrarily small raw error term cannot survive this. The all-distance statement concerns the preparation and logical protocol with otherwise perfect operations. The repository ships finite Y sources.

The proposed change is to prepare the inclusive triangle i ≥ j in the X basis except for the seed and the rest in the Z basis, then change the first deterministic comparisons accordingly. It leaves the subsequent Clifford gates alone. In the [intact circuit audit](walking-tip-audit.md#intact-fault-audit) the number of silent Pauli alternatives at d = 5, 7, 9 changes from 51, 67, 83 to 18 at each distance. The surviving exceptions are near the exposed corner. The stationary proof uses two representatives of each logical operator that meet there.

## What survives of the automaton

The [hierarchical memory theorem of Selub, Bhardwaj and Lake, §7.4](https://arxiv.org/pdf/2609.11457v2#page=88) is an existence result for a suitable choice of parameters. Their [surgery argument, §8.2](https://arxiv.org/pdf/2609.11457v2#page=95) assumes surgery operations separated by a sufficiently large multiple of the linear size and uses special treatment of the absorbing interface. Our tightly scheduled multiway route and our two-choice assignment need their own argument.

For the fixed chart, the [isolated-cluster proof](walking-hierarchy-eroder.md) bounds the motion of the charge and its attracting messages, including split phases, two-stage pipes and partial parent cells. The final case reduces to every even subset of a four-column, two-row, two-tick intake. All 2,293,760 placements, phases and subsets checked cleared with no promotion. The [physical circuit proof](walking-memory-locality.md) derives boundary parities from local Clifford flows and bounds a gate's detector radius by eight. The [background-noise proof](walking-threshold.md) then separates the spacetime intakes of clusters at a sparse subsequence of levels. For M possible faulty locations it gives, for sufficiently small fixed p,

\[
 P(\text{wrong closed Z sign}) \le M\exp[-\Omega(d^{1/33})].
\]

The exponent and constants are loose proof parameters. This result is about a closed memory with known input and destructive readout. The decoder can continually ingest new planes during the run. A time bound for clearing the last plane by itself would not prove this result.

## Which mistakes matter

Use the actual [35-lap program](../php/walk_program.py) with the folded 14-bit [instrument columns](../php/walk_faults.py). In the [exact binary reduction](../php/walk_factory_theory.py) a packet is the XOR discrepancy between the physical signs and the controller's inference. Fix the 15 installed branch bits J. A missed correction can change a quantum amplitude, so the calculation keeps track of the discrepancy through the Born measurement.

Let Pᵢ be the support of the i-th T rotation in the original five inputs. The repeated route sends (a,b,c,d,e) to (a,c,d,e,a+b+c) in binary coordinates. It returns to the identity after 15 applications. The [tour](../php/walk_program.py) yields exactly the odd five-bit masks except 1. For computational input x put uᵢ(x) = Pᵢ · x mod 2. The ideal accumulated eighth-root exponent is −x₀ mod 8. Indeed for x₀ = 0 either zero or eight parities are one. For x₀ = 1 complement the other four coordinates using the odd weight of Pᵢ. Seven parities are one unless all four original coordinates are one, in which case all fifteen are one. Both counts are seven modulo eight.

There are 21 binary error coordinates before taking a quotient.

* Bᵢ is the true T direction aᵢ XOR the installed Jᵢ. This includes the entering X₄ discrepancy.
* z has five bits. They combine the final Z₀ discrepancy and the four X-readout sign discrepancies. Propagate Z through the route. When S is installed, add on the old D4 the XOR of its entering X discrepancy, the S parity discrepancy and the Y sign discrepancy. Apply this **before** the co-issued route. The ordinary output-frame labels of that lap already use the routed coordinates.
* x₀′ is the extra X on the surviving wire at release. The usual final X that converts the ideal T dagger into T is separate.

For fixed J these are linear in the packets. The T exponent relative to ideal is −2aᵢ. The installed S contributes 2Jᵢ plus multiples of four absorbed into z by the S and Y signs. Thus the relative diagonal phase on x is

\[
 g(x)=(-1)^{z\cdot x}\prod_{i:B_i=1} i_{\rm c}^{(2J_i-1)u_i(x)},
 \qquad i_{\rm c}=\sqrt{-1}.
\]

Take A_b to be the sum of g over the 16 strings with x₀=b. Before final X the unnormalized accepted amplitudes are proportional to (A₀, exp(−iπ/4)A₁). With N = |A₀|²+|A₁|², acceptance is N/512. Accepted infidelity mass is |A₀−A₁|²/1024 for x₀′=0 and N/512 − |A₀−iA₁|²/1024 for x₀′=1. This follows by projection on the ideal state, and still gives zero mass when acceptance vanishes. [Tests](../tests/test_walk_factory_theory.py) compare these formulas with the independent five-wire state-vector evolution on 512 randomized jobs.

There is an exact redundancy. Adding any X mask just after the first route acts by a global sign on the entering product of X eigenstates, even with Z byproducts. It cannot change an accepted state or its probability for fixed instrument records and installed choices. Quotient the 21-bit label by the span of the five corresponding signatures, computed for that J. The function `canonical` does this by binary elimination. This is a single global quotient, so a change of packet ownership at a port commutes with it. Another redundancy already vanishes in z. The joint S parity and Z byproduct flip on its routed recipient cancels. A flip of only one of the two generally matters.

## What the route counterexample does to the output

Three successive X reset faults in the first horizontal ZZ window of NARROW give an open path with true label zero. Its endpoints miss the two-step filter, get different chart tags and behave as singletons. At d = 7 the charts are 17 and 16. They introduce a spurious X₄ correction. The [physical witness](walking-atlas-obstruction.md) covers ordinary, S-coissued and discard-coissued routes at four distances. Giving the charts more time cannot make those charges meet.

A single such discrepancy before any one of the 15 rotations gives **zero accepted infidelity** in this logical calculation. Some cases lose yield. Of 105 unordered pairs of distinct route discrepancies, seven have positive accepted infidelity. The first is on laps 10 and 18 before rotations 5 and 9. The affected T directions are 5, 8, 11, 12 and 14. On these route-only errors an installed S also toggles z by the same parity Pᵢ whenever Bᵢ = 1. Thus the factor +i from a spurious S becomes −i, just as for a missing S. The [enumeration](walk-factory-theory.json) verifies each independent branch coefficient. The result holds for **every** J.

For that pair A₀ = 4i and A₁ = −4. Acceptance is 1/16, conditional infidelity is 1/2 and accepted infidelity mass is 1/32. At d = 7 the six physical reset faults can be specified in advance, with the same three locations in each affected lap on either branch. Put probability p⁶ on the six together and the remainder on no faults. This is local stochastic noise of strength p. The contribution to the job's accepted infidelity mass is p⁶/32. The 1/2 figure is conditional on both bursts and acceptance. The whole mixture has conditional infidelity (p⁶/32)/(1−15p⁶/16). The argument combines physical fault certificates, quiet-chart dynamics and the exact logical instrument. No hardware shot is assumed.

On the unbounded subsequence where (d−1)/2 is a power of two, the chart deadline fits in the same lap. The same lower bound applies if the stated local circuit stencil and sign choices persist. This last geometric step is conditional. The original initialization obstruction above already rules out the desired uniform guarantee without any extrapolation from the route tests.

## What distillation removes

Let Gᵢ be the span of selector i and the pure phase z = Pᵢ, with no final X. Use its image under the initial-state quotient. For a discrepancy in a sum of these spaces, take a representative supported only on the marked rotations. Each factor in g is a function of one binary parity, hence a linear combination of 1 and (−1) raised to that parity. The X checks retain only terms whose selected four-bit columns hᵢ = Pᵢ shifted right by one sum to zero. For such a term the remaining phase on x₀ is nontrivial precisely for an odd number of selected columns.

Thus acceptance is perfect in fidelity unless the marks contain an odd zero sum. A minimal odd zero sum contains no proper dependence. An even proper dependence could be deleted and an odd one would already suffice. In four dimensions a minimal dependence has at most five entries. All 15 columns are distinct and nonzero. The only possibilities are triples and quintuples, with counts **35 and 168** by [exact enumeration](../php/walk_factory_theory.py). This argument includes coherent missed rotations within the marked spaces. It does not require a Pauli twirl.

## A way forward

Keep an original signed explanation for every cancellation. At a multiway boundary, group nearby hits on the original spacetime complex and solve their local detector equations before making an irreversible choice. Increase the range geometrically for unsolved components. The [reference algorithm and proof](walking-local-lift.md) give the following target if the local rank condition holds up to a small constant times d, the decision neighborhoods fit, and classical operations are faithful.

\[
 \mathbb E[\mathbf1_A(1-F)] \le
 M\exp[-\Omega(d^{1/4})] + 35q^3+168q^5.
\]

Here q is a bound on simultaneous effective marks per exposed input, O(p) plus any independent raw error. It is different from the growing q of the original row. The [classical bound](walking-control-bound.md) adds a separately budgeted failure term. The [causality audit](walking-causal-support.md) finds 84 comparisons after the last contributing T fault and 154 after the last CHECK fault at d = 7. The current whole-packet close gives only seven. Those are availability bounds. The proof can accommodate transmission delays or extra protected waits if the same neighborhoods and budgets fit.

The [window audit](walking-port-rank.md) gives finite evidence for this condition. The subsequent [physical spacetime argument](walking-cleaning.md) uses shifted logical lines and parity times, with separate [rectangular](walking-surgery-locality.md) and [mixed Y](walking-y-scaling.md) circuit calculations. The [streaming construction](walking-box-storage.md) gives abstract time and storage bounds. Routing the actual hardware, protecting its shared logic and proving a general interface for subsequent computations remain separate tasks.

~~~sh
python -m php.walk_factory_theory > docs/walk-factory-theory.json
python -m unittest tests.test_walk_factory_theory tests.test_walk_port_rank
~~~
