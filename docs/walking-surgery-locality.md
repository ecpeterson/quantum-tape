# A local circuit-to-history map for walking surgery

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

[Six-layer generator](../php/walk_circuit.py) · [Window compiler](../php/walk_tile.py) · [Local identities](../php/walk_surgery_locality.py) · [Finite certificate](walk-surgery-locality.json) · [Tests](../tests/test_walk_surgery_locality.py)

**One failed physical location can be replaced by a bounded group of errors in an ideal history of projective check measurements, with exactly the same detector and signed Pauli-flow effects.** Use the group as one fault in probability estimates. The map preserves simultaneous X and Z effects of a correlated two-qubit fault. Its range is independent of distance.

The statement covers the four CX layers with reset and measurement, on odd rectangular patches, during either walking phase or stationary extraction. It includes the [ZZ head](../php/walk_head.py), vertical XX, [NARROW](../php/walk_route.py), [parked approach and resource consumption](../php/walk_inject.py), same-layer bridge and whole-patch readouts, serial and parallel joins, and immediate handoffs. Each rectangle has one encoded qubit during extraction. At a shared cut identify equal stabilizer ports and use the actual branch. Mixed-basis Y production itself needs a separate calculation. The interface with its measured output can use the open identities here.

The reduction gives a way to **clean a physical sign**. Choose parallel rows and columns avoiding a small fault region in the ideal history, allowing changes of representatives by products of compared checks. The same sign is then clean in the physical circuit, after enlarging the region by a constant. The reduction itself does not establish that such a choice is always possible.

## One rectangular step

Work in doubled integer coordinates before translating the template. A rectangle of width w and height h has odd data coordinates and check centers at even coordinates. The displacement is v = (1,s) with s = ±1, or v = 0 while stationary. Work in either measurement sector b. In the Z sector the relevant data error is X, in the X sector it is Z. Write B for check incidence on old data, C for the contraction masks and E for expansion masks, **indexing each expanded check at q+v by its old center q**. The columns of C and E are the ordinary departing readouts in that sector. Exclude destructive measurements on translated data from these columns.

The trailing and leading sides for X are left and right. For Z they are the sides of smallest and greatest y in the direction s. The exact physical masks are

| Center | C at q | E at q+v |
|---|---|---|
| Trailing | {q} | {q, q+v} |
| Interior | {q−v} | {q+v} |
| Leading | {q−v} | ∅ |
| Stationary | {q} | {q} |

Let M be the departing sites read in b. In a moving step, an old data site (x,y) is read in X when x+y−1−s is 2 modulo 4, otherwise Z. Departing check sites are read in their check basis. A stationary step reads the check sites only. Define D as restriction of these record bits to old data, extended by zero on old data measured in the other basis. Thus D maps a single flipped readout to the same old data site or to zero.

For **every** logical X row or logical Z column ℓ let O(ℓ) record its transport sign from ℓ to ℓ+v. Then

\[
 C+E=BD,\qquad O(\ell)=D^T\ell .
\]

All sums are binary. Concretely, C and E differ by precisely the departed data in the old check support that were read in its basis. The transport sign uses exactly the measured sites on the old logical line. This includes the second Z column of a horizontal rectangle and the lower X row of a vertical rectangle, even when they lie in the interior. Two adjacent parallel lines differ by one full strip of b checks. Hence their transport signs differ by that strip's sum of C+E. Iterating gives any pair of parallel representatives.

## Why the substitution works on all signs simultaneously

Push the Pauli fault forward to the end of **its own** four CX layers. Let r be its anticommuting components on ordinary departing measurements. Let e be its components on translated data, including any data about to be measured destructively. Include a directly flipped classical report in the corresponding component. Perform this calculation in both sectors, maintaining the correlation.

In the ideal history, insert the following three errors in this step.

1. Insert the data error u = Dr just before projective extraction, after any fresh data or bridge preparation.
2. Flip the reported check bits f = Er without changing the state projected by the measurement.
3. Insert the data error e after the step, before split or retirement readout.

To prove equality take a signed Pauli flow. Its input and output supports, with the translation removed on output, and ordinary readout parity R are

\[
 P_{\rm in}=\ell+B^T\alpha,\qquad
 P_{\rm out}=\ell+B^T\beta,\qquad
 R=O(\ell)+C^T\alpha+E^T\beta .
\]

