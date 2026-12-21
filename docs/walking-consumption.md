# Consume the accepted state on the same tape

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

[Factory argument](walking-box-decoder.md) · [Receiver circuit and signs](../php/walk_consumption.py) · [Physical checks](walk-consumption.json) · [Tests](../tests/test_walk_consumption.py)

The [two-ring continuation](walking-pair-consumer.md) handles an arbitrary data input and a returned five-register channel with ideal final check probes. It derives both conditional operations directly.

Here is a concrete alternative to the stationary PARK scoring closure. Apply the accepted magic state as a T gate to a fresh encoded \(|+\rangle\), make the adaptive S correction and read the target in X. This tests a real continuation with **no perfect terminal stabilizer measurement**. It is one measurement-specific receiver. A general theorem about an arbitrary unmeasured output channel would require more.

## Where the patches go

Start just after ACCEPT, before any PARK. Use \(P=2d+2\) comparisons per pitch and \(W=7P\) per lap. Keep extracting checks while in transit. The data are on the upper tape. B is the surviving slot 0. A is its predecessor, slot 6. The slot numbers below move with the tape.

| Start | Duration | Action |
|---|---:|---|
| 0 | \(4P\) | B walks alone |
| \(4P\) | \(P\) | Prepare A in X and walk A and B |
| \(5P\) | d | A and B arrive at the physical positions of D4 and the dock. Join ZZ. Retire B and the bridge in X. A carries the result |
| \(5P+d\) | \(W-d\) | Walk A. Launch the ordinary Y source during the last pitch |
| \(5P+W\) | d | The new Y patch is in slot 0. Join and consume it for S if the corrected bit j is one. Otherwise discard it. Retire the source in X in both cases |
| \(5P+W+d\) | d | Walk A and finish with a transversal X read |

The two joints reach the same existing physical site. Source clearance follows from the single occupied slot at the last pitch. The slot assignment crosses the wrap. The trajectory is the ordinary one with origin shifted by five pitches, an even number of comparisons. The receiver costs \(12P+2d\) comparisons in addition to the 35 factory laps. There is no further raw T input. The shift of origin only renames slots.

Join ACCEPT's outgoing stabilizer signs to the receiver's incoming contractions by the usual comparison XOR. There is no ideal check at this cut. Receiver decision j uses the factory X frame **including** the final conversion of T dagger to T, B's Z transport sign and the first ZZ product, with their decoder corrections. The last raw term is at \(5P\). This leaves a full lap for decoding and delivery before the second dock. Only the final reported result needs the later signs. Receiver errors must remain in the same decoder history on both sides of the cut.

## Which sign is protected?

For a fixed first parity a, the [encoded head](../php/walk_inject.py) on a fresh left \(|+\rangle\) and an arbitrary right logical vector v returns \(X^h Z^b X^a v\) up to normalization and phase. Here h and b include the target frame through the subsequent walk. The right input is expressed in its entering frame. The source's Y sign y and the second head's parity c change the S byproduct by \(Z^{y+c}\). Let e denote the remaining Z byproduct and terminal read sign, including the target memory contribution on discard. For a right input in frame \(X^x Z^z\), the flip of the X read relative to a positive X or Y measurement on v is
\[
 z+b+e+j(1+x+a+h+y+c) \pmod 2.
\]
Here a includes the right input's Z transport to the first joint. On the correction branch, conjugating X by S gives \(-Y\). The constant one accounts for that minus. Conjugating Y by X changes its sign once more. The raw parity in the verifier omits the constant and the entering frame, so the physical flows have input X on discard and **−Y** on S. The controller adds \(j+z+jx\) and the receiver's lift label to this parity.

This algebra works for **either** installed j, even if the first parity estimate is wrong. For the intended ideal T use, \(j=x+a\) in the corrected frame, with the free X frame of the fresh target fixed to zero. A missed branch can change the measured axis. The proof protects the chosen observable on the actual branch.

