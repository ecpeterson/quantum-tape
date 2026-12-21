# How much protection does classical control need?

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

[Factory theory](walking-fault-tolerance.md) · [Current link experiment](walking-early-rtl.md) · [Decision margins](walking-causal-support.md)

The classical side needs an error budget and a deadline. They are different constraints. A usable theorem can charge an entire attempt to the classical budget whenever a logical command or trusted classical result might be wrong. Then no claim about the quantum behavior of a half-executed seam is needed on that event.

Let δ be a bound on the probability of a classical failure in one attempt. Use the quantum proof on a coupled ideal-control history up to the first such failure. Add δ to the numerator of the accepted infidelity bound and subtract δ from the lower bound on acceptance. There is no independence requirement if the original stochastic bounds apply to the underlying fault slots. Include extra noisy quantum waits in the attempt. This conservative accounting is useful since a single corrupted high-level decision can affect many physical gates.

## Reliable regeneration with noisy links

Suppose the logic, timing and per-hop votes are reliable. Count every logical bit transmission at every hop, including all detector, frame, instruction, program, return and timing data in the specified model. Let there be at most K allocated transmissions. Assume local stochastic faults at rate p_c on individual symbol uses. Regenerate by majority at each hop from m odd repetitions. The probability of any wrong decoded hop is bounded by

\[
 \delta_{\rm link}\le K\binom{m}{(m+1)/2}p_c^{(m+1)/2}
 \le K\sqrt{p_c}\,(2\sqrt{p_c})^m.
\]

A broadcast may share a prefix. Count it once and budget a failure there as a whole failed job. If one physical fault can damage multiple repetitions, use separately faultable paths or a bounded-spread modification of the count below. Sending all repetitions through a single persistently bad component would break this assumption.

For a target η choose the smallest odd m meeting the first bound. With p_c < 1/4 and polynomial K, matching an exp(−c d^α) target costs O(log K + d^α) symbols per hop. For a fixed raw-state floor one may instead set η well below the permitted bad-output mass and use O(log(K/η)). The distance of the classical code need not equal d. Fixed triplication alone gives no vanishing asymptotic bound for a growing job.

Serial transmission keeps the same number of input pins. A naive path of H store-and-forward hops costs Hm symbol times plus regeneration and propagation delays. Parallel copies exchange those symbol times for lanes. Either cost must fit the information and actuation margins. No part of this estimate presupposes negligible flight time.

## A sufficient extension to noisy internal logic

Here is one existence construction for bounded fan-in, bounded fan-out synchronous logic. It permits permutations within a block of replicas and on the corresponding connections to neighboring blocks. It is expensive. Its purpose is to isolate the assumptions needed to protect the shared decoder itself.

Encode each Boolean signal as m copies, m a multiple of 256. A valid block has at most s = m/64 bad copies. Implement each two-input gate by m small circuits. For each input separately, each circuit takes 21 taps from its source block, majority votes, then computes that output copy. Use 21 permutations to distribute the taps. Require that every set of at most s incorrect copies corrupts fewer than b = s/4 of the majorities. Memory and relays can be implemented as identity gates.

Such a fixed choice exists. Choose 21 independent uniform permutations. For fixed sets of s sources and b recipients to break all b votes, each recipient needs at least 11 specified taps in the bad set. Within one permutation the draws are without replacement, so the probability of any specified pattern of k such hits is at most (s/m)^k. Union bound over tap choices and both sets. The probability the required property fails is at most

\[
 \binom{m}{s}\binom{m}{b}\,2^{21b}(1/64)^{11b}
 \le [(64e)^4 (256e)\,2^{21}/64^{11}]^b
 < 0.019^b .
\]

Enlarge smaller bad sets to size s. The same successful wiring can be reused. This is a combinatorial existence argument. Selecting and certifying a physical layout is a further step.

With valid inputs, fewer than s/2 output circuits see a bad majority. Suppose one gate block has at most a m fresh fault locations, including its logic and input links, and one such fault changes at most f output copies of this block. Assume a and f are bounded independently of m and local stochastic strength p_c on locations. This rules out a shared unprotected control, reset, clock or routing switch able to spoil a whole block. Failure of the valid-block condition requires at least k = ⌈s/(2f)⌉ fresh faults. Over K block operations,

\[
 \delta_{\rm logic}\le K\binom{am}{k}p_c^k
 \le K(128 e a f p_c)^k .
\]

This follows at the first bad block in time order, so long computations and adaptive choices do not require conditioning on independent incoming errors. K must cover possible blocks, or they must be indexed by common slots. The same argument covers fan-out implemented by separate bounded-degree gates and repeated storage refreshes.

The following interfaces remain explicit.

* Measurement ingress must produce a valid encoded copy of the reported bit. A shared wrong measurement can instead be charged once as a physical readout fault in the quantum model. An erroneous shared control word cannot be treated in that way.
* Each actuator needs its own reliable final decision from a valid block, or an independent local failure model whose effects are covered by the physical circuit theorem. A single unreliable voter driving the whole dock defeats the construction. The external pin similarly needs a trusted sampling and decoding convention.
* Permutations over a growing block have bounded degree but can have growing geometric range. Routing them by many noisy hops changes a, f or the effective link model unless regeneration is provided. The proof assumes the stated connectivity, synchronization, fault spread and delivery budget. It gives no constant-depth nearest-neighbor layout.

The current three lanes, five-by-five dock vote and shared decoder have [specific finite tests](walking-early-rtl.md#evidence-and-limits). They do not implement this asymptotic construction. A practical first choice is to set a target failure budget for an attempt, measure the actual classical fault domains, then allocate extra copies to shared decisions first. The required clock follows from the longest protected path and the quantum schedule.