Here ℓ can be zero. These are the products of logical transport, old-check contraction and new-check expansion. In the ideal extraction the assigned outcome parity is α+β, since a measured check has the same ideal value on both sides of an extraction. The physical error on this flow is

\[
 R^T r+P_{\rm out}^T e
 =P_{\rm in}^T u+(\alpha+\beta)^T f +P_{\rm out}^T e .
\]

The right side is exactly the ideal-history error. A change of ℓ by a strip adds the same strip to α and β. The map to u, f, e never depends on this choice or on the logical label tested. For an ordinary consecutive comparison the first readout contributes Bu+f = Cr, and the next contributes f = Er, apart from outgoing data e. The ideal value of a newly born check may be random. This algebra needs only its measured value. It imposes no comparison to a fictitious known value.

The displayed form applies to the generated rows because they are built from those three primitive flows. More generally any composable stabilizer or encoded flow on a rectangle has this form. The b centralizer is spanned by the b checks and one b logical. The encoded coefficient is the same on input and output since transport of the other basis preserves commutation. Given the two supports, the record mask is unique by independence of the projected reset generators proved below. Products involving both bases use the binary symplectic pairing. Constant Pauli phases drop out of the fault signs.

## Seams, corners and ports

A join of two d by d squares uses a single fresh bridge line. For a horizontal join the parity basis b is Z and the bridge basis a is X. For a vertical join exchange X and Z and transpose the geometry. The pitch is 2d+2 in doubled coordinates and the merged dimension is 2d+1 data sites. These formulas require the odd distances of the generator. Both translations, including negative vertical displacement, preserve the same identities.

* The old b checks keep their supports. Each changed a check gains exactly two bridge data factors, fixed at preparation. Thus all previously known signs compare to contractions of the enlarged rectangle. At a fresh standard patch only the preparation-basis checks are known. At the diagonal preparation use only checks supported on matching initial data. None of these operations enlarges the spatial radius of a comparison by more than the ordinary check radius.
* There are d+1 additional b checks at birth. They lie at the two columns or rows either side of the bridge at alternating transverse indices. Each bridge datum occurs twice in their product. Each facing edge datum occurs once. To see this, each adjacent pair of transverse corner indices contains one of the required parity on each side, including the end intervals. Hence their product is the two facing logical lines. The first window uses that contraction parity plus a full strip of b checks on the first patch to reach the canonical parallel representative. A strip can use the incoming expansions or the current contractions wherever compared. The difference is exactly a detector. Single random seam values never have a known incoming sign.
* At split the old a checks are recovered by multiplying the enlarged expansions by the two bridge readouts on the gained sites. The extra b checks cease to be compared at this boundary. Each a logical through the rectangle consists of the two parallel a lines in the squares and **one** bridge site at that transverse index. This explains the bridge bit in the joint sign for every possible parallel representative. The two b logicals are already wholly on their respective sides.
* A retiring patch compares each check of the readout basis against its data readout parity, after including any bridge factors. Its logical uses the corresponding line of data reports. All these measurements are on the output side, even when they occupy the same physical layer as ordinary departures. Their errors therefore enter as e. A bridge or retirement bit that cancels from a sign product cancels in both models.
* A new join can begin in the very next round. At the shared data cut a shortened check, a fresh bridge extension or their product is just the same operator after multiplying by the corresponding terminal or initial single-site factors. This glues the two primitive flows. At a lap port first identify the outgoing and incoming stabilizer probes. XOR of their two occurrences removes the auxiliary probe. On parallel rectangles take disjoint unions. For the co-issued S case the first window's D4 extraction is replaced by the dock extraction and its actual output signs enter the next window, as in the [plan compiler](../php/walk_syndrome.py). There is no simultaneous second extraction on D4.

These identities give a row-by-row substitution. Summing such rows to form the chosen logical frame or using them inside an adaptive branch preserves the equality on that fixed branch. They do not provide a new choice of branch, which is a separate causal issue.

## Radius in the lab and the moving frame

Choose either endpoint of a physical location. The other endpoint is within one doubled unit in the maximum norm, and each remaining CX layer has radius one. The propagated r and e have radius at most five. Mapping r to u is on site and mapping to f adds at most one unit for an expanded check center. The current or next detector center is within one unit of such a physical readout or output datum by the local comparison formulas. More explicitly, an old report enters only C and E of this step and terminal reports enter only nearby split or retirement checks. An outgoing data Pauli enters contractions or data readouts at its next interface. All later detector flows have identity as input before the fault-free comparison pair and so cannot see that Pauli.

