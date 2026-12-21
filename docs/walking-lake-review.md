# Stress tests of the two-ring fault-tolerance argument

[Adaptive statement](walking-lake-adaptive.md) · [Threshold argument](walking-lake-threshold.md) · [Reproduction](walking-lake-proof-checks.md)

**Verdict.** I found no asymptotic obstruction to stretched-exponential
suppression for the protected part of the current bounded program in
the stated model. Two convenient timing simplifications fail at
arbitrarily large distance. The source proof also needed a local
guarantee on the actual corrections. The simulator now checks it.
A single 15-to-1 stage retains its [raw input floor](walking-lake-adaptive.md#a-sharp-obstruction-and-an-exact-check).

## What breaks

| Change to the claim or machine | Witness | Consequence |
|---|---|---|
| [Cap the time each upper level remembers a split](walking-lake-erosion-review.md) at $G$ comparisons | At most $4\max(3,G)+3$ faults along one physical string at the split | At sufficiently large $d$, both charges escape through opposite lips. NARROW completes with the wrong Z on F0. |
| [Shorten the Y source](walking-lake-launch-review.md) to $L$ stationary CSS rounds after its transition | Two report errors per round, two at transition and a final data Z | No internal hits. The consumer's S arm releases with a wrong $Z_0 Z_4$. The current length makes this attack cost $d+4$ faults. |
| [Allow an approximately minimum global cost](walking-lake-matching-review.md) | Replace a one-edge answer by the rest of a logical string, with many unrelated correct pairs elsewhere | The ratio to optimum can tend to one while a T sign is wrong. The witness uses an adversarial solver. PyMatching passed the checks here. |
| [Demand the same random-tape transcript or zero residual](walking-lake-feedback-review.md) | One silent X discrepancy on a newly initialized factory input | A real schedule and the final frame decomposition change. The corrected conditional operator stays exact. |
| [Discard the pending comparisons at output](walking-lake-feedback-review.md#the-last-tick-really-needs-an-output-interface) | One fault on the last occupied idle | No reported syndrome yet. The provisional bare sign can be wrong. Continuation through a matching destructive read or the normal scoring probe recovers this example. |

Why the first two examples matter for asymptotics follows from the
noise model. Plant the specified $k$ faults together with probability
$p^k$ and otherwise run clean. Any specified subset of $j\le k$
locations is all faulty with probability at most $p^j$. Thus a
fixed cap permits a constant failure floor, and a logarithmic cap
permits polynomial failure probability. Both contradict a bound of
the form $\operatorname{poly}(d)e^{-c d^\eta}$ for **every** $\eta>0$.
An upper bound of $O(d^\alpha)$ on the fault count alone does not
rule out smaller positive exponents. The examples do not say that
the present numerical choices are optimal or that these failures
are typical under independent noise.

## What got stronger

1. [Erosion](walking-lake-erosion-review.md#rechecking-the-growing-stack-argument).
   The proof charges the same two surviving histories across three
   protected intervals. I checked the timing, persistence and divider
   inequalities with unbounded integer variables. Twelve groups of
   implications passed Z3, including a satisfiability check of each
   premise. The mapping from cell dynamics to those premises remains
   mathematical work.
2. [Source signs](walking-lake-launch-review.md#a-family-of-y-sign-representatives).
   There are $d$ equivalent Y-sign representatives that use staggered
   old extraction times. Each physical fault touches only a bounded
   number. This gives $\Omega(d)$ faults for a wrong Y with every
   detector and departure check silent, even for disconnected
   supports. A clean cut in the isolated component handles the open
   departure. A linear suffix is also enough to get a residual local
   Pauli of weight proportional to component size.
3. [Source matching](walking-lake-matching-review.md#the-componentwise-test).
   The graph compiler checks labels directly against physical Pauli
   propagation. The decoder reconstructs each prediction from checked
   edges. For a long or inadequate proposal an integer computation
   supplies an independently verifiable cut packing. This gives the
   needed component size bound without trusting fast-solver precision.
   The expensive case can involve many integer matching solves.
4. [Adaptive feedback](walking-lake-feedback-review.md#exact-factory-identity-including-marks-and-rejected-outcomes).
   The branchwise calculation allows simultaneous open signs on the
   resource, port and data. It covers every CHECK projection and
   arbitrary mixtures of marked rotations in the Pauli model. It
   also explains why the simulated parity coins are fair.

With these conditions, the [source counting argument](walking-lake-source-bound.md#counting-the-remaining-errors)
gives an effective local stochastic walking rate tending to zero with
$p$, a source exception probability $O(A d^3)e^{-\Omega(d)}$ and raw
mark strength $O(p)$ for the modeled source faults. A separately noisy
T seed contributes its own term. For the seven-request job with three
attempts per request, the proposed bound for abort, exhaustion or wrong
release can therefore be written

$$
 O(d^3)e^{-\Omega(d^\eta)}+O(q^3),
$$

for sufficiently small fixed noise, with a possible reduction of
$\eta$ to at most one. Here $q$ bounds the joint strength of raw T
marks. Three seed faults [can actually attain the cubic order](walking-lake-adaptive.md#a-sharp-obstruction-and-an-exact-check).
The first term is the one that distance alone suppresses.

## What this still assumes

The family has fixed program bounds, faithful classical logic with
enough time and storage, the specified launch interfaces, circuit-level
local stochastic Pauli faults, and one ideal recovery at the final
scoring boundary. The analysis uses the existing signed circuit,
one-plane motion and first-interaction arguments. The tests and
integer certificates do not constitute a formal verification of that
entire chain. No timing measurement here establishes that the source
solver can always keep up with the quantum clock. Replacing full
resolution by [coarser upper grids](walking-lake-density.md) changes
precisely the transfers and switch timing that these attacks exploit.

## Reproduction

~~~sh
python -m tests.check_walk_lake_proof
python -m tests.test_walk_lake_erosion_review --symbolic
python -m unittest tests.test_walk_lake_view tests.test_walk_lake_examples
~~~

The symbolic command needs Z3. The saved CCZ reproduced byte for byte.
All 62 parity programs and the saved viewer records reproduced their
recorded values. The CCZ had 247 empty internal source syndromes. The
parity programs had 1,922. The four handoff viewer cases together
had 142 empty and 12 nonempty, short-certified source syndromes.
These particular replays do not exercise the long path. The
[dedicated tests](../tests/test_walk_lake_source_certificate.py)
supply long valid and deliberately bad proposals.
