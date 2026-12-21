# Local correctability across the 35-lap circuit

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

[Rectangular circuit identities](walking-surgery-locality.md) · [Y launch](walking-y-scaling.md) · [Diagonal T input](walking-tip-audit.md) · [Sign verifier](../php/walk_clean_flow.py) · [Certificate](walk-clean-flow.json)

**Claim.** In the revised circuit a silent Pauli fault set in a sufficiently small spacetime ball cannot damage a protected operation, including an immediate split and perpendicular merge. Its only possible nontrivial signature is that of a single raw T input near the ball. The radius allowed here grows linearly with d.

This is a computer-assisted argument. The finite parts concern Clifford identities with bounded light cones and a finite logical program. The scaling step below uses explicit deformations of the logical lines and measurement products. The original two-choice atlas fails even when the circuit has this property.

## Precisely which circuit

Use the actual seven-slot pitch and seven-window NARROW route, all 15 installed S or discard choices, and the comparison ports of the [lap compiler](../php/walk_syndrome.py). Change the parked T resets and their first comparisons to the [inclusive diagonal prescription](walking-tip-audit.md). Use the [local extrapolation](walking-y-scaling.md) of the mixed Y launch on larger patches. There is no inserted waiting between windows. Continue a surviving output through d stationary rounds to the existing ideal stabilizer probe and score the output Pauli frame. This is a closed logical-output calculation. A computation that consumes the patch can replace the probe if its next operation satisfies the same interface argument.