To extend the factory signature take the two output error coordinates \((x_0',z_0)\) modulo \((1,j)\). Equivalently retain \(z_0+jx_0'\), then add the receiver's error in the displayed parity, omitting the constant and the already-counted entering frame. Keep the other four z coordinates, every factory selector and the image of the initial redundancy. The change by \((1,j)\) is X on the outgoing state for j = 0 or Y up to phase for j = 1. Such an error preserves the chosen measurement and acceptance. Demanding two independent output signs at the fresh target preparation would incorrectly require a fixed X frame on an X eigenstate.

## Local argument at the new ports

Transpose the terminal parity using the same [line and strip rules](walking-cleaning.md). The following pairs are coefficients of **logical lines** in order X, Z.

* The terminal X read starts with \((1,0)\). At the second joint the sheet coefficient is j. This leaves \((1,j)\) on A and \((j,j)\) on the Y input. With j zero there is no joint and the discarded source has no coefficient.
* At the first joint both transported X lines have coefficient one. Its sheet coefficient j toggles the two Z lines. Immediately before that joint the coefficients are \((1,0)\) on A and \((1,j)\) on B. The left coefficient is valid at the fresh X preparation. The right coefficient pairs exactly with the projected factory output sign.
* The Y source uses exactly its Y flow or none. The same pair of shifted lines works through the neighboring S as in the factory. Final X retirement compares the X checks against the readout, so one can shift that line without a terminal probe.

All windows have order-d duration. The chosen parity sheets can move within the existing windows. At the origin shift the co-moving row and column offsets stay unchanged modulo pitch. There is no new exposed tip. This proves the same silent-ball condition for the projected signature throughout the extended schedule. The storage and causal arguments still apply, with a constant-size extension of the packet list and the same physical fault model on the extra operations. In particular the first selector can be calculated from a common prefix independent of j. It need not be a protected observable by itself.

## What this implies statistically

For this use, assume the terminal logical measurement obeys the Born rule with pre-sampled Pauli and record flips independent of the unmeasured terminal result. One can sample underlying faults in advance on the full spacetime slots. Detector bits entering the decoder on a fixed branch depend only on these errors. The logical terminal coin can be left to the end. A model that postselects the faults on this coin would need a separate argument.

### Why selection on the earlier parity is safe

Checking two fixed-branch marginal laws alone would be insufficient. The controller uses one raw outcome from the common prefix to choose which law to realize. That outcome could in principle select a biased subensemble.

Fix the earlier factory record and a pre-sampled Pauli history. Freeze the second dock to either value j. Immediately before the first seam, the fresh A is an X eigenstate, possibly with negative sign. Applying its logical X is therefore a scalar, even in the presence of earlier Pauli errors. Commute this X through the frozen Clifford suffix. It flips the first ZZ selector. It commutes with the incoming stabilizers, leaving every detector unchanged. It also leaves the complete terminal read parity unchanged, since that read has just the X line on A at entry, as calculated above. On the S branch the selector term in the read parity is essential to this cancellation. Fixed Pauli faults at later gates can change the phase of this commutation, which drops out of probabilities.

This is a probability-preserving pairing of histories. For each frozen j, opposite selector values have the same joint distribution of detectors and corrected read. The selector correction from the common prefix is unchanged because the lift depends only on the detector data and the locally available circuit. The earlier factory X frame is unchanged as well. Thus restricting each frozen experiment to the histories which would select its j leaves its read law intact. This uses a specific symmetry of the fresh target. Merely knowing that the selector is fair would not suffice.

The [symmetry test](../php/walk_signature_audit.py) commutes the string through the actual suffix at each odd d from 3 through 13. Both continuations give a selector flip of one, a read flip of zero and zero detector flips. A [negative control](../tests/test_walk_signature_audit.py) removes the selector term from the S read and breaks the pairing.

On a path with no large survivor and no odd marked dependence, the [factory calculation](walking-fault-tolerance.md#what-distillation-removes) gives the ideal accepted state up to a Pauli preserving the selected observable. Equivalently one can pull the receiver's parity error back to a Z on the resource, since it toggles either observable. The two signs are handled in the projected quotient. At this step the two ideal conditional probabilities agree, because \(|T\rangle=(|0\rangle+e^{i\pi/4}|1\rangle)/\sqrt2\) has \(\langle X\rangle=\langle Y\rangle=1/\sqrt2\). There is no requirement that j be an unbiased coin. With no survivor and no mark the factory accepts with certainty.

Thus if R is the corrected terminal bit, the joint mass estimate is
\[
 \left|\Pr(A,R=0)-\Pr(A)\frac{1+1/\sqrt 2}{2}\right|
 \le \epsilon +35q^3+168q^5.
\]
Use the extended count M in \(\epsilon\). The lower bound on acceptance is unchanged in form. Divide by acceptance for a conditional probability bound. This follows from the pathwise odd-dependence argument. A bound on mean infidelity alone would generally lose a square root here.

This experiment has a limitation as a diagnostic. The final X statistic cannot detect every wrong T direction, precisely because X and Y have the same ideal mean. The stronger two-frame result with the scoring closure and the single-observable result here have different conclusions.

## Two diagnostic settings with the same wiring

For a stronger test, on separate accepted jobs choose the second dock setting externally or from a predetermined local alternation. Set j = 0 to measure X and j = 1 to measure Y. Keep the first parity in the read correction on the Y setting, even though it no longer controls the second dock. In this mode the receiver measures the resource in a prescribed basis. The signed-flow calculation holds for the entire incoming qubit space on each fixed branch.

Let \(m_j=\mathbb E[(-1)^R\mid A,j]\) in these two experiments. Each fixed experiment obeys the preceding bound on its own, with common upper bounds on M and q. Put \(B=\epsilon+35q^3+168q^5\) and \(a=1-\epsilon-15q>0\). Then
\[
 |m_j-1/\sqrt2|\le 2B/a,\qquad
 \left|1-\frac{1+(m_0+m_1)/\sqrt2}{2}\right|
 \le \sqrt2 B/a .
\]
For ideal measurements of one common input density matrix the score inside the absolute value being subtracted from one is exactly its T fidelity, since the target Bloch vector is \((1,1,0)/\sqrt2\). With noisy branch-dependent receivers this is an operational two-setting score. Its bound follows directly from the two terminal laws. No assumption that the two noisy readouts implement a common effective qubit channel is needed. This adds no station or measurement basis to the tape.

## Physical checks

The [paired runs](walk-consumption.json) passed at all four distances. The detector counts exclude the open input port. On the S branch each of the d+1 extra seam checks has d−1 repeated comparisons, giving d²−1 extra detectors in total.

| d | Extra comparisons | Time from last selector term to second dock | Input checks | Discard detectors | S detectors |
|---:|---:|---:|---:|---:|---:|
| 3 | 102 | 56 | 8 | 957 | 965 |
| 5 | 154 | 84 | 24 | 4,334 | 4,358 |
| 7 | 206 | 112 | 48 | 11,595 | 11,643 |
| 9 | 258 | 140 | 80 | 24,204 | 24,284 |

The [executable](../php/walk_consumption.py) constructs the six-layer Drive sequence from the last factory port to empty tape. It emits the Y layers concurrently and checks occupation and locality. It verifies the signed input measurement and every incoming contraction in Stim. It also entangles the incoming physical data with independent reference qubits to test detector determinism without assuming any entering syndrome. The count of determined measurements is checked against the detector count, and the reference sample is checked against all signed comparison equations. Those reference qubits belong only to the test. The [tests](../tests/test_walk_consumption.py) check the common prefix, sign convention and complex amplitudes including all combinations of the two parity choices, frame bits and Y sign.

~~~sh
python -m php.walk_consumption
python -m unittest tests.test_walk_consumption
~~~

