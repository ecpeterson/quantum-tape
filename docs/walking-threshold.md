# A threshold for the ten-update walking memory

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

[Factory implications](walking-fault-tolerance.md) · [Isolated-cluster lemma and computer check](walking-hierarchy-eroder.md) · [Actual updates](../php/walk_hierarchy.py) · [Memory hardware](walking-hierarchy.md)

**The same ten-update, factor-two hierarchy can run continuously in background noise on a fixed rectangular chart.** The proof below combines the finite erasure check with a separation argument at much more widely spaced scales. The large scale factor belongs to the proof. The decoder still has levels 1, 2, 4, 8, … and makes no test of isolation.

## Statement and noise model

Take one closed sector of odd distance d, with half-width N = (d−1)/2, initially empty decoder state, the walking or cross filter with one- or two-column exits, and the ten-update hierarchy. After the last comparison continue through the [closed deadline](walking-hierarchy.md#when-is-the-answer-ready). There are M possible fault locations or **anchors**. Use the maximum norm in patch column, compressed row and comparison time, with at most V hᴰ possible anchors per ball of radius h ≥ 1. Fixed microscopic multiplicities go into V. There is no bound on the duration except through M.

* The probability all locations in any specified set F are faulty is at most p raised to |F|. No independence of locations or of the effects of a single location is needed.
* In the right-boundary convention for this sign, a fault creates a binary set of hits within constant radius r ≥ 1 of its anchor and two virtual bits L,R. A bit can be one only within r of the corresponding side. Hit parity is L XOR R and the actual sign flip is R. All contributions add modulo two. A known linear function of the hits can be removed from both signs first.
* Every comparison and classical operation is processed as specified. Input timing is comparison time, independent of the hardware clocks needed to implement a step.

For example a local pair has L=R=0 and a single hit terminating on the right has L=0, R=1. One location can supply many local pairs. This hypothesis rules out isolated invisible logical flips in the bulk.

**Circuit corollary.** The [local measurement identities](walking-memory-locality.md) verify these hypotheses for the closed Z memory in [the circuit bridge](../php/walk_bridge.py), with r = 8, D = 3 and hence s₀ = 32. This includes walking, wraparound, arbitrary Pauli choices at faulty two-qubit gates and flipped reports. The proof uses the generated step geometry. There is no independent noise assumption on detector edges. The readout establishes one classical sign for known initialization. An arbitrary quantum channel requires a separate argument.

Let s₀ be a power of two at least r+10, B = 2²⁹, Q = 2³³, sⱼ = s₀ Qʲ and J the number of j ≥ 0 with N ≥ 2²⁰ sⱼ. Put C = V [(B+1)s₀ Q]ᴰ, increasing V to at least 1. Then

\[
 \Pr[\text{wrong closed sign}] \ \le\ \min\{1, M(Cp)^{2^J}\}.
\]

In particular below a positive constant rate, the upper bound for a polynomial-size memory decays as a stretched exponential in d with exponent 1/33. This is a conservative existence result. At the distances used in the simulator the bound is vacuous. It neither predicts a useful numerical threshold nor claims a minimum distance equal to d.

## Why an isolated calculation suffices here

The essential issue is interference between a small cluster and the messages of another cluster. A general causal cone drawn from the very start of a long experiment can be arbitrarily wide. Instead cut the computation at the **intakes of a level**, meaning the complete spacetime list of inputs to that level, before its substeps. Coarser levels never send information to finer ones. We can analyze the entire history of one level before considering the next.

At stride u use the fine-unit coordinates (u i, u y, t) with i the centered column from the [erasure lemma](walking-hierarchy-eroder.md#motion-and-clocks). Parent rounding costs at most u per axis. The coarse boundary differs from the nominal fine edge by at most u, up to a one-site depth convention.

Here are two support bounds, valid even in a dense history.

1. An occupied charge or message on a timed level traces to an intake there within ten local firings. For a charge follow a surviving age through a collision. A copied or retained message needs a predecessor of that age, or a charge source. The growth substep advances age and the extra moves cannot reset it. A vote alone never creates a message. There are at most four unit hops per firing, counting the split. For a parent delivery allow eleven firings including birth, a rounding hop, two periods in flight and up to one more to consume the inbox. Displacement to the parent intake is at most 46u in space and 13u in time. This bounds the source of an occupied field, even when *which* field survives depends on others.
2. If all intakes are within 128u of assigned anchors then all next intakes are within 128(2u). Every occupied field, pipe, exit and the neighborhood read in an update of an occupied field fits within 256u of some such anchor, including the depth convention. An exit can be attached to that anchor, which is within 256u of that boundary. This also bounds interactions where a neighbor inhibits a move. Before a first interaction between two separately simulated populations, the two histories agree with their isolated evolutions. The interaction would require occupied sites or incoming signals in overlapping such neighborhoods. Empty space, the fixed clock and the split schedule cannot couple the histories.

The same bounds hold from the filter up to the first stride s₀. Raw hits are within r of an anchor. The filter waits two ticks, removes pairs within two graph hops and handles exits or hints at depth at most three. It introduces no new hit away from an old one. All participating neighbors in a pair, degree vote or hint are nearby. The ordering of disjoint operations between separated components is irrelevant. Accumulating the per-level displacement through u < s₀ costs at most 46(s₀−1). These estimates are for support in spacetime, including fields on idle cycles, with a uniform walk subtracted.

## Peeling the actual faults

This decomposition is for analysis only. Start E₀ at all faulty anchors. At step j connect members of Eⱼ within distance B sⱼ and delete **whole connected components** of diameter at most sⱼ. Call what remains Eⱼ₊₁. Repeated anchors can first be indexed by distinct locations.

Claim that Eⱼ empty for some j ≤ J guarantees success. At each eligible step the residual calculation starts at the intake of stride sⱼ. For each component keep the following bookkeeping.

* Every intake is within 128sⱼ of an anchor in the component.
* Keep the original virtual boundary bits and all exits already made, including the filter's exits, attached to anchors within 256sⱼ of the side in question. Intake parity equals the parity of this list. Ultimately the remaining sign discrepancy is the parity of the right entries.

The filter and finer levels give the initial statement. Pair cancellation, movement, promotion, pipe accumulation and inbox XOR preserve the parity identity. Crossing a boundary deletes one charge and adds the corresponding entry. The separation bound prevents mixing of distinct components at these early levels.

Take a component to be deleted. At stride sⱼ, measured in local units, the ranges in both coordinates and time are at most 257. If there is a boundary entry, all intakes are within depth 1024 of that same edge, and no entry can belong to the other edge. If there is no entry the intake parity is even. With an empty intake the conclusion follows immediately from parity. Otherwise apply the [one-edge or any-position lemma](walking-hierarchy-eroder.md#statement) with R = S = 1024. Its half-width condition holds since ⌈N/sⱼ⌉ ≥ 2²⁰. Rounding the height at earlier strides is harmless since that proof works with clipped transverse rows. The coarse chart has the same phase convention and receives the actual intakes, including all inbox combinations.

In isolation this component clears through stride at most 256 · 1024 sⱼ = 2¹⁸ sⱼ. Its right exit parity exactly discharges the right entries. Earlier levels can still be processing input at later wall times. That is why the lemma is applied to the **entire** intake list. No outside population can change this result. Through those strides the two support radii together are bounded by

\[
 2\cdot 256\cdot 2^{18}s_j < B s_j.
\]

Apply the first-interaction argument at each level, allowing the outside population to interact arbitrarily with itself. This proves the deletion in the actual background. If everything is deleted the sign is now right and no larger stride can affect it.

If j+1 is eligible, group the retained components by their *next* connectivity radius B sⱼ₊₁. These groups cannot interact with each other up to the next intake by the same support bounds. They can interact freely internally. Carrying their lists, adding exits and using the parent bound restores both invariants. No device level beyond the last eligible erasure is needed in this induction. In particular sⱼ₊₁ need not exist in hardware when j was the last eligible step.

## Counting witnesses without independence

If x belongs to Eⱼ₊₁, some member of its step-j component is farther than sⱼ/2 from x. Along a connecting path take the first such y. Its distance is at most (B+1)sⱼ. Recurse on x and y in Eⱼ. Each descendant tree at step j fits within

\[
 (B+1)\sum_{i<j}s_i < (B+1)s_j/(Q-1) < s_j/4
\]

of its root. The strict separation gives 2ᴶ **distinct** faulty leaves for a survivor at step J. For a specified root, at most

\[
 \prod_{j=0}^{J-1}
 [V((B+1)s_0 Q^j)^D]^{2^{J-1-j}} \le C^{2^J}
\]

trees need be considered, by the sums of 2⁻ʲ⁻¹ and j 2⁻ʲ⁻¹. Apply local stochastic noise to the leaves, then union bound over trees and roots. This gives the stated probability, also when J = 0.

## What changes at a gate

Several independent charts satisfy the same estimate by a union bound if **each** has the input property. The [early merger corollary](walking-hierarchy-eroder.md#corollary-for-early-chart-mergers) relaxes this in one specific situation. Preserving the XOR of a collection of signed tags does not imply even input on any particular chart. The [NARROW witness](walking-atlas-obstruction.md) shows exactly where this proof stops working in the processor.
