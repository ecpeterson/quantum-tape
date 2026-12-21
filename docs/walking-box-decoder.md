# A fault-tolerance argument for the revised walking factory

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

[First hardware implementation and guarded 35-lap replay](walking-box-rtl.md) · [Diagonal T station](walking-wedge-rtl.md)

**[Adversarial audit and corrections](walking-proof-audit.md)** · [Why retirement and preparation need distinct comparisons](walking-proof-audit.md#one-dangerous-shortcut) · [Adaptive receiver conditioning](walking-consumption.md#why-selection-on-the-earlier-parity-is-safe)

[Local correctability](walking-cleaning.md) · [Storage and routing](walking-box-storage.md) · [Program delivery](walking-box-program.md) · [Reference decoder](../php/walk_box_decoder.py) · [What fails in the recorded machine](walking-fault-tolerance.md)

The main change at a surgery is to postpone choosing an exit. Suppose the two ends of a short error string are near three different boundaries. A box around both ends can cancel them along an actual path in the detector graph. If the box contains several possible paths, the proof only needs **one**. The difference between the chosen path and the error is locally invisible to the protected computation. The argument works even if a smaller box first makes a bad guess inside a large cluster.

## Result and assumptions

Take the fixed 35-lap 15-to-1 job on the double tape, with seven slots per tape, including simultaneous surgery and routing. Use these changes.

1. Prepare the [diagonal T wedge](walking-tip-audit.md#inclusive-diagonal-preparation), including its new first comparisons. Use the [extrapolated local Y source](walking-y-scaling.md) at large odd distances.
2. Replace the filter and two-exit chart assignment with the multiscale decoder below. Use both Pauli frames. Keep actual comparisons across each handoff. Allow a delay proportional to d for finalizing packets.
3. Score an accepted output after d stationary extractions and an ideal stabilizer probe. Include faults in the extractions. The probe supplies a mathematical decoding convention at the end. No adaptive operation uses its results.

Assume the specified ideal gate and measurement instruments, local stochastic Pauli circuit noise of strength p, and faithful classical operations with the causal delivery budget below. Gates may have correlated Pauli errors on their targets. A bad readout may flip its record. Use one master set of M possible faulty spacetime slots of bounded density, including alternatives at a branch. Any specified k distinct slots are all bad with probability at most \(p^k\) **before** conditioning on the decisions, acceptance or measurement results. The locations refer to physical operations. Several binary changes caused by one bad operation count as one fault. The 35-lap family has \(M=O(d^3)\).

For sufficiently small fixed p and sufficiently large odd d, the computer-assisted argument gives
\[
\begin{aligned}
 \Pr(A)&\ge 1-\epsilon-15q,\\
 \mathbb E[{\bf1}_A(1-F)]&\le\epsilon+35q^3+168q^5,\\
 \epsilon&\le M\exp[-\Omega(d^{1/4})],\qquad q=O(p)+\eta .
\end{aligned}
\]
Here A means accept and F is the fidelity of the scored logical output to the ideal T state on that trajectory. Divide the second bound by the first when positive to bound conditional mean infidelity. An optional independent raw input Pauli error has probability at most \(\eta\) per resource, independent across resources and of the underlying physical noise. Set \(\eta=0\) if those faults are already included as local slots. More general joint noise must satisfy the corresponding joint witness bound below.

The protected contribution vanishes with distance. A single distillation level leaves a cubic resource term. This is an existence bound with deliberately loose constants. It gives neither an operating threshold estimate nor a practical choice of distances. A classical failure budget \(\delta\) can be [charged separately](walking-control-bound.md), adding it to the second bound and subtracting it from the first. The constant-density estimate here assumes faithful classical logic. It excludes the overhead of making that logic reliable.

## What the circuit proof supplies

On the realized branch let H take binary error columns to detector flips. Let L take the same columns to the [joint logical signature](walking-fault-tolerance.md#which-mistakes-matter) for that branch, modulo the five initial X redundancies. L is for analysis. The implementation accumulates local signed packet bits and propagates the frame under each actual choice. Let \(G_i\) be the image of the two possible input errors at rotation i, a wrong T selector and a phase on parity \(P_i\).

* The [rectangular Clifford identities](walking-surgery-locality.md) and [Y identities](walking-y-scaling.md) replace a physical fault by a bounded set of elementary generators, preserving **both** H and the packet labels. Use independent pre-check data, check-report and output data errors for an ideal rectangular extraction. Use old and new data Paulis at extraction cuts and individual flipped records in the mixed source. Every generator has zero, one or two detector endpoints. The proof allows arbitrary binary sums of these generators. Include even those with no endpoints in the analysis. The solver never needs them.
* [Local correctability](walking-cleaning.md) supplies the essential diameter estimate. In doubled lab coordinates and comparison time, a sum supported in a ball of radius R with \(R+64\le d/256\) and **zero total H** has zero L, except possibly in \(G_i\) for an input within \(16(R+64)\) of the center. This holds at every legal port. The argument shifts the X and Z lines and, crucially, moves the parity measurement product to a clean time *within* its joint window. The mixed Y transition needs correlated choices of the two lines. No clean interval between surgeries is assumed.

The first input is a local circuit calculation. The second controls the entire kernel in a ball, even combinations too heavy to test by fault enumeration. Neither follows from checking a few error weights.

## Parameters

Use maximum distance in comparison time and the two doubled lab coordinates. Stretch the periodic column of circumference \(W=14(d+1)\) by \(x\mapsto\lfloor xW'/W\rfloor\), with \(W'\) the next power of two at least W. This preserves lower bounds on distances and expands distances by at most two. Use empty bins for padding. An arbitrary center in stretched coordinates maps back with at most one bin of rounding. Let \(Vh^3\) bound the number of possible physical slots in a ball of radius \(h\ge1\). Choose a fixed r bounding the distance from a physical fault to each generated column and separately from a column to each endpoint. One can take r = 128 here, allowing for the stretch and the source clock.

Choose \(t_0\) a power of two at least \(32r\), then use \(t_j=t_0\,16^j\), \(0\le j<J\). Take T, the last scale, as the largest of these values at most \(c d\). Use \(0<c\le1/8192\), small enough for the timing budget. For large d there is at least one scale and \(T=\Theta(d)\). A stretched ball of radius \(4t\) unstretches inside radius \(4t+1\). The cleaning bound applies. Its exception, after re-stretching, is within \(32(4t+65)+2\le256t\) of the center. The 15 raw input tips are pairwise farther apart than \(2\cdot258T\) in spacetime, already by their two-lap separation in time.

## The parallel rule

At scale t put \(b=t/2\). Tile spacetime by half-open b-cubes. Every mesh point c at multiples of b proposes to erase all active detector bits in the 64 cells of \([c-t,c+t)^3\), using periodic horizontal coordinates. Use all such centers, including those just outside a physical edge. Empty proposals do nothing.

1. Include detector vertices within the cube padded by \(b/4\) on each face. Keep an edge only when **all** its actual endpoints are present. A one-ended edge has a free end. Never cut a pair into a one-ended edge. Set the target to the proposed bits, zero elsewhere including the halo, even if a different active hit is there.
2. A proposal is valid exactly when every component without a free end has even target parity. Necessity follows by summing detector equations. For sufficiency, route targets along a fixed spanning tree to one representative, then route an odd remainder to a free end. The selected columns are a lift, with H equal to the proposed bits on the **full** detector set. Use a fixed local geometry order, independent of syndrome values, future choices and desired signs, for all path and exit choices.
3. A valid proposal wins if every valid proposal sharing a hit has a subset of its hit set, with ties won by the least center in a fixed order. Incomparable overlaps block one another. The winners have disjoint hit sets. Commit their lift labels by XOR and erase just their proposed hits. Process the survivors at the next scale. After the last scale an unresolved syndrome may be charged as failure. There is no need to wait for a job-wide all-clear before a branch.

A cell can first reduce its active bits to its own tentative representatives, carrying its active OR, residual parities and tentative labels. The proposal solver and the next scale can work on those summaries. The [storage argument](walking-box-storage.md) proves equivalence of the solvability tests and bounds the number of representatives. Tentative paths stay in the enclosing padded cube. They count only when a winner commits. The actual lift can differ from one obtained by starting over on the uncompressed syndrome.

## One pass of physical fault claims

The [two-ring extension](walking-pair-proof.md) allows two physical mechanisms with hidden cancellations and derives a separate bound for the hierarchy whose radii double at each step.

There is an optional preliminary step compatible with the initial invariant below. The [distance-seven experiments](walking-filter.md) motivate it. The only promises needed here are the following.

* Take a single parallel pass on the original syndrome. Claim disjoint **nonempty** subsets of observed hits. For each claim use a possible physical fault on the realized circuit with exactly those endpoints on the full detector set, and commit its actual packet labels. There is no guess for a zero-hit fault.
* Use the same uniform local generator decomposition and radius r as above. Require causal availability of the geometry and enough time and storage for this step.

To see why even a wrong claim fits, choose one of its observed hits v. Some actual faulty location f contributed to v, at distance at most \(2r\). The proposed fault location g is also within \(2r\) of v. Every generator of g, including a silent one, is therefore within \(r+2r+2r=5r\le t_0/6\) of f. Assign all of them to f. Retain the original generators as well. With binary addition their combined H is exactly the residual syndrome because the claims are disjoint. Their combined packet labels give the discrepancy after the commitments. No extra stochastic fault is charged for the decoder's choice.

This establishes the starting invariant for the growing hierarchy. It gives no license to iterate that step on invented endpoints, and no finite-distance guarantee for a two-scale decoder. In particular it is compatible with the [silent two-fault example](walking-filter.md#following-one-mistake-to-the-output).

## Deterministic proof

This is a variant of the [local lift argument](walking-local-lift.md) that avoids finding large connected components online. Only the proof knows the actual set \(E_0\) of faulty physical locations. At step j, join points of \(E_j\) at distance at most \(3t_j\). Remove every entire component of diameter at most \(t_j\) to obtain \(E_{j+1}\).

After setting aside previously treated silent sums, represent the residual syndrome by the true columns plus the lifts already committed on retained groups. Keep them as a list under binary addition. At the start of the step assign each summand to a point of \(E_j\) within \(t/6\). The physical bound gives the initial assignment.

* All endpoints, even before cancellation, lie within \(t/6+r<t/4\) of their assigned points. Different analysis components have hit separation greater than \(5t/2\). No proposal can contain hits of two components.
* For a component due for removal, lift each periodic interval to its short arc. Take the midpoint of the bounding interval in each axis, then round to the nearest multiple of b. A component point is within \(t/2\) of its midpoint in each axis. The rounding costs at most \(t/4\), so **all** endpoints lie strictly inside the proposal. Its assigned summands witness solvability. If any hits survive, some full proposal wins. Every proper subset loses to it and every tied full set has the same competitors. If the component has no hits, it is already silent.
* For such a component the discrepancy between the assigned summands and the winning lift is silent in a ball of radius \(4t\) about any one of its points. Indeed a lift column is within \(t+t/8+r\) of its proposal center through an endpoint. The center is within t of a shared hit, which is within \(t/4\) of a point of the component. Its diameter costs at most another t. The empty case also fits. Set aside this sum. Its L vanishes unless the chosen point is within \(256t\) of an exposed input, in which case the possible discrepancy belongs to that input's \(G_i\). Call that exception a mark.
* In a retained group a smaller proposal may have chosen any wrong local explanation. Each of its columns is still within
  \[
  t+t/8+r+t+t/4<16t/6
  \]
  of a retained point via a shared hit. Reassign it there. This restores the invariant at the next scale. No assumption about a uniquely correct pairing was needed.

Thus if \(E_J\) is empty, the full discrepancy has zero syndrome and its logical signature is a sum of terms from the marked inputs alone.

## Counting actual faults

For each \(x\in E_{j+1}\) there is a point of its component at distance greater than \(t_j/2\), by the diameter test. On a component path take the first such y. It is within \(3.5t_j\). Recurse on x and y in \(E_j\). Each subtree extends by less than \(3.5t_j/15<t_j/4\), so the two sets of leaves are disjoint. A survivor at level J requires \(2^J\) distinct physical faults. There are at most
\[
 \prod_{j=0}^{J-1}\big[V(4t_0\,16^j)^3\big]^{2^{J-1-j}}
 \le C^{2^J},\qquad C=V(4t_0\cdot16)^3
\]
possible trees at a specified root. Applying the noise bound to each leaf set and summing gives \(\epsilon=M(Cp)^{2^J}\). For fixed \(p<1/C\), \(2^J=\Theta(d^{1/4})\).

A mark at step j requires a root in \(E_j\) within \(256t_j\) of the corresponding tip. Its entire witness lies within \(258t_j\). For any k specified marked inputs, their witnesses have disjoint leaves. Apply the physical noise bound **once** to the union, then sum over roots, levels and trees. Including the optional raw errors gives a joint bound \(q^k\), where
\[
 q=\eta+\sum_{j=0}^{J-1} V(258t_j)^3(Cp)^{2^j}=\eta+O(p).
\]
The estimate is uniform in d for sufficiently small p. No independence of the detector edges, decoder choices or realized branches enters this calculation.

With no survivor and no mark the ideal computation accepts. With marks and no survivor the [distillation calculation](walking-fault-tolerance.md#what-distillation-removes) shows that accepted infidelity vanishes unless the marked check columns contain a minimal odd dependence. There are 35 triples and 168 quintuples. Union bounds give the two estimates at the top. This last step uses the measured quantum instrument and includes coherent phase discrepancies from wrong S choices.

## Why the decisions can be online

A committed lift at a column involves a center within \(t+t/8+r\). Its validity and its paths depend only on its padded cube, its incoming summaries and the incident generators. Competitors sharing an active cell have centers within \(2t\). Comparing each directly with the candidate suffices. There is no recursive dependency through a chain of other candidates. To determine whether a hit survives, inspect its covering proposals in the same way. Cell preparation needs only its own padded graph and the preceding level. A bound of \(10t\) in each direction per step covers all these queries, including incident edge construction. The summed radius is less than \(16T\), with a constant extra margin for computing detectors. This is an information bound.

Use the raw sign conventions of the [early-decision audit](walking-causal-support.md). In a T lap the head parity has no outgoing Pauli and ends at comparison d+1, numbered from zero. Earlier X₄ comes from previous laps. The L correction on this bit for an elementary generator therefore has no support after that first merged round, up to a constant cut offset. Likewise the four CHECK parities end at d−1 and need the earlier Z frame. The other signs of both laps may finish later. A column far in the future cannot acquire an earlier packet sign just because a path ending there participates in a lift. One must also bound the dependence of each **earlier** column's selection on future hits, as above.

For example, allow until halfway through a T lap to form J and use the remaining half to deliver it to the following dock. The last head parity is at about one fourteenth of a lap. The CHECK signs have at least as much margin, with WAIT_OUT before the exit. Finalize earlier frame bits on demand in the common prefix. Every affected earlier packet can have support right up to its last comparison, so allow the same lookahead past that cut. The complete factory uses a fixed number of packet lanes. The old seven-comparison close is unnecessary for this construction.

For each decision, every possible continuation agrees on the required hits and the geometry for the lifted columns. Use a deterministic local order for representatives, including tie-breaking, with no reliance on a later template number. Hence the streaming and whole-history decisions agree. Induct on the installed decisions. When testing rejection, one may use the ACCEPT continuation with no additional faults beyond the common prefix. The acceptance test is already fixed there. It never waits for a guessed continuation or the ideal output probe. No additional branching factor enters the witness count.

## Time, layout and scope

The [parallel data path](walking-box-storage.md) uses O(1) live summary bits per spacetime cell and O(b) local transmission and processing steps per phase at spatial scale b, with bounded overlap of the phases. This uses the thickness of the expanded incidence graph inside a halo. A sparse generic graph need not have that property. The [fixed-job program argument](walking-box-program.md) describes a nonuniform implementation of the local control words. Let f denote the number of reliable classical hop or logic ticks per comparison. For some fixed constants, a sufficient data-to-actuator budget in comparison units has the form
\[
 C_1T+C_2 + (C_3T+C_4d+C_5)/f .
\]
The first term includes waiting for later measurements. The \(d/f\) term includes global parity reductions, decision delivery and wire flight time. The sustainable tick ratio also has a fixed lower bound from local processing throughput. Choose c sufficiently small, then f sufficiently large, both independent of d, so these fit the positive linear margins. The same budget applies to giving a selected template to affected processors before they need it. All ongoing comparisons, including waits, remain noisy.

This permits a constant number of parallel lanes per site and \(O(d^2)\) classical area in the stated abstract model, with large unspecified constants. A slow serialized implementation need not fit. There is no estimate here of required MHz, buffer sizes, routed LUT count, or tolerable link noise. Clock delivery and the protection of shared control are separate assumptions. The [real receiver example](walking-consumption.md) replaces the scoring probe by another adaptive injection and a destructive read, for a specific end-to-end observable.

## Executable checks and their scope

| Calculation | Evidence |
|---|---|
| [Rectangular steps](walk-surgery-locality.json) | 243 aspect-ratio and gait cases covering the bounded local identities |
| [Y launch](walk-y-scaling.json) | 39 instruction classes, archive agreement through d = 17 and Clifford verifier through d = 39 |
| [Frame and sign shifts](walk-clean-flow.json) | All 13 legal handoffs algebraically, plus 390 choices of lines and times reduced against compiled measurement rows |
| [Sparse graph](walk-incidence.json) | 11 templates each at d = 5, 7, with at most two endpoints per elementary nonempty signature |
| [Three-reset replay](walk-box-demo.json) | All six NARROW, S+NARROW and DUMP+NARROW cases at d = 7, 9 close at the first scale with packet zero. The earlier projection introduced X₄ |
| [Receiver](walk-consumption.json) | Both physical continuations at d = 3, 5, 7, 9. Signed X and −Y measurement products, incoming stabilizer contractions and deterministic detector counts |

The [Python decoder](../php/walk_box_decoder.py) computes path maps offline and can explicitly verify \(Hf=s\) and the accumulated labels. The finite graph uses physical cut and readout columns, as related to the ideal graph in the [span calculation](walking-box-storage.md#relation-to-the-finite-sparse-graph). The replay uses half-resolution lab bins, aligned circumference and t = 2. Its small sizes illustrate the rule. The asymptotic proof uses the larger microscopic scale and stretched coordinates above. No end-to-end threshold simulation or RTL replacement is implied.

~~~sh
python -m php.walk_incidence
python -m php.walk_box_decoder
python -m php.walk_consumption
python -m unittest tests.test_walk_box_decoder tests.test_walk_clean_flow \
  tests.test_walk_surgery_locality tests.test_walk_y_scaling \
  tests.test_walk_factory_theory tests.test_walk_port_rank tests.test_walk_consumption
~~~

