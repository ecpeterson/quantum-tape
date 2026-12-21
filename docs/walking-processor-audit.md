# From a walking factory to a programmable processor

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

[Fixed factory result](walking-box-decoder.md) · [Receiver](walking-consumption.md) · [Earlier P–H–P memory](fast.md) · [Pattison, Haah and Preskill, v1](https://arxiv.org/abs/2611.23919)

**Follow-up experiment.** The [Bell round trip](walking-teleport.md) now joins a noisy 35-lap factory to a two-lap receiver, uses the decoded selector and scores the returned pair. The rest of this audit describes the earlier design and its open questions.

**The largest gap is composability.** We have a candidate argument for one particular factory and an end-to-end test of one measurement. A processor needs to return a live patch, possibly entangled with every other slot, to a successor chosen by the program. A teleportation bus is an unusually useful test of that requirement. Its two signs have a simple description even when the route turns corners.

**What worked in the audit.** The [two-window transfer](#one-transfer) fits one pitch of motion. All 1,776 signed transfers on [84 noiseless circuits](#checks-made-for-this-audit) passed at distances 3, 5 and 7. The [T correction](#t-on-unknown-data) has a full two-sign formula on arbitrary inputs. A [fixed retry schedule](#one-level-of-distillation-cannot-give-arbitrary-accuracy) gives a conditional way to scale the raw-state supply.

**What remains open.** The online decoder must establish the joined signs from noisy reports. The [reusable layout](#where-it-fits), [program and reset path](#constant-external-control-and-an-unbounded-program) and [scaling estimates](#conditional-accounting-and-next-test) are design proposals. The running factory, circuit generator and RTL are unchanged.

## What benchmark are we using?

| Model | What it asks of the machine | Where the walking proposal stands |
|---|---|---|
| [P–H–P §5, Theorem 5.7](https://arxiv.org/pdf/2611.23919#page=53) | Sample arbitrary Clifford + CS circuits from arbitrary device state, with a fixed clocked local device, constant external control and local stochastic noise. For width \(S\le 2W/3\) and depth \(D\), their time is \(O(WSD+\mathrm{poly}(d_\ell))\). | Reliable internal decoding, program logic and fan-out are extra assumptions here. The paper's protection against faults throughout the machine does not follow from protecting the pins. |
| **Working target** | Same sampling task, perfect clock, reliable bounded-speed local classical gates and links, noisy quantum circuits and separately budgeted serial pins. | The fixed-job argument uses closely related assumptions. Need open operations, arbitrary programs, startup, scalable supply of magic states and continuous memory. |
| [P–H–P §6.1](https://arxiv.org/pdf/2611.23919#page=59) and [Theorem 6.4](https://arxiv.org/pdf/2611.23919#page=66) | Add ideal classical circuitry with instantaneous long wires at bounded density. Their \(L\times L\) memory with \(R\) slots per cell attains time \(O(\min\{VR^2,D(SR+R^2)\})\) for \(V\) gates. | The teleportation protocol below looks feasible under this grant. We use one home per ordinary cell and serialize accesses. We make no claim to their packing, layer compiler or error exponent. |

Here \(W\) is the paper's logical capacity and \(d_\ell\) its gadget depth. Below \(d\) means surface-code distance. The protocol is **classically addressed**. Quantum data may be in superposition with arbitrary references. The address is a classical instruction.

The [feedback-free construction in §2.2.1](https://arxiv.org/pdf/2611.23919#page=14) implements recovery coherently in fixed-size gadgets at each concatenation level. Its schedule already includes that work. The walking construction measures a stream of checks and delegates decisions to a separate decoder. That introduces a real throughput obligation.

The asymptotic question about the classical hardware is whether it can continuously accept the reports, use the allowed area and communication, and deliver a decision before its first use. A particular FPGA clock frequency, LUT count or favorable distribution of queue lengths does not settle that question. A fixed-capacity queue that can lose a protected decision after a constant-size burst needs a separate failure analysis. For the argument use the fully provisioned [box schedule](walking-box-storage.md). The [pooled replay](walking-pool.md) measures one possible economy.

## What is protected today?

The [35-lap argument](walking-box-decoder.md#result-and-assumptions) uses the diagonal T preparation, the extrapolated local Y launch, both Pauli frames and a growing hierarchy of overlapping boxes. Its statement for sufficiently small noise and large odd distance is

\[
\Pr(A)\ge 1-\epsilon_{\rm p}-15q,\qquad
\mathbb E[{\bf1}_A(1-F)]\le \epsilon_{\rm p}+35q^3+168q^5,
\qquad \epsilon_{\rm p}\le M e^{-\Omega(d^{1/4})}.
\]

Here \(A\) means acceptance, \(F\) is the fidelity of the scored output, \(M=O(d^3)\) counts physical fault slots **for this job**, and \(q=O(p)+\eta\) bounds joint raw-resource marks in the sense of that argument. The final ideal check probe is a scoring convention after noisy extraction. The theorem candidate concerns the specified local stochastic Pauli and readout model. The [hardware experiments](walking-distance.md) at finite distances do not instantiate its asymptotic parameter choices.

The [receiver](walking-consumption.md) replaces the probe by an adaptive circuit ending in X readout. Its reduction uses the **fresh target's X stabilizer** and retains one combination of two signs. For example, \(T|+\rangle\) and \(T^\dagger|+\rangle\) have the same X expectation and opposite Y expectations. The fresh-state symmetry cannot be invoked on a live computation. There is useful positive evidence in the [open Pauli flows for CNOT and SWAP](walking-gate-audit.md).

## A walking teleportation bus

### One transfer

Choose a simple path of adjacent patch bays \(v_0,\ldots,v_{2m}\), with input at \(v_0\) and every other bay vacant. One bay spacing is \(P=2d+2\) in doubled coordinates. All patches have the same orientation and gait. The example has a turn at bay 2.

```text
    [0] ─── [1] ─── [2]      First    prepare (1,2) and (3,4)
                     │       Second   read    (0,1) and (2,3)
                    [3]
                     │       The payload enters at 0
                    [4]      Only 4 survives on this path
```

| Comparisons | Active bonds | Horizontal | Vertical |
|---|---|---|---|
| \(0,\ldots,d-1\) | \((1,2),(3,4),\ldots,(2m-1,2m)\) | Prepare both in the +1 X state, join ZZ, split | Prepare both in the +1 Z state, join XX, split |
| \(d,\ldots,2d-1\) | \((0,1),(2,3),\ldots,(2m-2,2m-1)\) | Join ZZ, destructively read both in X | Join XX, destructively read both in Z |
| \(2d,2d+1\) | No joins | Continue walking | Continue walking |

The first matching makes Bell pairs. The second performs Bell measurements. For example, after projecting ZZ, the two separate X reads have product XX. For either pair of X outcomes with that product, the bra restricted to the measured ZZ sector is proportional to the same Bell bra. The extra random bit reveals no logical data. A bend changes the measurement order. It needs no Hadamard. The payload walks during the first window and the destination walks during the second. All off-path memories keep extracting throughout.

**Quantum work takes one walking pitch in this schedule.** That counts the proposed join, split, reset and retirement layers, including the two final comparisons for alignment. Address delivery, decoded frame availability, staging and reuse have their own costs. The construction uses a fresh path on every transfer. There is no sequential wait for a Bell result along the path.

### The two signs

Label a Bell ket or bra by \(s_{ZZ},s_{XX}\), with bit 1 denoting eigenvalue \(-1\). A horizontal preparation has random \(s_{ZZ}\) and fixed \(s_{XX}=0\) in its preparation frame. A vertical preparation exchanges these roles. For each \(Q=X,Z\), multiply \(Q_iQ_{i+1}\) on **both matchings**. At the logical cuts each interior \(Q_i\) occurs twice. Only \(Q_0 Q_{2m}\) remains. Equivalently, the two endpoint Paulis intertwine the conditioned map with signs given by the respective products. This fixes the whole map up to a scalar, including on an entangled input.

Let \(B_Q\) be that XOR of the \(QQ\) signs and all intervening \(Q\)-transport signs, in consistent frames. Include bridge, split and terminal factors exactly once. If they were folded into the Bell labels, omit them from transport. With incoming Pauli frame \(X^x Z^z\), the receiver's frame is

\[
              x'=x\oplus B_Z,\qquad z'=z\oplus B_X .
\]

A correction to the **preparation** label matters just as much as a correction to the Bell read. In the original [two-chain demonstration](fast.md#trace-a-correction) the links start in a standard Bell frame. Dropping the preparation signs here could randomize a perfect transfer.

**What the decoder should protect.** Keep the two products. It need not certify every intermediate Bell sign separately. To clean the \(Q\) product, put coefficient 1 on the \(Q\) line at every interior bay. At a joint measuring \(QQ\) the parity sheet creates or consumes both lines. At a joint measuring the complementary parity they form the single through-line, including the bridge. Thus coefficients match at a straight handoff and at a turn. Fresh complementary preparations and destructive reads terminate the through-line in its known or measured basis.

This gives a length-independent use of the [strip identities](walking-cleaning.md#why-immediate-switches-glue). Choose a common row or column avoiding a small spacetime ball, reducing the moving coordinates modulo pitch. For each needed sheet pick a round of its d-round join outside the ball's time projection. The number of forbidden offsets stays \(O(\text{radius}+1)\) regardless of path length because the origins are congruent and move together. At the endpoints continue those lines into the actual predecessor and successor. This reduction assumes the [rectangular comparison rules](walking-surgery-locality.md) on the new cuts. In particular, a shortened check includes its old bridge readouts, a new seam has no invented predecessor, and retirement and subsequent preparation receive **separate** comparisons. Clearing syndrome history at a turn would invalidate the reasoning.

A long path increases the *number* of places a bad cluster can occur. It need not reduce the radius of a correctable cluster. A full physical certificate still has to show that the generated rows and packet labels realize these identities, including both-fresh and both-retired pairs and the receiving port.

### Where it fits

Here is one layout in **co-moving bay coordinates**. Give the memory a horizontal bus at \(y=6r\) for each row \(r\), and a common column at \(x=0\). Put the home for column \(c\), row \(r\) at \((6c+2,6r+2)\). Reserve \((2,2)\) as the empty primary port. The spacing of six leaves a short branch to each home, so passing through a cell never consumes its data.

For \(r>0\) use the polygonal route

\[
 (6c+2,6r+2)\to(6c+2,6r)\to(0,6r)
 \to(0,0)\to(2,0)\to(2,2).
\]

Fill in every unit step. For \(r=0\) go directly across the top bus from \((6c+2,0)\) to \((2,0)\), omitting the detour to the common column. The primary itself is local. The two nonlocal cases have \(6c+6r+8\) and \(6c+4\) edges respectively. Every route is simple and even, including \(c=0\). The longest uses \(O(L)\) bays. All bends are even vertices. Reverse the path for a return.

[The paper's exchange](https://arxiv.org/pdf/2611.23919#page=61) uses two independent directions at once. For a first machine, put two initially empty work patches beside the primary port. Fetch A, move it aside locally, then fetch B. Apply the local gate and return the results to their reserved empty homes. A two-qubit gate needs at most four long transfers. To exchange two occupied remote states, return them to opposite homes. An exchange with an occupied primary needs one temporary empty patch and two sequential transfers. Reserve a short empty approach to the port and budget the local transfers. An instruction never addresses an in-flight operand. The host can also compile a purely logical SWAP by updating its map.

**Reusing the floor.** The two-tape generator wraps horizontally. Extending its circumference to the whole array would make a lap expensive and would still leave a planar layout question. A candidate for the memory sheet is to walk one pitch east during the transfer and one pitch west during ordinary extraction, returning every survivor to its original lab bay. Use extra pairs of these excursions for waits. Reserve an empty margin for the displacement. For a westward memory step rotate the entire eastward square template by \(180^\circ\). On odd width and height the check-center map \((i,j)\mapsto(w-i,h-j)\) preserves the parity of \(i+j\) and the boundary bases. The two gait phases can return the vertical offset to zero. This explains why reversal looks possible. One must still carry the signed checks through the turnaround and schedule the handoff to the primary.

A conservative option for the factory is to unroll the **fixed** job in the plane, reserving \(35\cdot7\) pitches of travel plus its footprint, then walk the surviving output back. This costs a large constant times \(d^2\) in area. The [NARROW windows](walking-route.md#the-schedule-to-use) only join neighbors in co-moving columns 0 through 5. There is room to lay out translated copies of the stationary sources. Check their clearance, port timings and decoder geometry in the unrolled layout. This change would give up the compact cylinder. Neither proposal is part of the present physical tests. In particular the new array uses a predictable set of repeated seam sites growing with memory, while the number of externally controlled sites stays fixed.

### Addressing, reduction and latency

Under the [§6 wire model](https://arxiv.org/pdf/2611.23919#page=60), send a serial binary address to the periphery. Generate row and column prefix bits there, with a trailing zero. Adjacent bits 11, 10 and 00 distinguish interior, endpoint and exterior. A fixed local rule combines the row and column flags with a direction bit and the bay parity. The selected row runs horizontally, the common column runs to row zero and the primary uses its short branch. Row zero and self-access have separate local cases. All operations on a bond are determined at both ends before the first reset.

Reduce the two transfer signs locally within each cell. Assign each contribution to one owner. Send horizontal contributions north on distinct columns and column contributions east on distinct rows. Give the primary stub and turn separate lanes or combine them locally so there is one writer per lane. The two signs require separate binary reductions. Parallel writes on a P–H–P wire implement OR, which would lose parity. Balanced XOR trees on the periphery cost \(O(\log L)\) depth. Combine the two results with the input frame and apply the resulting frame at the destination, with the address held until completion. One access at a time avoids confusing different instructions.

Let \(a\) be cell spacing in hardware units and \(f\) the number of local classical hops per quantum comparison. With the long-wire grant and \(O(d)\) local processing, the target elapsed time after address arrival is \(O(d+\log L)\) plus local staging. With reliable nearest-neighbor signals, broadcast the serial address along a tree, compare with local coordinates and delay enables to a common start. Reduce the two parities along the reverse tree. Budget \(O(La/f)\) extra comparisons for flight, plus serialization and local processing. Fixed coordinates and timing can use polylogarithmic storage per cell. For a distant payload to become **usable for an arbitrary adaptive operation**, a causal signal must cross the separation even with preshared entanglement. Clifford frame bookkeeping can defer this cost. Spacing the next dependent station farther away is one way to pay it. Continue noisy memory extraction during the entire wait.

## Open operations at the primary

A useful acceptance test for any conditioned, corrected branch on unknown data is \(K_r=\lambda_r U\). This controls the action on a reference by tensoring with identity. A reversible Clifford step can certify it by intertwining both Pauli generators on each wire, as in the [record-by-record argument](walking-proof-audit.md). For a deterministic operation include every possible internal record and use completeness. An abort or a measured output requires its own accounting.

### T on unknown data

Here is a stronger logical test than the terminal X statistic. Use the data as the left input and \(|T\rangle=(|0\rangle+\omega|1\rangle)/\sqrt2\) on the right, with \(\omega=e^{i\pi/4}\). Measure ZZ with result \(a\), retire the right patch in X with result \(b\). In the logical frame the remaining operator is

\[
 K_{ab}=\tfrac12(-1)^{ab}\omega^a Z^b T^{1-2a}.
\]

This follows by evaluating the right input at basis value \(u\oplus a\) on left input \(u\). Apply S for \(a=1\) and track the Z. Every branch is a scalar times the desired map after correction. There is no need for an outcome-flipping symmetry of the incoming data.

The following equations specify exactly what to preserve. At the first head write \(X^x Z^z\) for the data frame and \(X^u Z^v\) for the resource frame. Include the factory’s final conversion from T dagger to T in the resource frame. Let \(A,B\) be the logical ZZ and X bits after accounting for the surgery's own transport, before removing these entering frames. Then \(a=A\oplus x\oplus u\), \(b=B\oplus v\). Allow an intervening data frame increment \(X^h Z^k\). A Y resource with sign \(y\) is \(Z^y|Y+\rangle\). Call the reported ZZ and X bits on the second head \(c,e\), after the same surgery transport convention and **before** removing \(x'\) or \(y\). This head gives \(Z^{y\oplus c\oplus e}S\) up to a scalar. The output frame for the corrected T is

\[
\begin{aligned}
 x' &= x\oplus h,\\
 z' &= z\oplus b\oplus k\oplus
     a(x'\oplus y\oplus c\oplus e).
\end{aligned}
\]

The \(a x'\) term comes from commuting S through the pending X. For discard the second head's terms vanish. Fold any subsequent walk into the frame afterward. A solver for a fixed installed branch can treat the multiplier \(a\) as a constant. The first decision must be made from a common prefix. On the protected event it must equal the corrected selector. These are logical cut equations. The unresolved issue is proving the corresponding **joined** physical relations with a live predecessor, arbitrary pending syndrome and a live successor. In particular an X difference that was free at fresh preparation is observable here.

### Completing the basis

The primary also needs a way to mix the computational basis. Use the same Y head for S. With CNOT control on wire 1, for \(D=S,T\) the circuit

\[
 (D\otimes D)\,\mathrm{CX}\,(I\otimes D^\dagger)\,\mathrm{CX}
\]

applies phase \(D_{11}^{2uv}\) to basis state \(|u,v\rangle\), since \(u+v-(u\oplus v)=2uv\). This gives CZ and CS respectively. Inverses can use powers, with constant overhead. To get H, prepare a neighbor in \(+\), apply CZ and measure the old patch in X. Result \(m\) leaves \(X^m H\) on the neighbor, up to normalization. Track the frame and the new owner. This supplies the ideal gate set for the sampling comparison without a separate patch rotation station.

## One level of distillation cannot give arbitrary accuracy

Even a perfect distance-dependent term leaves the raw-resource term at fixed \(p\). Iterating an average conditional infidelity would ignore selection and correlations. There is a simple sufficient **fixed-time construction**, conditional on protected composition.

* Allocate the whole job, including alternative actions and waits, on one bounded-density set of physical spacetime slots. Draw the Pauli and report faults before the measurement coins. Charge a global protected-failure event once. Require the remaining physical reduction to hold for every executed branch on each good fault pattern.
* Each raw leaf has a structural mark with joint bound \(q^k\) for any specified \(k\) distinct leaves. Use disjoint witness neighborhoods. A mark can stand for a missing input or an arbitrary bad resource at that location. This requires the [raw-tip bound](walking-box-decoder.md) on the extended schedule. Mere marginal bounds on individual leaves are insufficient.
* A higher factory receives a child as an **encoded patch** in its known frame. Never shrink it to a new raw seed. Storage, routing, selection, Y production, check decisions and injection of encoded children must all fall under the protected event. In particular the upper factory replaces the parked raw growth by a protected handoff.

For a fixed record, injecting a bad resource on a data parity \(u\) multiplies the ideal branch by some function of that single bit. Write it as \(\alpha+\beta(-1)^u\). The [15-to-1 projection](walking-fault-tolerance.md#what-distillation-removes) keeps only products whose selected four-bit check columns sum to zero. The columns are distinct and nonzero. No nonempty subset of one or two columns survives. Thus an attempt with at most two marked inputs, **if accepted**, produces the correct pure output. With none marked it accepts. The claim extends by linearity to a joint resource state on the marked positions, provided each acts only through its specified parity and the other inputs are ideal. An arbitrary error in the common controller would violate this premise.

The required invariant is that each unmarked node supplies the ideal state in its reported frame, factored from every reference. A marked node may supply any state in its reported frame or signal absence. Skipped or rejected attempts must leave the other live data alone. This isolation is another requirement on the physical reduction.

Preassign three attempts of 15 children each, using disjoint subtrees. Skip an attempt with a missing child, select the first accepted output and declare it unavailable if all fail. Pad unused time with protected memory. Mark a node whenever **at least three of its 45 children are marked**. With at most two marks, at least one entire attempt is clean, and every attempt that can be selected is correct. This single event covers both rejection of every attempt and selection of a wrong state.

For any specified family of nodes at the same level, witnesses in their subtrees are disjoint. Union-bound over triples separately at every node. With \(C=\binom{45}{3}\), a joint bound \(r_j^k\) on \(k\) marked nodes propagates as

\[
 r_0=q,\qquad r_{j+1}=C r_j^3,\qquad
 r_h=C^{-1/2}(\sqrt C\,q)^{3^h}.
\]

No independence after acceptance, conditioning on which attempt won, or indefinite retry enters this count. This deliberately loose bound suffices for \(q<1/\sqrt C\). For \(G\) required good roots, \(h=O(\log\log(G/\varepsilon))\) makes \(G r_h\) small enough. Each root uses \(45^h\) leaves, polylogarithmic in \(G/\varepsilon\). A serial factory can use a predetermined order, including times for moving selected children, with polylogarithmic work and storage per root.

The combinatorial argument is independent of the architecture. Applying it here depends on the physical assumptions above. In particular the fixed-job acceptance and mean-infidelity inequalities alone do **not** imply this recurrence.

## Constant external control and an unbounded program

**Start and finish.** With reliable internal logic, one candidate uses three serial lines, frame, data in and data out, plus the assumed clock. Embed RESET, opcodes, addresses and read requests in the stream. Reserve fixed completion slots, including an exhaustion flag. Return each corrected logical result through the protected output. No station has an individual host enable. The factory's [one-pin trigger](../php/walk_program.py) already handles a fixed program, but cannot itself specify arbitrary addresses and gates.

Under local stochastic pin faults at strength \(p_c<1/4\), repeat each payload and returned bit an odd \(m\) times. For at most \(K\) allocated majority decisions,

\[
 \delta_{\rm pins}\le K\binom{m}{(m+1)/2}p_c^{(m+1)/2}
 \le K\sqrt{p_c}(2\sqrt{p_c})^m .
\]

Count distinct sample locations, including synchronization decisions. The union bound permits overlapping vote windows. Persistent line damage and clock slips are outside this model. A single unvoted start pulse would defeat the bound.

An arbitrary-start option sends a periodic frame marker with one high tick per \(m\). At every tick vote the frame samples at offsets \(0,m,\ldots,(m-1)m\), and vote the last \(m\) contiguous payload samples. Align the latencies and accept a payload at each voted frame end. The frame delay line can snake through \(m\) rows of \(m\) sites with midpoint taps separated by \(m\) ticks, using a common extra delay to the first tap. A pipelined nearest-neighbor odd-even sorting network can emit a median each tick. Budget \(O(m^2)\) receiver sites and \(O(m^2)\) startup ticks. After stale values have drained, repeat a reserved RESET word long enough to force all controllers, address latches and decoder state to a known epoch, independent of their old mode. Then unconditionally prepare fresh quantum memory and establish its first comparisons. A reset path must override an arbitrary old instruction parser. For instance a reserved run of reset bits can inhibit normal operation until a voted delimiter, with normal payloads line-coded to avoid that run. Count dissemination time across the machine. This is a synchronization design, still requiring an end-to-end reset and readout check.

The [control bound](walking-control-bound.md) distinguishes reliable regeneration from noisy internal gates. With fully noisy logic a shared final voter, decoder latch or enable can command a wrong logical gate at cost one fault. The replica construction there assumes wiring and bounded fault spread that have to be realized all the way to the actuators. The pin calculation grants reliable internal logic. This is a substantive difference from §5.

**Repeated local programs.** The [storage proof](walking-box-storage.md) requires bounded local graph summaries. The [program proof](walking-box-program.md) uses a constant number of moving lines, exceptional times and sign packets in a finite job. A processor cannot retain a lane per instruction ever executed.

One candidate uses \(d=2^k-1\). Then \(P=2(d+1)\) is divisible by every dyadic cell width used below pitch size. Five seven-pitch laps also align the 20-comparison source period. Use a finite menu of padded local operations and reserve a bounded number of neighboring time intervals to choose the local graph, including prior and next windows. A decoder neighborhood of radius \(O(d)\) sees only constantly many such \(O(d)\)-sized regions. Local tables can be keyed by those types and a periodic phase. Generate path choices from detector geometry on the common prefix. Accumulate packet contributions into the two current frame bits per owner, plus outstanding decisions and a bounded window of in-flight signs. On a long transfer reduce local contributions to the two bus parities. Carry unresolved syndrome **across** every program boundary. Long waits repeat noisy memory templates.

To justify this plan, bound the number of components, labels and in-flight records for each new local pattern, including direction changes. Compile the finite alternatives efficiently, align the markers and prove that each decision can reach its first changed operation in time. No future branch may resolve an earlier path tie. A proof using fixed, bounded schedule slack is sufficient even if practical hardware often completes earlier.

## Conditional accounting and next test

Let \(G\) bound elementary gate and I/O requests after constant-size decompositions, including initialization and final output. Fix \(S,G,\varepsilon\) as capacities when building the device. Every program within those bounds must run on the same repeating circuit, changing only the external stream. Take \(L=\lceil\sqrt{S+1}\rceil\), \(B=(G+1)(S+1)/\varepsilon\). If the physical reduction extends uniformly, a target sampling bound is

\[
 {\rm TV}\ \le\ \delta_{\rm pins}
          +M e^{-\Omega(d^{1/4})}
          +G r_h .
\]

Use the **whole** job for \(M\), including idle memory, both transfer directions, factory retries, startup and final measurements. To obtain a sampling statement one needs a failure event on the master fault pattern, independent of the unmeasured algorithmic outcomes. Outside that event the corrected conditional maps must compose to the desired computation, the selected resources must be ideal, and the final measurement must implement the correct logical probabilities. Summing internal records by completeness then gives the ideal sample law. Charge any abort as failure. This avoids inferring a sampling guarantee from postselected fidelity.

For polynomial \(M\) in \(G,S,d\) and the polylogarithmic retry overhead, one can round a sufficiently large multiple of \(\log^4 B\) up to the distance subsequence above. With \(m=O(\log B)\) and the indicated recursion depth, the candidate area is \(O((S+1)\,\mathrm{polylog}\,B)\). Serial execution would cost \(O(G\,\mathrm{polylog}\,B)\) with §6 wires, or \(O(G L\,\mathrm{polylog}\,B)\) with reliable local signals. These are targets conditional on the geometry, classical throughput and quantum interfaces. They are not bounds on the present machine.

**Highest-value next certificate.** Start with a live patch entangled with a reference, teleport around a turn, inject an accepted T with the corrected selector, then teleport back. Keep busy neighbors and actual comparisons throughout. Compare the corrected map with T on the input half of a Bell pair for every possible branch. Check both signed endpoint relations, the common-prefix decision and local silent discrepancies at the cuts, including faults straddling them. Follow with the same interface feeding a second distillation level. That sequence tests the two assumptions shared by ordinary programs, the memory bus and recursive factories.

## Checks made for this audit

These were scratch calculations using the existing circuit tools. They test necessary identities and give a recipe for reproducing the checks.

* **Logical teleportation.** For \(m=1,2,3\), enumerate both orientations independently on all \(2m\) bonds, both preparation outcomes for each link, and the parity and two individual reads for each Bell bra. Reshape each normalized preparation ket and each unnormalized read bra as a \(2\times2\) matrix indexed by its left and right path qubits. Contract in order from input to output and transpose to obtain the channel matrix. All \(\sum_{m=1}^3 2^{6m}=266{,}304\) cases agreed, up to phase, with \(2^{-3m/2} X^{B_Z}Z^{B_X}\) in stationary logical frames. This includes some orientation strings that a simple planar route would not need.
* **T and the computational basis.** For an arbitrary right vector \(r\), the head matrix is \(\operatorname{diag}(r_A,(-1)^B r_{1\oplus A})/\sqrt2\). Multiply the first head, intervening Pauli and selected second head with the input frames. All \(2^{11}=2{,}048\) assignments of \(x,z,u,v,A,B,h,k,y,c,e\) agreed up to phase with \(2^{-1-a}X^{x'}Z^{z'}T\), omitting the unused source on discard. Both H outcomes and the CZ and CS factorizations agreed with their matrices.
* **Six-layer circuits.** On the [existing two-tape drive](../php/walk_drive.py), number columns 0–6 on top and 7–13 below. Try paths `0-1-2`, `0-1-8`, `0-7-8`, `0-1-8-9-10`, `0-1-2-9-10`, `0-1-2-9-8-7-13`, `5-6-0-7-8`, both directions and both starting gait phases. Fill every off-path slot with a live spectator. Emit the two matching windows exactly as above and two memory steps. Check each physical layer with `Frame.check` and verify the final live sites. For each initial qubit ask Stim's `solve_flow_measurements` for the top-row X and left-column Z transfers, to the destination for the payload and to the same moving slot for each spectator. Determine the constant sign and verify the flows on the emitted circuit. At distances 3, 5 and 7 all 84 configurations and 1,776 flows passed. These include 168 payload flows and 1,608 spectator flows.
* The 16 [existing fast-processor tests](../tests/test_fast.py) also passed. They cover the earlier P–H–P model.

The physical check lets Stim find any explaining measurement subset. It tests whether the six-layer gates admit the signed transfers. It says nothing yet about whether a **specified online solver** supplies those signs from noisy data. No distance search, decoder trial or new station implementation was part of this audit.
