# Teleportation on the double tape

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

[Saved recordings](walk-teleport-traces.json) · [Experiment](../php/walk_teleport.py) · [Factory interface](../php/walk_teleport_factory.py) · [Original proposal](walking-processor-audit.md)

Can one half of an entangled pair leave its slot, consume a freshly distilled T, and return with both its bit and phase intact? The experiment joins the 35-lap factory to a two-lap circuit. A decoded parity chooses whether to apply S. The return teleportation runs on the chosen branch. We score the joint state of the reference and the returned data.

## Recorded outcomes

| Recording | Outcome |
|---|---|
| Clean round trip | At comparisons 64, 71 and 78 the pairs change partners, four patches disappear and A carries D's state. |
| Correction at the turn | A measurement flips at 71. Its hit arrives at 72. The filter commits at 76, so the raw 0 observed at 80 becomes a request for S. |
| CNOT fault, boxes only and same fault with filtering | One physical CNOT on R suffers Y on its control and Z on its target. Both runs clear the two hits. The first skips S and returns fidelity 0. The second applies S and returns fidelity 1. |
| Across the factory boundary | With the filter disabled, a single box claims three hits spanning ACCEPT. Two belong to the preceding lap. |
| Distilled T under noise | The factory contributes 169 hits and the receiver five. All 16 upstream decisions were checked again with future reports removed. |
| Through the hierarchy | Of 200 commitments, 182 are filter matches, 17 use radius 2 and one uses radius 4. The last commits at 234, after the final quantum comparison. |
| A logical failure | The selector is correct and every hit clears, yet the last phase sign is wrong. The return is orthogonal to its target. |

The final two examples were selected for activity at high noise. Neither is an estimate of frequency. Radius 8 is enabled and has no winning box in these eight recordings. The gate operations and winning proposals come from the simulation. The recorded commitment times use conservative bounds on the comparison rows needed by a stage. They do not measure an FPGA.

## Where the state goes

At distance \(d\), one pitch contains \(P=2d+2\) comparisons and one lap contains \(7P\). Each comparison has six physical layers. The [circuit generator](../php/walk_teleport_circuit.py) uses the existing two-tape drive. For \(d=7\), the receiver costs 224 comparisons, or 1,344 layers, following the 35 factory laps. The tape continues walking during the surgeries.

```text
slot in moving coordinates     2   3   4   5   6   0   1
upper                          ·   ·   ·   ·   A — T   ·
                                               |
lower                          R   D — B — C — E   ·   ·
```

The horizontal 6–0 adjacency wraps around the ring. R is a live reference. At the start R and D are made into a Bell pair. D is the unknown input in the sense that it is maximally entangled with R. B, C, E and A begin vacant. The lines show available seams, of which only a disjoint subset is active in any window.

| Comparison at \(d=7\) | Physical action |
|---|---|
| 0–6, then 7–63 | Prepare R and D in \(+\), merge for \(ZZ\), split and keep walking. Preserve the T patch. |
| 64–70 | On B–C, start in \(++\) and measure \(ZZ\). On E–A, start in \(00\) and measure \(XX\). These two Bell links form in parallel. |
| 71–77, then 78–79 | Measure \(ZZ\) on D–B and C–E, then read all four in X. A inherits D's state up to a Pauli frame. Walk two comparisons for alignment. |
| 80–86 | Measure \(ZZ\) on A–T and consume T in X. The selector includes the incoming frame. |
| 87–175 | Walk R and A. Resolve the selector from the common measurement history. |
| 176–191 | Prepare \(Y_+\) at the launch site vacated by T. Both branches make the same preparation. |
| 192–198, then 199–207 | Either measure \(ZZ\) on A–Y and read Y in X for S, or read Y without joining it. Align for the return. |
| 208–214 | Prepare fresh Bell pairs C–E and D–B on the lower tape. |
| 215–221, then 222–223 | Measure \(XX\) on A–E and read both in Z. Simultaneously measure \(ZZ\) on C–B and read both in X. R and D return to their starting lab bays. |