Thus a conservative bound for these rectangles is radius eight in doubled lab coordinates and at most one comparison later, or radius four in the bins floor(x/2), floor(y/2) used in the [rank test](walking-port-rank.md). In the moving frame one can add a doubled unit for the displacement across the time cut. Use the shortest lift across a periodic boundary. Offset and wrap are translations of the local template. Gates on multiple targets and idles have bounded multiplicity per space-time cell. A syndrome-free logical effect still has its local u, f, e support. It is not inferred from detector coordinates. These bounds apply to the CSS extractions and their own port terms. The range of the columns of a separate resource-production circuit must be checked separately.

## Corollary for a graph of elementary errors

The physical circuit columns can be enlarged to a family of formal columns for solving the binary equations. Give each departing record its own flip, each bridge and retirement record its own flip, and each surviving output datum an independent X and Z error immediately after a step. Use the actual signed labels of these columns. Every such CSS column has **at most two incident detectors**, even when both sectors are retained.

* An ordinary departing record occurs at most once in C and once in E. The translated assignments q−v and q+v are injective within their respective tables, and their odd-odd sites are disjoint from the even-even unshifted assignments. A stationary assignment uses the same site once in each table. A contraction can feed at most one comparison. An expansion can feed one next comparison or one same-step terminal comparison. Birth, death or missing initial signs can delete these occurrences.
* At split a bridge report is multiplied into exactly the shortened checks that lost this site. It has degree at most two by incidence of the enlarged opposite-basis checks. In the full shortened set the two end sites have degree one and all interior sites have degree two. A retiring data read likewise enters at most two comparisons of its basis.
* An X or Z on surviving data flips at most two checks of the complementary type in the next extraction. In a new join omit seam checks lacking a comparison. At an output probe retain the corresponding terminal incidence. Subsequent comparisons have no further sensitivity. A single data site in a rotated rectangle meets at most two same-type checks because only two of the four possible incident centers have that parity.

Labels may be nonzero even on degree-zero columns. They must be kept and tested. At a lap boundary identify the two occurrences of each shared comparison, including its incoming sign conversion. There is one physical comparison there. A fictitious separation of the two sides would give an incorrect graph.

From the support of at most two gate targets, each of the four local CX layers can at most double the number of affected wires. Thus **at most 64 elementary columns** suffice for one physical location, allowing both CSS components on each of at most 32 wires. All can be placed at that same step within five doubled units of an endpoint. They reproduce the intact syndrome and signed effects by Pauli propagation. The dual substitution above also applies separately to every elementary column. Consequently a local silent-space proof on this enlarged graph implies the corresponding physical condition with a constant radius enlargement. A counterexample in the enlarged space may require several physical faults. The 64 columns are not statistically independent events.

### Independent ideal-history generators

One can enlarge the graph further by allowing **arbitrary independent binary choices of u, f and e** at each ideal extraction. Keep the physical comparison indexing, with the same birth, split, retirement and port rules. Give each abstract check a reported value used for both its contraction and its expansion. It is the outcome of the ideal projective measurement, possibly flipped by its own f bit. There is no transport correction for a fixed line under the ideal translation. For **each** detector or signed logical flow define the three label rows to be Pᵢₙ, α+β and Pₒᵤₜ respectively, using the displayed dual formula. Thus even an f with no independent physical readout implementing it has an unambiguous signed effect. Replacing a line by a parallel line across one step adds the same check strip to α and β and preserves all three rows. Moving a strip across the comparison between steps adds the corresponding ideal detector rows, including any known bridge factors. Both statements hold identically for arbitrary u, f and e. A cleaning proof on this graph must use these ideal flow relations. Extra dependencies among recorded bits that happen to hold only on the physical image need not survive the enlargement.

* One u on incoming data after any fresh preparations affects only the compared input checks containing that site, at most two rows of B in its sector. On a new seam the unpaired birth contractions provide no additional detector. For a comparison using only this step's expansion the input support vanishes, so u produces no second copy downstream.
* One f affects at most one comparison using the contraction and one using the expansion. In an uninterrupted run this is the straight temporal edge between successive comparisons of the same check in moving coordinates. The expansion end can instead go to a terminal comparison in the same step, or be absent on a dying seam. A born check can lack the contraction end.
* One e on translated data affects only comparisons using a check containing that datum on the output side, at most two rows of B. At an immediate next join the surviving old checks retain their individual identities, with new bridge factors supplied by preparation. Fresh seam checks have no earlier comparison. At a split, a bridge site can belong to a retiring check and a surviving one, still at most two in total. Terminal single-site readout flips are included by taking e just before measurement.

