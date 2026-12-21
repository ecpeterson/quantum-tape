# A sufficient condition for a walking factory

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

**Follow-up.** The [physical proof](walking-cleaning.md) addresses the condition below. The [parallel box decoder](walking-box-decoder.md) uses the same noise argument with a different update that admits fixed local communication phases.

[Factory error map](walking-fault-tolerance.md) · [Reference update](../php/walk_local_lift.py) · [Adaptive deadlines](walking-causal-support.md) · [Finite circuit checks](walking-port-rank.md)

An isolated pair straddling three possible exits should be able to annihilate **before choosing either exit**. Here is a mathematical decoder that retains this freedom at every scale. It gives a concrete sufficient condition on the surgery circuit. The condition is a local binary rank test, independent of how long a cellular automaton takes. This is a candidate replacement for the multiboundary projection. It has no RTL timing or storage claim.

## The condition

Work on a fixed realized control history, including the actual S or discard choices, with comparison interfaces identified and continued output recovery. Use an accepting continuation when analyzing acceptance. Let H have one column per possible local Pauli effect and one row per detector. Let L map the columns to the final binary error signature modulo the initial X redundancy in [the factory calculation](walking-fault-tolerance.md#which-mistakes-matter). Raw measurement products and the Pauli frame fix the sign convention. A noiseless closure may be used to score a memory. An open output in a device needs its receiver. Include all alternatives at a gate, even though a physical sample chooses only one. Use the complete detector pattern of a correlated fault.

Take the maximum norm in spacetime with tape wrap where appropriate. Assume bounded density of possible locations, at most V hᴰ per radius-h ball for h ≥ 1, and a constant r ≥ 4 such that all detectors of a column lie within r of its location. Allow r to bound the size of each raw input region as well. Treat the union over allowed templates as a common indexed set of M locations with bounded multiplicity and local stochastic strength p. Equivalently use fixed space-time slots and allow any compatible Pauli alternative at a failed slot. The probability bound must hold on the experiment before conditioning on its choices.

Take scales tⱼ = 12r · 16ʲ, j = 0,…,J−1, up to the largest value T = t₀ · 16^(J−1). Each raw T input i has a small region Uᵢ. Require their centers more than 12T apart. Write Gᵢ for the span of the two permitted errors on that one rotation, selector i and phase on parity Pᵢ.

**Local test.** For every ball of radius 4tⱼ and every possible continuation, take all columns centered in it. Whenever Hf = 0 on **all** rows, require Lf = 0. If the ball meets Uᵢ, allow Lf in Gᵢ. Use the corresponding exception only at that input.

This is equivalent to stacking L below H without increasing rank, after quotienting the output rows by the allowed subspace at that ball. Indeed each required output functional must annihilate the kernel, equivalently it must be a row combination of the local H. A solver can return the offending silent combination when rank increases. The condition allows small undetected stabilizers and local cancellations of several errors. Ignoring the same two directions everywhere on the tape would invalidate the argument.

For ordinary regions with no raw inputs, a lower bound δd on the number of fault columns needed for a nonzero silent signature already suffices for T proportional to d to the power 1/D, with a small prefactor and bounded alternatives per location. A linear **diameter** bound allows T proportional to d. Relative localization at each exposed input is an additional requirement.

### Turning detector-window tests into a sufficient certificate

There is also a route to this proof using only the [overlapping windows](walking-port-rank.md) plus a location bound for each physical column. At every proof scale t take h = 9t. Use windows of 2h bins every h bins, adding starts at any wrap or schedule cut as necessary to cover every interval of span h. Require the following at all distances in the same metric.

* All nonempty columns have their hits within r of their locations. Any detector-free nonzero effect belongs to Gᵢ at its own input within r of that input center.
* Every window passes the silent-space test for the full columns contained in it. Allow one exception Gᵢ only if the window comes within κh of the corresponding input in spacetime, for a fixed κ. Apply the test to joined windows as well as single templates. For 2h smaller than a lap, only one lap interface can occur within such a window.

Indeed the detectors of columns from a radius-4t ball, **before cancellation**, have joint span at most 8t+2r < h in every coordinate. Put them in one covering window. If its silent label is exceptional, the ball center lies within 4t+r+(2+κ)h of the input, by using any of its hits. Detector-free effects satisfy the same bound directly. Thus for λ = 6+9(2+κ) we may allow Gᵢ whenever the ball center is within λt of input i. Use input separation greater than 2(λ+2)T. The proof below goes through with the witness radius 6t replaced by (λ+2)t and the corresponding volume factor. This version handles a cone of correctable raw-input ambiguity that widens with the scale being tested. A single window size proportional to d, with unrestricted errors near the entire resulting input region, would not suffice to give q = O(p).

## One update

Start with the fired detector set, with repeated bits reduced modulo two. At each t process all components of the current set for adjacency at distance ≤ 2t.

1. Ignore a component of diameter greater than 2t. Otherwise choose its least detector c in a fixed geometry order.
2. Use the columns centered within 2t of c. Seek a binary sum whose detector support is exactly this component. Keep all rows, including detectors outside the ball. This sum is a *lift*. The added columns need only be a consistent binary explanation.
3. If it exists, erase the component and accumulate the labels of the lift by XOR. Otherwise keep the component unchanged. Make every pivot choice from geometry and H alone. Unresolved syndromes at the last scale can be flagged as failures.

The small pre-pass in [the route check](../php/walk_signed_distance.py) is optional. It uses t = 2, restricts columns even further to the hits' bounding box and skips ambiguous local solutions. In a streaming version any preliminary tie rule must also be fixed by the available prefix. A filter can make other local cancellations if they admit exact bounded lifts. Pairing across a port by dropping an outside detector would violate this requirement.

## Why the update works

Decompose the *actual* faulty locations, unseen by the decoder. Set E₀ to them. At step j connect Eⱼ within distance 3t and remove whole components of diameter ≤ t to obtain Eⱼ₊₁. The following invariant keeps the mathematical residual localized even when the decoder guesses incorrectly within a cluster.

After setting aside already treated silent words, represent the remaining syndrome by original faulty columns and all lifts accumulated on the remaining groups. At the start of step j every summand can be assigned within t/6 to an anchor of Eⱼ. Initially this is immediate. The optional single pre-pass also satisfies it, since r+4 ≤ 2r. Use a list modulo two so two identical columns assigned to different anchors need never be identified prematurely.

* Each of these summands has all its hits within t/4 of its anchor. Different analysis components have detector separation greater than 5t/2. They can neither cancel each other's detectors nor land in the same decoder component.
* For a component to be removed, its entire surviving syndrome has diameter ≤ 3t/2. If nonempty it is one decoder component, and all the assigned summands lie within 2t of its chosen hit. Their sum witnesses solvability. Combining these summands with the chosen lift gives a silent word supported in the same ball. If no hits survive, the summands are already a silent word around any component anchor. Set that word aside.
* A decoder component treated inside a retained group need have no relation to its true subclusters. Every added column is within 2t + t/4 of some retained anchor, via its chosen hit. This is less than 16t/6. Thus the invariant is restored. We never have to assume that the smaller guesses on a large component were correct.

If E at step J is empty, all detectors have cleared. The discrepancy between the actual faults and the lifts is a sum of the silent words just set aside. The rank hypothesis makes each contribution zero except possibly in Gᵢ when a ball meets the corresponding input. Call this a mark at i. This deterministic implication holds path by path.

## Noise bound and the price of exposed inputs

Use the [distinct-leaf witness argument](walking-threshold.md#counting-witnesses-without-independence) with B = 3, Q = 16, initial scale 12r and C = V(4 · 12r · 16)ᴰ. The first point at distance greater than t/2 lies at distance at most 3.5t. Each child tree extends less than (3.5/15)t < t/4. The factor 3.5 here ensures strict disjointness. The chance of a survivor after J steps is at most

\[
 \epsilon=M(Cp)^{2^J}.
\]

For T proportional to d this gives stretched-exponential suppression with exponent 1/4. The distance-only version gives 1/(4D). The constants are existence bounds.

A mark at i during step j requires some anchor of Eⱼ within 5tⱼ of its input center. Even for an empty syndrome we used a definite ball about an anchor. The witness of that anchor fits inside 6tⱼ of the center. The probability of simultaneous marks at k specified inputs is at most qᵏ with

\[
 q=\sum_{j=0}^{J-1} V(6t_j)^D(Cp)^{2^j}=O(p)
\]

uniformly in d for sufficiently small p. Indeed the witness regions of distinct inputs are disjoint, so apply the original probability assumption once to the union of their leaves and sum over choices of trees. This avoids conditioning the noise on any selected branch. For separate independent raw sign errors of rate η, tag those inputs as well and replace q by q+η. More general raw noise requires an explicit joint bound.

By the [odd dependency count](walking-fault-tolerance.md#what-distillation-removes), writing A for acceptance and F for the conditional output fidelity on a trajectory, we get

\[
 \mathbb E[\mathbf1_A(1-F)]\le \epsilon+35q^3+168q^5,
 \qquad \Pr(A)\ge 1-\epsilon-15q.
\]

Divide by the second bound when positive to bound mean infidelity on accepted outputs. Perfect behavior without a mark or large survivor includes certain acceptance, assuming the specified controller and valid closure. One level of 15-to-1 leaves a cubic resource term. Arbitrarily reliable output at fixed raw error requires further distillation or another method of suppressing that term.

## Causality and what limited nonlocality buys

For each candidate center read the active hits out to 4t. If any connecting path leaves its 2t neighborhood the first escaping hit is within 4t, so an oversized component cannot be mistaken for a small one. Otherwise compute diameter and the least member locally. Each affected hit or lift column is within 2t of that center. The change at a site therefore has dependency radius at most 6t at this stage, including the detector rows for its candidate columns when r ≤ t/12. The stages in reverse order have summed radius below 7T. Budgeting 10T plus a fixed microscopic margin also covers a pre-pass and local template construction. This bounds data dependence. It does not bound the number of local gates to solve the linear system or the latency of reducing sign parities.

The raw products for J and CHECK end early in their laps. A local solution for every column that can affect a decision is fixed once its dependency neighborhood is available. If all such neighborhoods, including the template geometry, lie in the common prefix before the choice, then the online decision equals the one computed by decoding any extension. Induct over the actual choices. There is no circular use of future branch bits to select a lift. L can be applied by propagating the chosen packet labels under the branches that actually occur. A partial window must never be closed using fictitious perfect future hits. The [causal audit](walking-causal-support.md) separates these information margins from computation and communication time.

In a scaling proposal reserve a fixed positive multiple of d for these margins, choose T sufficiently small compared with it, and keep extracting checks during any extra waiting. For an unbounded hierarchy the classical computation must still keep up. A few short links or extra protected laps can be costed separately. Neither the rank proof nor locality of the data implies that a serial FPGA implementation fits that budget. See the [box data path](walking-box-storage.md), [one live receiver](walking-consumption.md) and [classical noise budget](walking-control-bound.md) for the additional assumptions.