A turn changes which check is measured jointly. Each horizontal Bell read obtains its \(XX\) sign from the two X outcomes. Each vertical read obtains its \(ZZ\) sign from the two Z outcomes. XOR the like signs along the path, including the preparation signs and ordinary walking frame increments. The resulting \(ZZ\) sign gives an X byproduct, the \(XX\) sign a Z byproduct. There is no logical Hadamard at the corner. The data moves by changing its entanglement partners, without reversing the walk or moving a patch sideways by SWAPs.

The same two matching windows suffice for paths with one, three or five horizontal edges and one vertical edge. Longer paths use more vacant bays. The noisy experiment keeps R, the resource and the active route live. It does not fill the remaining bays with unrelated computations. The [earlier audit](walking-processor-audit.md#checks-made-for-this-audit) tested spectators on noiseless transfers.

## How the factory and receiver share a decoder

The [factory sampler](../php/walk_teleport_factory.py) uses the early-Y schedule and an open ACCEPT output. Each lap produces physical detector changes and a signed 14-bit packet. At every join, the producer's last check and the consumer's first check share one detector ID. Their two ideal probe variables cancel by XOR. A defect on both sides of that ID cancels too. **The filter sees this joined syndrome first.** It considers physical fault signatures from both sides of each boundary. There is no flush, perfect measurement or separate readout of the accepted patch at the dock.

1. The [physical filter](../php/walk_stream_channels.py) proposes intact detector patterns of single physical faults. A larger match has priority. Every hit in a group must vote for that match. A singleton also needs an empty two-bin neighborhood. Each winner removes its hits and XORs its sign changes into the relevant packet.
2. Surviving hits go to the [overlapping boxes](../php/walk_box_decoder.py) in time and the two spatial coordinates. A box must find a local combination of elementary faults explaining its hits. Overlapping candidates compete by hit count, then by position. Unclaimed information passes to the next scale. The spatial coordinate wraps. At distance 5 the decoder uses 44 columns for 42 physical bins to align the coarsest scale. The tape itself is unchanged.
3. The receiver forms its decision from a graph cut off at the deadline for data collection. It removes all later reports **and every elementary edge incident on a later detector**. It uses the corrected bit to select the physical suffix and checks that decoding the complete record leaves that bit unchanged. Undefined final frames are recorded as pending. There is no matching fallback.

At distance 7 the last raw selector report is at comparison 80. The last detector incident on a selector-carrying edge is at 81. The filter allows four rows of lookahead. The box bound at each radius \(r\) is \(7(r/2)+2\lfloor r/8\rfloor\), giving 7, 14 and 30 more rows. Thus \(81+4+7+14+30=136\). The first branch-specific quantum operation is at 192. That leaves **56 comparison intervals** between those indices, or 55 complete intervening rows. This accounts for data dependencies only. It assumes fast, reliable classical processing and excludes gate delay, queues and wire transit. A late correction on the return can still require a drain after comparison 223. The replay does not add more noisy quantum memory during that drain.

### What is physically sampled

Stim 1.16 samples circuit-level Pauli and measurement noise, with active error rate \(p\) and occupied idle rate \(p/10\). The [logical model](../php/walk_teleport_logical.py) carries the non-Clifford amplitudes. The reported runs add no independent error distribution on raw T seeds.

The 15 factory injection parities are independent fair coins conditional on the past because the injected T states have equally populated Z sectors. The sampler draws the installed choices uniformly, then reconstructs the actual directions from the signed discrepancies. It propagates the five-qubit logical amplitudes, computes the probability of passing CHECK, samples acceptance and supplies the normalized output in the controller's frame, including the final known X. A rejected attempt receives no credit. The receiver continuation may be sampled speculatively. Only accepted outputs count. This reproduces the distribution of the logical records relevant to the test without reconstructing every raw factory bit or simulating controller pins.

For the receiver, both suffixes use coupled physical draws. The code checks that all detector changes through the decision cut and the raw selector discrepancy agree across suffixes. The independent logical parity is uniform because D is half of a Bell pair. The noisy factory replay also repeats all 15 factory selector calculations and CHECK on truncated records. That expensive upstream replay is a separate check on selected runs.

### Which signs determine the answer

The four receiver bits describe the changes in these signed relations. On the external-reference control, move the R factor through the input Bell pair to D.

| Bit value | Relation |
|---|---|
| 1 | The \(ZZ\) selector at the dock in the arriving logical frame |
| 2 | The output Bell parity \(Z_RZ_D\) |
| 4 | \(Z_T\) at entry transported to \(Z_R\) at exit |
| 8 | \(X_T\) on discard, or \(-Y_T\) on the S branch, transported to \(X_RX_D\) |

Let \(r=(r_0,r_1)\) be the incoming resource in the controller frame, \(a\) the simulator's ideal parity and \(j\) the bit actually delivered to the S actuator. Up to known byproducts the state is

\[
r_a |00\rangle + i^j r_{1\oplus a}|11\rangle .
\]

Write \(\delta_{ZZ},\delta_Z,\delta_X\) for the last three bits of physical discrepancies XOR decoder repairs. With \(k=a\oplus j\), apply residual Paulis

\[
x_R=\delta_Z\oplus k,\qquad x_D=x_R\oplus\delta_{ZZ},\qquad
z_D=\delta_X\oplus jk,\qquad z_R=0.
\]

This explains a subtle success in the hierarchy replay. The selector differs from the simulator's convention, but all three final signs agree. The residual frame compensates that change. Judging by selector disagreement alone would count a correct return as a failure.

For ideal T, the target is \((|00\rangle+e^{i\pi/4}|11\rangle)/\sqrt2\), so \(ZZ=1\) and \(XX=XY=1/\sqrt2\). The score is the overlap squared with that state, computed from the conditional amplitudes. The recorded correlators are expectations in that same state. Terminal check probes after the last noisy comparison are ideal. The experiment does not make simultaneous destructive measurements of incompatible observables.

## Measurements

A wrong return has conditional fidelity below \(1-10^{-9}\). This is a count of affected states, including partial losses. A physical readout error probability would be a different quantity. The data files include summed infidelity, rejections and unresolved records where present. Missing counters are zero.

### Receiver with an ideal T at entry

All subsequent physical operations, including T storage, are noisy. Each entry is wrong returns / 256, using the filter and hierarchy, with the reference on the tape. All records resolved. The two-link path has four edges.

| Distance | \(p=3\times10^{-5}\) | \(p=10^{-4}\) | Summed infidelity at \(10^{-4}\) |
|---|---:|---:|---:|
| 3 | 0 / 256 | 3 / 256 | 2 |
| 5 | 1 / 256 | 5 / 256 | 5 |
| 7 | 0 / 256 | 0 / 256 | 0 |

At distance 7 and \(10^{-4}\), decoding changed 79 of 256 raw selector bits. The [main sweep](walk-teleport-main.json) also runs the first 32 draws in each cell without the filter. At distance 7 and \(10^{-4}\) the boxes alone missed four of those returns, all recovered by the filter. At distance 5 the filter helped six and hurt one. The one-CNOT replay explains one mechanism. The two hits admit a short graph explanation with sign mask 8. The real gate fault carries mask 15. The intact pattern wins and restores all four bits.

In the [path sweep](walk-teleport-paths.json) at distance 7 and \(10^{-4}\), both the two-edge and six-edge routes gave 0 / 256, at the same 224-comparison duration as the four-edge route. The [controls](walk-teleport-controls.json) used 128 draws per setting at \(10^{-4}\). Replacing T and Y with equal-duration walking memory gave two wrong returns at distance 5 and zero at distance 7. Moving the reference outside the tape, with T enabled, gave zero at each distance.

### Full factory and receiver

The [35+2 lap sweep](walk-teleport-factory.json) used the on-tape reference, distance 7 and four path edges. All raw injection, surgery, return and memory circuits use the indicated circuit noise model.

| \(p\) | Attempts | Accepted | Pending | Wrong returns | Corrected selector differs from raw |
|---|---:|---:|---:|---:|---:|
| \(10^{-5}\) | 32 | 32 | 0 | 0 | 1 |
| \(3\times10^{-5}\) | 32 | 32 | 0 | 0 | 7 |
| \(10^{-4}\) | 32 | 32 | 0 | 0 | 10 |

For the first [job from each batch](walk-teleport-prefixes.json), cut off the detector graph at each upstream decision in turn. All 48 decisions agreed with the complete record. The jobs contained 159, 397 and 1,496 detector hits in ascending order of noise rate. Every receiver in the sweep also made its own S decision with the future removed.

A separate six-draw comparison at \(10^{-5}\) used the same physical draws for both decoders. The [boxes-only run](walk-teleport-main.json) accepted one incorrect resource that then produced a wrong return. The [filtered run](walk-teleport-factory.json) returned all six correctly.

One forced example is particularly sensitive to the handoff. Inject a two-qubit error just after a CNOT near the end of ACCEPT and another just after a CNOT in the first receiver comparison. At distance 7 the local detector lists are \((5333,5354,5384)\) and \((8,103)\) with an offset of 5376. Detector 5384 occurs twice and disappears. One radius-2 box can repair the other three. Repeating the corresponding pair at distances 3 and 5, boxes alone produce fidelity 0 on both branches even with empty residual syndrome. Joint filtering restores fidelity 1 on both branches at all three distances. The [saved forced cases](walk-teleport-main.json) include both repairs and both scores.

The runs reuse seeds across settings. The samples are too small to infer a threshold or distance scaling. In particular the distance-5 receiver count exceeds the distance-3 count at both rates. These results establish that the instrument runs with causal feedback on the tested inputs and expose specific failure mechanisms.

## Independent checks and limits

* The [logical enumeration](../php/walk_teleport_logical.py) contracts 8,736 directed transfer records, 65,536 round-trip records and 81,920 dock branches, checking branch weights as well as signs.
* The [physical checks](walk-teleport-check.json) verify signed Pauli flows on the gates, the selector on a truncated circuit, and the count of deterministic comparisons with open inputs. For both fixed branches of the two-link receiver at distances 3, 5 and 7, the intact single-fault signatures contain no silent sign change and no pair with equal detector sets but different final signs. At distance 7 there are 594,166 signatures on discard and 595,822 on S. Each branch has 11 ambiguities confined to the intermediate selector convention.
* By linearity this excludes silent changes of a final sign from one or two circuit faults **within a fixed receiver branch** under the tested model. It says nothing about which explanation a decoder will choose when it sees nonzero syndrome. The boxes-only CNOT example is a detected single fault. The full factory has a separate, much larger set of possible faults.
* The new work is a circuit and decoder simulation. It assumes reliable classical control, uses an ideal terminal scoring boundary and does not synthesize new RTL. A proof for repeated operations, queue stability and a noisy successor replacing the final probes remain open.

## Reproduce

Install the walking dependencies in [requirements-walk.txt](../requirements-walk.txt) and work from the project root.

To regenerate the recordings, checks and measurements, run the following commands. The first factory run builds a geometry cache under `build/teleport-factory/`. The experiments use Stim 1.16.0. Stim samples can vary with machine vector width and batch size. The saved records preserve the particular draws used here.

```sh
python -m php.walk_teleport_record
python -m php.walk_teleport_check
for suite in main controls paths factory prefixes
do
    python -m php.walk_teleport_trials "$suite"
done
python -m unittest discover -s tests -p 'test_walk_teleport*.py'
python -m unittest tests.test_walk_box_decoder tests.test_walk_consumption tests.test_walk_drive tests.test_walk_box_arbiter
```