Independence here describes the decoder's allowed explanations. The physical fault map lands in this space by u = Dr and f = Er with the actual outgoing e. Probability estimates continue to count entire physical locations. In particular one may not infer a physical fault probability from the number of temporal edges in a lift.

## Computer-assisted proof of the local identities for all odd sizes

The [verifier](../php/walk_surgery_locality.py) directly conjugates CSS supports through the four actual CX layers U. In the following relations b(S) means the product of b operators on S, and S(q) is the support of check q.

\[
\begin{aligned}
 U b(S(q)\cup\{q\})U^\dagger &= b(C_q),\\
 U b(A(q))U^\dagger &= b((S(q)+v)\cup E_q),\\
 U b(\ell\cup A_\ell)U^\dagger &= b((\ell+v)\cup O(\ell)).
\end{aligned}
\]

A(q) starts with reset q. In a moving Z step add q+(2,0) on the leading side and q+(0,2s) one check row back. For X add q+(0,2s) on the leading side and q+(2,0) one check column back. All added terms are extra resets in basis b. Aℓ comprises the translated line's intersection with the extra b resets. The verifier checks the ordinary measurement partition, gate disjointness and direction, the three relations, the two dual identities and agreement with the generated masks.

Finite tests suffice here because the **identities** are local. For the first two relations the sources lie within two units of q and the forward cone adds four. The masks in the generator use one-site neighbor tests and the one-site shift of the active checkerboard. A radius of eight therefore suffices. For a whole logical row or column, test membership separately at each output site, following its four-layer backward cone. Only a line within five units transversely can matter. Membership in the prescribed input, output and record supports inside that cone is local. All masks depend only on side distances clipped beyond eight and coordinates modulo four, with s fixed. In either dimension larger than 19 replace that dimension by 19, reproducing a local view by retaining the distance to a visible side or taking an interior coordinate of the same residue. Side length 2w or 2h is always 2 modulo four. Keep the offset of the chosen parallel line from the tested coordinate within the cone. Independent replacement in the two axes covers every corner and every rectangular aspect ratio. This reduction also covers the gate pairing and readout formulas. The strip and seam geometry follows directly from alternating parity as above.

One algorithmic issue remains because the generator computes some parities by elimination. On projection to the translated data, the propagated A(q) are independent b checks. For Z, take the least selected center column. The supports in that column are disjoint on its left data column and have nonempty intersection with it. No greater center column touches it. For X use the top data row of the least selected center row. Each remaining extra reset at p propagates to a single outgoing datum p and one departing measurement p−v, as checked locally. For a fixed basis the extra sites alternate along the leading edge. Each anticommutes with a neighboring opposite check touching none of the other extra sites. Hence they are independent modulo the b checks. Changing the reset generators from q to A(q) only adds extra generators. Thus the entire reset map has full rank on output data. The claimed expansion and logical parities are the unique solutions of the elimination in the [step generator](../php/walk_circuit.py) and the [lower X computation](../php/walk_tile.py).

The [certificate](walk-surgery-locality.json) uses 243 templates with both dimensions independently odd from 3 through 19 and each of the three directions. It includes 29,160 check identities in each direction of propagation, 5,346 thin logical transports and 4,860 neighboring-strip tests. The degree checks cover 30,942 ordinary departures and 58,806 data-component columns. Additional seam tests compare the identities at both orientations on nine square sizes.

An [independent regression](../tests/test_walk_surgery_locality.py) reads the actual Stim lap detector parities and propagates their sensitivities backward. It checks all elementary columns at each sixth layer and the physical error cones of every reset, readout, occupied idle and correlated CX in NARROW, T with the inclusive diagonal preparation, S+NARROW, DUMP+NARROW, INIT and CHECK. The test at distance five covers the tape wrap and both orientations.

~~~sh
python -m php.walk_surgery_locality > docs/walk-surgery-locality.json
python -m unittest tests.test_walk_surgery_locality
~~~