Fix the actually executed branch string. Use an accepting continuation to score acceptance and output. H contains all **actual** comparisons with adjoining probe variables eliminated. L is the [linear error signature](walking-fault-tolerance.md#which-mistakes-matter), modulo the initial X redundancy. Write Gᵢ for the image of the span of the i-th selector and its phase mask Pᵢ. A fault set is silent if its summed H is zero. The statements are binary identities for arbitrary sums, with no bound on the weight of a fault set in the ball.

Use comparison time and the doubled lab coordinates, maximum norm, with circular horizontal distance. A conservative choice for all sufficiently large odd d is

\[
  R+64 \le d/256 .
\]

For any ball of radius R satisfying this bound we claim

\[
 Hf=0 \quad\Longrightarrow\quad
 Lf=0 \quad\text{or}\quad
 Lf\in G_i\text{ for an input within }16(R+64)\text{ of the center}.
\]

The additive padding is for one-gate spread, extraction light cones, the Y transition, and rounding. The distance to an input includes **time**. These constants are for proof, with no finite-performance implication.

The claim applies also to the enlarged graph of independent ideal-history generators in the [rectangle lemma](walking-surgery-locality.md#independent-ideal-history-generators), and to independent Y readout flips and Pauli components at source extraction cuts. A cut error may be moved through the remaining part of the local Y transition. It then contributes to both the final records and the output data. A single physical location can give many such generators. The noise strength is charged once at the location.

## Proof strategy

A sign is a Pauli flow from the incoming data to the outgoing data, with an XOR of reports. We may add any detector row to this flow without changing its value on a silent fault set. We build an equivalent representative that uses no operation in the fault box. Pick the representative **after** specifying the box for the proof. The decoder need never locate the true faults.

Think of the X flow through any square as a horizontal line and the Z flow as a vertical one. The same row r and column c, numbered 0 to d−1, will work in every active square of the entire job. Each parity measurement also has a free time coordinate. The time coordinate is needed because a product of checks joining two lines may cross the box even when the lines themselves miss it.

## Algebra inside a window

Pull each walking rectangle back to its own coordinates. A line l in either basis propagates in one step with a report product O(l). Write C and E for the first and last check signs of that step. For parallel lines l and l′ let S comprise all same-basis checks in the strip between them. Neighboring lines differ by one strip, by the checkerboard partition of each row or column. In binary notation,

\[
 l+l'=B^T S,\qquad O(l)+O(l')=C(S)+E(S).
\]

The [six-layer proof](walking-surgery-locality.md) gives the physical identities and a local replacement for each physical fault. In the equivalent projective history a change of description of the **same** one-step flow leaves the input and output Paulis and the net measured subset unchanged. This proves the same statement against arbitrary independent inserted data and report errors. Distinguish this identity from the next operation, adding a detector.

For consecutive steps in a rectangle, Eₖ(S)+Cₖ₊₁(S) is a sum of actual detectors. Thus an incoming parity of two parallel lines, Cₖ(S), can be replaced on silent words by

\[
 O_k(l)+O_k(l')+C_{k+1}(S).
\]

This advances the measurement by one step while transporting the two lines. Repeat to put the full product at **any** chosen round inside the merged rectangle. There is no attempt to move a product through the birth or death of the seam.

Consider a horizontal ZZ join. The coefficient of the measured parity toggles both Z lines. At the chosen round use the strip of Z checks between column c of the first square and column c of the second. At c = 0 this is exactly the d+1 new seam checks and all Z checks of the left square. The compiler may use incoming expansions in place of contractions for old checks. That difference is a compared row. In a freshly born complementary basis the compiler takes the current contraction. The other basis flows as **one** X line through both squares and the bridge. Its bridge factor at birth is fixed and at split is one measured X at row r. A vertical XX join exchanges the axes and bases. The physical toggles and signs at each endpoint therefore have local realizations on precisely these lines.

## Why immediate switches glue

Here is the bookkeeping that makes the line choices legal. In the dual calculation propagate each desired sign backwards. Inside a rectangle, crossing the parity sheet toggles the two coefficients in the measured basis by its coefficient. The two coefficients in the other basis must agree, because they are one line. At a destructive read start the read line with that readout's coefficient. At an ordinary preparation the remaining coefficient in the complementary basis must vanish.

The [finite logical calculation](../php/walk_clean_flow.py) carries all the output bits together as binary masks. It transposes the actual [NARROW correction table](../php/walk_route.py), checks equality on every joint line, checks every preparation, and compares the incoming coefficients with the actual frame transport. The slot table is independent of d. S in parallel owns the first D4 window, replacing its ordinary memory signs. D4 subsequently moves to D3. The measured S parity and the recipient Z term have the same coefficient after applying the S byproduct. DUMP uses neither. The physical T input sees exactly X coefficient 512 and Z coefficient 1024. These are the two permitted raw directions after propagation through the remaining job.

Changing a line on a square multiplies it by the strip of square checks between the old and new lines. At every cut the following identities account for the resulting factors.

* On an ordinary surviving square, the outgoing E of each strip check and the incoming C form the actual comparison. Equal line coefficients give equal strip coefficients.
* On an outgoing split, the shortened checks are the enlarged checks times the corresponding bridge readouts. Summing these extra factors over a strip leaves precisely the old and new bridge endpoints, by cancellation of the intermediate factors. This converts the old bridge sign to the new one. An incoming enlargement adds bridge factors fixed at reset. Both operations may occur at the same cut and in perpendicular directions. The comparison is still between the two expressions for the same square check.
* A destructive read uses its own E plus its transversal check product. An independent fresh preparation uses C alone for known checks. The two cases never need a comparison across a retirement and reuse of a site.
* At a lap port the two virtual probe signs cancel. The resulting E+C, including any bridge factors, is exactly the measured port. In the dual calculation `forward` on each earlier packet maps its outgoing coefficient to the successor's incoming one. The [13 pair checks](walk-clean-flow.json) verify this symbolically. At INIT only the X eigenstate flows are needed, since any initial X displacement after the first route is redundant. For S the parity and the routed Z byproduct cancel jointly, so the two source coefficients coincide and only the Y flow is needed. The earlier Y sign is carried into that same row. Propagating the equality onward through the remaining fixed program preserves it.
* At the very end the scoring probe supplies the actual check comparisons for the final strip. In the noiseless part of the endpoint the logical sign can be returned to its stated representative.

These identities are equivalent to multiplying an entire flow by detector rows. They do not require that the individual signs at a port are separately correct. In particular local Q-sign changes from the Y launch can cancel against the next gate's C-sign changes.

## Choose lines and times

Put U = R+64. At a time within the box, the lab x position of a moving column is the slot offset plus comparison time plus 2c+1 modulo the circumference. Each lap length is a multiple of pitch. The y position is the tape offset plus 2r+1 plus a displacement of at most one. Subtract the common walk and reduce modulo pitch. With the above padding, excluded positions for either axis lie in a circular interval of length at most 6U in doubled units. This includes the constant neighborhoods of the physical lines, both tapes, all bridge endpoints, and both sides of a port. At a change from a stationary slot to walking, or back, the origins agree at alignment and their relative displacement within the box is at most 2U. A conservative bound of 10U still suffices at such a meeting. A stationary T input away from alignment is handled separately below.

Consequently there are rows and columns missing the entire box. Even an interval of candidate indices of length d/8 contains an available choice. Each d-round merged rectangle has a round outside the time projection enlarged by the same constant. Put its parity sheet there. Other operations then involve only the chosen lines. Holding a fixed sheet at the first round would defeat this proof.

### Parked T

Each resource is stationary for d+1 rounds before the moving merge. Change from the fixed top and left representatives to the selected parallel lines using the appropriate check product in a clean stationary round. The shift is a one-step strip identity as above. If the box misses the first round, switch immediately there. If the box intersects the stationary region away from the handoff, choose the lines to miss its stationary projection as well. Only one parked patch can matter. A second excluded interval of length at most 10U still leaves choices.

If the box reaches the initial extraction, it ends well before the merge. Delay the shift past the box. Before that shift the fixed input lines can be replaced independently by the [diagonal and first subdiagonal representatives](walking-tip-audit.md#inclusive-diagonal-preparation), using only initially deterministic checks. In detail, use the alternate line from preparation through the clean switching cut, and include the changed strip product there. The difference is a sum of initial deterministic comparisons and the intervening successive comparisons. A nonzero X sign therefore requires the enlarged ball to meet both the top and the diagonal. A nonzero Z sign requires it to meet both the left and the first subdiagonal or seed. In either case the center is within 16U of the input, including time, by the two coordinate inequalities. In this case we may drop the two input directions modulo Gᵢ. All remaining lines still avoid the box. This argument covers errors that extend from the end of stationary growth into surgery, since those boxes necessarily miss the initial comparisons.

### Mixed Y and its first moving join

An independent [four-region construction](walking-y-audit.md#a-detector-combination-for-an-entire-neighborhood) gives fixed lines and detector coefficients for each neighborhood before specifying any fault values.

The [source calculation](walking-y-scaling.md) shows that faults entirely before a clean final transition give zero outgoing check and Y discrepancies. Such a box creates no extra restriction on the chosen lines. For a box reaching the transition there is an earlier clean ordinary source extraction, since the repeated prefix lasts 10⌊d/2⌋ elementary ticks. Use the actual repeated comparison rows up to the transition. They pin the changes of its old-check products P to zero. Hence the total change in final records is a union of pairs at (a,d−a) and (a,d−a+1) in half coordinates. This includes the effect of earlier data Paulis propagated through the transition.

For each pair the shifted Y sign changes by

\[
  1+[d-a\le r]+[a\le c] \pmod 2 .
\]

If there is a pair with a ≤ d/2 choose r near d/4 and c near 3d/4. Otherwise choose r near 3d/4 and c near d/4. All possible a in this box are within 2U of one another. The selected lines, even allowing rounding, miss the local output data errors, and exactly one indicator is true for every pair. With no pair, simply avoid the data errors. The choices are usable throughout the simultaneous route. In the case with pairs each chosen transverse coordinate is separated by order d from the fault box in the station's coordinate frame, also modulo pitch, since both lines are at least d/4−1 from the outer edges. The handoff displacement is at most 2U. The same lines therefore work on the moving side of the port. There is no extra stabilizer probe between the source and S.

Finally the T startup, the different Y transitions and any such other special events are separated by much more than 2U in time. The same ball cannot impose incompatible exceptional choices. This completes the claim.

## Scope and independent checks

The [record-level audit](walk-clean-flow.json) also constructs the new parity expressions from the actual detector coordinates and unshifted packet tables. It reduces their differences using the compiled rows at two open probe ports. At d = 3 it takes every row, column and merge time. At d = 5, 7 it includes both corners and displaced times. The simultaneous Y launch is held fixed in this check and tested separately. These checks are useful at finding compiler mistakes, especially duplicate bridge terms or early slot reuse. The handoff proof above is required in addition since two independent open-port checks could otherwise leave an unmatched probe.

This claim concerns the revised circuit and its signed data. It does not show that the old two-choice chart projection respects the data, or imply a numerical error threshold. The [decoder argument](walking-box-decoder.md) is a separate step.

~~~sh
python -m php.walk_clean_flow > docs/walk-clean-flow.json
python -m unittest tests.test_walk_clean_flow
~~~
