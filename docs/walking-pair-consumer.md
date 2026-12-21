# Local correctability from the Bell transfer through the adaptive S gate

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

[Two-ring experiment](walking-pair.md) · [Decoder argument](walking-pair-proof.md) · [Shifted logical lines](../php/walk_pair_clean.py) · [Conditional logical operation](../php/walk_pair_instrument.py)

The [RTL controller](walking-pair-rtl.md) implements these selector and frame conventions.

**The mixed Y operation needs just one protected sign from the Y station.** The S branch asks for the sign of logical Y. The discard branch asks for nothing. Both branches can use the same detector history up to the decision. In particular there is no new raw input exception at the Y station.

The result here is a computer-assisted extension of the [35-lap cleaning argument](walking-cleaning.md). It covers five arbitrary input qubits, possibly entangled with a reference, in the scored parity-phase experiment. The output has the ordinary ideal final check convention. An infinite stream, hardware timing and unreliable classical control are outside the claim.

## Statement

Fix the actual factory choices J and the S installation bit j. Work on the realized circuit, including the actual comparisons across ports. In the [earlier metric and generator model](walking-cleaning.md#precisely-which-circuit) take a spacetime ball of radius R with \(R+64\le d/256\) at sufficiently large odd d. Use the same inclusive T wedge, the specified continuation of the Y masks and the same local Clifford identities. Constants only provide room for the geometric argument.

* From an open encoded F0 and the data inputs through the final five scored outputs, a silent sum of generators supported in that ball has zero joint discrepancy on the ten output frame bits and the interpreted ZZ measurement. The open ends have check comparisons. No internal port has an ideal measurement.
* When the input factory is included, use the joined signature below, modulo the five initial X stabilizers. A silent sum has zero protected signature except for the same possible mark at a nearby raw T input as in the factory proof. There is no bound on the number of terms in the ball. This includes the elementary columns used for decoder corrections.
* For the full adaptive operation, in the absence of an unresolved large cluster, every accepted branch with no odd dependence among its marked inputs returns the desired operation up to the tracked frame. This is conditional on the decoder's locality and deadline hypotheses, the stated Pauli fault model, faithful classical operations and the ideal scoring cut.

The [finite checks](#finite-checks) below are separate results. In particular, no asymptotic conclusion follows from the number of low-weight faults searched.

## Which signs must vanish together?

Write \(C=\mathrm{CX}_{0,4}\) for the first and last CNOT, and \(C(D)\) for conjugation of a Pauli frame. D is the data discrepancy arriving **after** the first CNOT and any retry waits. Let \(x=D_{X4}\). Use \((u,v)\) for the X and Z discrepancies from the Bell transfer. The consumer gives a separate ZZ discrepancy s and a ten-bit output discrepancy f. These are differences between the true physical signs and the decoder's choices.

The [factory signature](walking-fault-tolerance.md#which-mistakes-matter) is \((B,z,x'_0)\). It includes the 15 rotation directions, five phase bits and the extra X on the released patch. Keep the nominal final X converting the factory's \(T^\dagger\) resource into T in the ideal operation. For the joined circuit use
\[
\begin{aligned}
 \sigma &= x'_0 \oplus u \oplus x \oplus s,\\
 O_j &= f\oplus C\big(D\oplus Z_4^{\,z_0\oplus v\oplus jx}\big),\\
 L_{J,j} &= (B,z_{1:4},\sigma,O_j).
\end{aligned}
\]
Here a Pauli in a binary expression denotes its frame vector. The \(jx\) term comes from commuting a data X through S. An incoming resource Z reaches the output as \(Z_0 Z_4\), mask 544. Its X changes the interpreted parity. If the physical parity in the ideal input frame is a, then \(j=a\oplus\sigma\).

These 30 bits have five independent redundancies. Send each initial factory X through the same linear map and quotient by their span. Independence follows already from the 15 rotation bits, since the rotation masks span the five input coordinates and the route is invertible. This leaves 25 coordinates. An initial X acts as a scalar on the prepared X eigenstate. Changing representative can toggle \(\sigma\), in which case **relabel a while keeping j fixed**. Keeping both a and j fixed would describe a different physical history. An individual packet or the raw selector discrepancy need not vanish in every representative.

## Moving the signs away from a fault ball

For a fixed branch, a report parity can be changed by any sum of actual comparison rows without changing its value on silent faults. Pull each desired parity back through the program. A square carries a pair of coefficients for its logical X and Z lines, in that order. A row of the X operator detects Z errors and a column of the Z operator detects X errors.

In a horizontal joint the two X coefficients must agree, since the line crosses both squares. The ZZ sheet toggles both Z coefficients. The vertical case exchanges X and Z. A destructive read supplies only its measured line. A fresh eigenstate permits only its prepared line. The [symbolic solver](../php/walk_pair_clean.py) assigns an unknown to every read and sheet, imposes these conditions and both port maps, and solves for all the output bits at once. A Y preparation requires equality of its two coefficients. No line of a free input is presumed to have a known value.

### Two successive injections

Pull a chosen combination of the output signs back through the return CNOT. Let \((\alpha,\beta)\) be its coefficients on D4 just after the S or discard window. Add the interpreted ZZ sign with coefficient h. The transpose at the dock is small enough to do by hand.

| Quantity | Coefficient |
|---|---|
| Second ZZ sheet and second D5 X read | \(j\alpha\) each |
| Y source X and Z lines | \((j\alpha,j\alpha)\) |
| D4 before S or discard | \((\alpha,\beta\oplus j\alpha)\) |
| First ZZ sheet | \(h\) |
| First D5 X read | \(\alpha\) |
| Entering D4 lines | \((\alpha,\beta\oplus j\alpha\oplus h)\) |
| Entering D5 lines | \((\alpha,h)\) |

This gives exactly the two incoming frame maps in the formula for \((\sigma,O_j)\). For all eleven columns together \(\alpha=544,\ \beta=16,\ h=1024\) as masks. The S sheet, the source Y sign and the S read all have mask 544. There is no request to protect a separate X or Z observable of the Y eigenstate. The absolute Clifford minus in the S-branch X flow is checked in [the consumer](../php/walk_pair_consumer.py). It cancels when taking fault differences.

### Routing and the Bell handoff

For a one-step transfer the joint parity moves the line in its measured basis. The old square's complementary read supplies the other line. The new patch is born in that complementary basis. The central CNOT gadget uses XX, ZZ, XX in order. For control and target output coefficients \((a,b),(c,e)\), the sheet coefficients are \(c,e,c\) and the read coefficients are \(a,e\). The two inputs receive \((a,b\oplus e),(a\oplus c,e)\). This is the required transpose of C. The outward and return routes are ordinary transfers. The first return move shares a window with the second dock on disjoint squares.

The Bell path is F0 → W0 → W6 → W5 → D5. For either Pauli Q, take the product of the Q lines on the currently live path. A new link adds two lines and a measured link removes two. In the join basis the sheet provides their product. In the opposite basis use the through-line and both individual resets or reads. Thus \((\alpha,h)\) goes all the way back through the wrap and the crossing to F0. The two alignment comparisons carry ordinary memory and contain no parity sheet. The two data precedents are CX on first delivery and WAIT on a retry. In the latter case the first CX is earlier in the same uninterrupted data history.

At every port multiply each shifted line by the strip of checks between its old and new locations. An outgoing expansion and incoming contraction on the same check give the measured comparison. At a split the shortening factors telescope to the old and new bridge endpoints. At an enlargement the bridge is initialized in the requisite basis. The two sides have equal coefficients by the transpose above. This eliminates **both** virtual probes even for an immediate change of surgery direction. In particular a term owned by PORT can cancel a term owned by the consumer. The same equations glue F0 through WAIT_OUT to CHECK and the upstream factory. At the outer scoring cut the final check probe closes the strip.

### Geometry and the mixed Y launch

Use the [rectangle strip identities](walking-cleaning.md#algebra-inside-a-window) to change a line and to move a parity product to any round of its own merged rectangle. All actual joints last d rounds. Choose a round outside the padded time projection of the fault ball for each sheet. The two-comparison alignment at the Bell output needs no such choice.

Write \(P=2d+2\) for pitch and \(W=7P\) for lap length. In doubled lab coordinates the origin of every moving column is shifted by time modulo P. The row origin changes by at most one. The additional tape offsets, horizontal wrap and lap transitions add multiples of P. Consequently the [same excluded-interval estimate](walking-cleaning.md#choose-lines-and-times) applies to both rings. With \(U=R+64\), at most \(10U\) doubled units in either coordinate are excluded even at an aligned stationary handoff. Choose a common row and column missing those intervals. This shifts every remaining line and bridge endpoint away from the ball.

The stationary source occupies the cleared D5 site during the last pitch before the second dock. Its output is exactly aligned at comparison W. For earlier balls the clean final transition fixes the outgoing signs. For a ball reaching the transition, use the [four-region Y identity](walking-y-audit.md#a-detector-combination-for-an-entire-neighborhood). It chooses a row and column near one-quarter or three-quarters of d. The shifted Y sign on the entire affected region is a sum of old comparisons, including the final transition records. The outgoing check terms in that identity are precisely the strips matched to the next window above. The chosen lines have a linear margin and the walk displaces the origin by at most \(2U\) near alignment, so they work through the simultaneous return move as well. This is the key compatibility test. A proof requiring a clean probe between the Y preparation and S would not apply here.

There are distinct extraction clocks. The [elementary graph](../php/walk_pair_consumer.py) inserts independent data Paulis at the ten-tick old source cuts and at the output of the thirteen-tick transition. Elsewhere it uses the six-tick walking cuts. It includes a flip at every measurement. A gate Pauli propagates to reports and surviving data at the next such cut with bounded spread. These are the generator families in the rectangle and Y proofs. Raw hardware must include the known constant parities of the Y comparisons. Stim detection events already subtract their references.

The bounded spread and the line construction prove the silent-ball claim for the tail. Where it meets the factory, the same argument leaves exactly the earlier exception at a T tip. A new factory running concurrently after delivery has no quantum connection to the consumed resource. Its comparison rows are separate. The decoder may arbitrate across nearby hits, but an exact local lift still obeys the signed equations on each part.

## The adaptive operation on arbitrary inputs

An earlier [terminal X-read experiment](walking-consumption.md) used a fresh target in an X eigenstate to pair the histories with opposite first parity. That symmetry need not hold for a register carrying arbitrary data. Use the conditional operation itself.

Fix a possible record, the Pauli faults and the installed choices. For the moment remove the final X and Z **discrepancies** of the accepted resource and call its unnormalized two amplitudes r. They include the known conversion to T. In the [factory amplitude formula](walking-fault-tolerance.md#which-mistakes-matter) set \(z_0=x'_0=0\), retaining B and the four check bits. If the resulting sums are \(A_0,A_1\), then
\[
 r=\big(e^{-i\pi/4}A_1,A_0\big)/\sqrt{512}.
\]
The two removed discrepancies are included exactly once in \(\sigma,O_j\).

For intermediate data bit b, the first ZZ projection keeps resource component \(a\oplus b\). The X read gives a phase removed by the recorded Z byproduct. The second injection gives \(i^{jb}\) after its signed Y and read corrections. Thus, up to global phase, the branch operator on the five inputs is
\[
 K_j=P(O_j)\ C\ \operatorname{diag}_{D4}(r_a,i^j r_{1-a})\ C,
 \qquad a=j\oplus\sigma .
\]
Here \(P(O_j)\) is the output Pauli. The displayed normalization combines the raw byproduct outcomes. At the level of individual gauge records there can be an additional scalar. The signed Pauli transports fix the operation on the full logical space up to that scalar by the [intertwining argument](walking-proof-audit.md#postselection-and-adaptive-readout). For the joint parity, the surviving logical pair is \(Z_4,X_4 X_5\). They and the spectator Pauli pairs generate the full algebra on the parity sector. An additional gauge read therefore cannot secretly measure another logical observable. The identity also holds with an untouched reference tensor factor.

Two consequences are useful.

1. For a fixed common prefix the sum of \(K_j^\dagger K_j\) is \(\|r\|^2 I\), since both possible values of a occur in the sum and output Paulis cancel. The branch probability for arbitrary data is obtained from its own \(K_j\). With \(r=(1,0)\), an even input and an odd input can give opposite deterministic outcomes. The [simulator](../php/walk_pair.py) uses half a maximally entangled state. Its parity populations are equal, so the fair coin in that score is exact even for an imperfect resource.
2. Adding an initial-X redundancy preserves the full accepted resource up to phase. In the stripped representation r changes by \(X^{\Delta x'_0}Z^{\Delta z_0}\) up to phase. The X permutes the two indices exactly as \(a\mapsto a\oplus\Delta x'_0\). The Z gives \((-1)^{\Delta z_0(a\oplus b)}\), whose b-dependent part cancels the change of \(Z_0 Z_4\) in the returned frame. Thus each installed j has the same operator up to phase, including the same norm. A canonical representative is legitimate.

Now take a representative supported only at the marked inputs. It has \(x'_0=0\), all tail errors zero and \(a=j\). Absorb \(z_0\) back into r by the Z identity above. With no odd zero sum among marked check columns the [distillation argument](walking-fault-tolerance.md#what-distillation-removes) makes every nonzero accepted resource proportional to \(|T\rangle\). For \(a=j=0\) the diagonal has relative phase \(e^{i\pi/4}\). For \(a=j=1\) it has relative phase \(i e^{-i\pi/4}=e^{i\pi/4}\). **Every possible good record therefore implements \(C T_4 C\) up to its scalar and tracked frame.** Selecting the branch on the actual record is safe. This argument does not condition an unconditional noise bound on the measured parity.

## Prefixes, retries and the asymptotic claim

The physical selector uses only the first contraction, even though the entire seam product is movable in the cleaning proof. The shifted expression is never used to control a gate. The [common-prefix check](walk-pair-instrument.json) compares the noisy first-lap circuit, ordered detector equations, elementary incidence, ordered physical lookup rows and selector labels of the two branches. It ignores later output labels when comparing decisions. At d = 7 it checks 27,507 common detectors, 72,073 elementary edges and 504,449 physical rows. All 608 physical rows with the selector bit end by comparison 1. Incoming data and PORT end at the opening cut.

| d | Pair filter uses through | Second dock starts | Comparison intervals left |
|---:|---:|---:|---:|
| 3 | 34 | 56 | 22 |
| 5 | 64 | 84 | 20 |
| 7 | 64 | 112 | 48 |

The same conclusion for sufficiently large d uses causality of the measured parity, bounded spread, and a circuit and tie order fixed on the common prefix. With top radius T, the [per-stage estimate](walking-box-decoder.md#why-the-decisions-can-be-online) sums to less than \(20T+O(1)\) for doubling radii. A physical hypothesis hidden by cancellation costs an additional constant. Choose T as the largest available dyadic radius below a sufficiently small fixed multiple of d, with room for the final full analysis scale in the [peeling proof](walking-pair-proof.md#using-scales-that-double). Every decision has a positive linear margin. This requires adequate classical throughput and delivery time. A family with larger microscopic arity or diameter must scale the constant lookup limits as in that proof and widen the stored indices.

There is a concrete reason to separate the theoretical cap from the simulator's largest geometrically possible box. At d = 73 the old radius 128 gave a 963-comparison cumulative delay. The [factory head](walking-causal-support.md) can contribute at \(d+2\), putting the conservative cutoff at 1038 against a 1036-comparison lap. The [two-ring software](../php/walk_pair_graph.py) now drops levels that cannot fit this test including a two-bin geometry margin. It uses radius 64 and delay 483 there. The tested d = 3, 5, 7, 9 scale sets are unchanged. This numerical cap only checks information availability. We have neither built the d = 73 physical tables nor shown a hardware clock rate.

For a fixed cap of N attempts, use one underlying set of possible circuit slots including all alternatives. On rejection the factory output is retired on its own strip. Its future quantum state never meets the data. The first CNOT still fires exactly once and the data continue through WAIT. The same clean data lines extend across all unsuccessful attempts. A rejected factory needs only its acceptance instrument, which is fixed before release. As in the [factory proof](walking-box-decoder.md#why-the-decisions-can-be-online), use the common prefix and an accepting continuation to analyze that decision. On delivery, use the full joined operator above. Terms in a decoder correction involving disconnected strips split into their respective signed equations once the syndrome is zero. No assumption of statistically independent decoding at the two tapes is needed.

With the earlier local stochastic and raw-mark hypotheses, the [doubling-scale proof](walking-pair-proof.md) now gives the following conditional extension. Let A be a returned request, M count all possible spacetime slots, \(q=O(p)+\eta\) be the joint mark bound and \(F\) the conditional entanglement fidelity. Count any unresolved protected failure in the error term. For sufficiently small fixed p, fixed N and sufficiently large odd d,
\[
 \mathbb E[\mathbf 1_A(1-F)]
 \ \le\ M\exp[-\Omega(d^{1/15})] + N(35q^3+168q^5).
\]
The second term is a union bound over possible delivered attempts. A bad marked subset contains a minimal odd dependence, one of 35 triples or 168 quintuples. No branch or retry probabilities were taken to be independent. For a lower bound on return probability, the first attempt already suffices with no survivor and no first-attempt mark, giving \(1-M\exp[-\Omega(d^{1/15})]-15q\). Divide the first estimate by a positive lower bound on return probability for the conditional score. The constants are existence parameters. In particular the raw-input term survives at fixed physical error rate. An indefinitely running stream, another computation attached to the final scoring boundary, and protection of the physical classical implementation require additional arguments.

## Finite checks

These checks attack different ways the argument could fail.

### All weights in a small region

The [translated-cube search](../php/walk_pair_local.py) takes WAIT_OUT and simultaneous data WAIT, then PORT and either CX or WAIT, then FIX0 or FIX1. It identifies shared checks and transports all signs into the common eleven-bit convention. The columns include **both** undecomposed physical faults and the elementary graph used by the hierarchy. It checks that the physical lookup did not omit invisible mechanisms.

For each translated cube take all columns whose individual detector supports lie wholly inside the cube **before XOR**. Seek potentials \(p_v\) on its detectors, each an eleven-bit vector, with
\[
 \bigoplus_{v\in H(e)}p_v=L(e)
\]
for every included column e. Over the binary field consistency is equivalent to every silent sum having zero sign. The [native search](../php/walk_pair_local.cpp) uses sparse elimination. A consistent system for a union of nearby cube positions certifies each position. On inconsistency subdivide until the witness belongs to one actual cube. A second implementation reconstructs the offending columns and checks their XOR directly.

| d | Largest side clean at every translation | First failing side | Cases tested |
|---:|---:|---:|---:|
| 3 | 1 | 2 | 4 |
| 5 | 2 | 3 | 4 |
| 7 | 3 | 4 | 4 |

The [saved witnesses](walk-pair-local.json) use ordinary incoming memory. At d = 7 the first witness consists of eight elementary edges with endpoints at times 1–4, x bins 3–6 and y bins 0–1. They form a silent boundary-to-boundary chain that flips the selector. This explains why no stronger universal endpoint-cube claim is possible there. It is a combination in the enlarged generator space. The eight edges are not a count of physical faults needed to defeat the decoder.

Side counts integer bins, including comparison time. Only x wraps. The test is distinct from bounding the support of the **residual** syndrome, which is empty for every silent word. Converting a ball of physical gate locations to an endpoint cube requires allowing for propagation. At d = 7 the first-delivery S case includes 2,535,572 physical rows and 362,760 elementary edges on 137,019 detectors.

### Up to four physical faults anywhere

The Y transition mixes bases, so the earlier separate X and Z projections do not directly apply. The [independent physical search](../php/walk_pair_fix_distance.py) uses undecomposed Stim signatures. It checks the actual shared Pauli supports of all 288 checks and the transported logical supports of all eleven signs at each incoming join.

Take a smallest silent sum with nonzero sign. Its support-intersection graph is connected, since otherwise one component is a smaller example. An invisible single or two equal supports with different labels suffice at sizes one and two. Three terms split into a touching pair and a singleton. At four a perfect matching gives two touching pairs. In each split the two sides must have identical syndrome and unequal signs. The remaining connected four-vertex case is a star. Its three disjoint leaves partition the center, whose arity is at most four, so at least two leaves are singletons. The [enumerator](../php/walk_pair_fix_distance.cpp) tests these cases without dropping correlated Pauli responses. It even allows combinations incompatible at the same physical slot. A successful exclusion therefore gives a lower bound.

All [six distance-seven audits](walk-pair-fix-distance.json) passed for FIX0, FIX1 and each with PORT plus CX or WAIT. Across the six tests, including repeated work, there were 890,181,282 adjacent pairs and 1,999,956 star tests. **Physical signed distance is at least five on these channels.** The exact distance is open. This suffices for two real faults and a two-term explanation with equal syndrome to have the same protected signs, using the [settled pair rule](walking-pair-proof.md). It says nothing comparable about a directly exposed raw T seed.

### Shifted lines and the logical operation

* The [line audit](walk-pair-clean.json) checks PORT, the actual CX04 packet and both consumer arms. At d = 3 it tests all 27 combinations of row, column and common merge offset per circuit. At d = 5, 7 and 9 it tests eight choices each, including all four quarter-line choices at the last merge round. All 204 comparisons with the compiler reduce to sums of emitted detector rows. Removing one Y-sign term fails the [negative control](../tests/test_walk_pair_clean.py). The family argument permits different offsets at each merge.
* The [instrument audit](walk-pair-instrument.json) checks 7,742 branch operators with zero, one or two marked sites, including the 4,260 with zero acceptance mass. It also checks 2,048 changes of quotient representative, half of which relabel the parity. The largest entry error after aligning a common phase is below \(2\times10^{-16}\). The [independent tests](../tests/test_walk_pair_instrument.py) contract the two parity projections and raw reads on arbitrary inputs, check the score and exercise the 35 harmful pure-phase triples among all 455 triples.
* The [original direct circuit audit](walking-pair.md#checks-and-reproduction) checks composition against a physically connected three-lap Stim circuit at d = 3. The d = 7 searches use identified templates with explicit support checks at the joins. There is no claim of a direct three-lap error-model comparison at d = 7.

## Reproduce

Use the [walking prerequisites](walking-pair.md#checks-and-reproduction), Stim and a C++17 compiler. The searches run locally. They do not use a sampled decoder score as a correctness oracle.

~~~sh
python -m php.walk_pair_clean
python -m php.walk_pair_instrument
python -m php.walk_pair_local
python -m php.walk_pair_fix_distance
python -m unittest discover -s tests -p 'test_walk_pair*.py'
~~~

