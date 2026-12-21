# The Y station scales by a local rule

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

The [adversarial check](walking-y-audit.md) gives the exact support of the minus signs and an explicit detector combination for late errors. It provides another check on the diagonal-pair argument below.

[Generator and finite verifier](../php/walk_y_scaling.py) · [Certificate](walk-y-scaling.json) · [Tests](../tests/test_walk_y_scaling.py) · [Detector-window test](walking-port-rank.md)

The mixed-basis Y station can remain on the tape. The [existing masks](../php/walk_source.py) determine a rule with **39 local classes**. The [extrapolated source](../php/walk_y_scaling.py) agrees with every odd distance from 3 to 17 in the pinned [Gidney archive](https://doi.org/10.5281/zenodo.7487893), including gate layers up to reorderings of disjoint gates, ordered measurement records, signed comparison rows, outgoing check signs and the Y sign. The circuit generator uses the three bundled sizes through distance seven and the local rule above seven, including in the [distance-nine and distance-eleven replays](walking-distance.md).

Two ingredients make a local proof possible. Earlier errors have zero outgoing signature once a clean final transition has projected the output. A late, locally silent cluster can affect the transition sign only by changing **pairs of records along one diagonal**. Sliding the two outgoing logical lines in opposite directions cancels their contribution exactly. This argument concerns the Y component of the factory proof. Across a joint measurement, the neighboring patch and the gate must admit compatible choices of lines.

## Circuit family and notation

Use odd d ≥ 5. The small d = 3 startup is a special compiled case and uses the existing bundle. In doubled lab units, data are at (2i+1,2j+1) and meters are at (2a,2b). Below we use the integer indices (i,j) for data, 0 through d−1, and (a,b) for meters, 0 through d. Row numbers increase downward.

* Start on the square missing the bottom-left data qubit. Use one ten-layer startup and (d−1)/2 ordinary ten-layer extraction rounds, then a thirteen-layer transition. It replaces the missing data qubit. The total is 5d+18 elementary layers inside a pitch of 12(d+1). The first 7d−6 layers of the pitch are free. The gate schedule uses only on-site operations and diagonal nearest-neighbor CZ gates.
* The local key of site (x,y) in doubled units is the residue of x+y modulo four, x modulo two, the four edge distances clipped at two and x+y−2d clipped to [−3,3]. The ordinary and transition site instructions are recovered from the bundled d = 5 and 7 templates. Each CZ belongs to the odd site and carries the other site's relative displacement. Ordinary masks are independent of the last key field. Startup modifies ordinary data resets and basis changes on one side of x=y. See `_masks` for the rule. No fitted size parameter grows with d.
* The old meters consist of every interior center and alternating sites on each side. West and bottom retain odd a+b. North and east retain even a+b. Corners are absent. The old checks are Z on odd centers, X on even centers, with their adjacent data clipped to the old square. Each one-site X or Z on old data flips at most **two** old checks, since there are at most two adjacent centers of each parity. The startup signs on the initially determined checks are fixed. All consecutive measurements of an old check are compared.
* The new check set is the ordinary [rotated patch](../php/walk_circuit.py), with X at odd centers and Z at even centers. West and east retain odd centers, north and south even centers. Transition meters include all new centers, plus the other parity on the east and south sides. Corners are again absent.

These masks adapt Craig Gidney's data for *Inplace Access to the Surface Code Y Basis*, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The circuit coordinates, final bases and signs follow the [pinned transformation](../php/walk_y.py). The continuation in distance, local identities and cleaning argument below are for this particular extrapolation.

## Three maps of the final records

Write m for the final measurement bits. For each old center q = (a,b) the following product P of transition records reads its incoming check, up to a fixed sign. Use XOR for products of bits.

| Condition, applied in order | Records in P(q) |
|---|---|
| a+b = d | (a,b) and (a,b+1) |
| a+b < d, or a=d or b=d | (a,b) |
| a+b > d even | (a+1,b) |
| a+b > d odd | (a,b+1) |

The fixed sign bit is one exactly when a+b equals d or d+1. Compare this signed value with the last ordinary record at q. All deterministic offsets drop out when computing fault-induced differences.

For each new center q, the output sign Q(q) uses its own record. Add the extra east record (d,b) if a=d−1 and a+b is odd. Add the extra south record (a,d) if b=d−1 and a+b is even. The outgoing logical Y on the **top X and left Z** representatives has sign

\[
 y(m)=\bigoplus_{a+b\le d} m_{a,b}.
\]

Each final record appears once in P and once in Q. For Q the extras are exactly the otherwise unused records. For P the first two rules fill the northwest triangle, the next anti-diagonal and the old east and south edges. Farther southeast, an odd center has its predecessor one step west and an even center one step north, except on the edges already taken by the second rule. The verifier checks both partitions against the gate masks.

The Q and y expressions are **preparation flows**. They hold for arbitrary incoming old data. In particular a Pauli carried in through a clean transition can flip both its final records and the outgoing data. The changes of the reported and actual output signs then cancel.

## Why these identities hold for every odd distance

This is a computer-assisted Clifford identity proof. The [certificate](walk-y-scaling.json) covers the 18 odd sizes from 5 through 39. It checks disjoint gates, live sites, both partitions and each of the following identities by direct signed conjugation of the displayed product through the elementary gates. At a fresh reset only I and Z may remain. The M layer may be moved past the last H layer since their targets are disjoint.

1. Startup prepares each old check with the recorded sign and gives the specified predetermined first values.
2. An ordinary round reads each old check and prepares it with that sign. A Pauli on one old data site propagates to the same Pauli on that site at output, with possible measurement flips.
3. P reads the old checks with the indicated signs. Each outgoing check times its Q readout pulls back to identity on the old data. The analogous signed product of Y and its readout also pulls back to identity.

For completeness, the following finite reduction explains the cutoff. The ordinary and startup tests depend only on the square boundaries and the main diagonal. The transition and partition tests use the square and the opposite diagonal. The ordinary-mask lookup verifies the absence of any second-diagonal dependence in the startup test. For each test take z=y or z=2d−y to make its relevant diagonal x=z. Let n=2d. At each site use the two residues x,z modulo four, the four distances to the sides clipped at L = 18, and x−z clipped to [−L,L]. Sites on the doubled grid include both sublattices.

A local identity and its sign depend only on that key. The initial support is within two units of the named center and at most five CZ layers extend it, by one unit each. Reading a nearby gate mask may require looking at its adjacent endpoint, so allow radius eight. The startup comparison x>y and the transition test x+y−2d change by at most two per unit radius. For the transition mask a site using the clipped diagonal key lies at distance at most seven from the initial center when queried along the five-layer propagation, since its CZ owner is one of the two endpoints of the traversed layer. In particular 2·7+3 ≤ 18. The other coordinate tests, reset conditions and boundary checks need less. For the **global Y** identity, check the input Pauli at each site separately by tracing its bounded cone. Each gate's contribution to the phase of the evolving Pauli product is also local by the same cone bound. Operators on different sites commute. The total sign bit is the XOR of the one- and two-site conjugation sign bits. The initial Y at the intersection of the logical lines already includes the conventional factor i in iXZ.

To justify finite coverage, the number of sites of any such key is a polynomial of degree at most two in (n−66)/4 for n = 66,70,74,… . A coordinate is either fixed near an end or lies in [L,n−L]. If both are fixed there is no remaining count. With one interior coordinate, imposing the clipped diagonal difference cuts out a point or interval, with fixed residues and eventually linear count. With two interior coordinates an exact difference gives a line. A saturated difference gives a triangle with one inequality x−z ≥ L or z−x ≥ L. Substituting the two residues and dividing by four leaves a triangular sum of consecutive integers. These formulas already apply at n = 66 since 66 ≥ 3L+8, leaving room for the two residues even in a saturated triangle. Thus any key present at a larger size occurs at least once among 66,70,74, otherwise its count polynomial would vanish identically. For the global sign, sum counts weighted by each key's number of negative contributions. This integer-valued quadratic has even parity everywhere if its first three consecutive values are even, by the finite-difference formula in the basis 1, k, k(k−1)/2. Those tests are d = 33,35,37. Smaller sizes and a further d = 39 are explicitly checked. A separate integrated test constructs the whole d = 19 unitary and measurement circuit and checks its signed flows and all detector parities in Stim.

## Locality and cleaning

For a fault during startup or an ordinary round, propagate its Pauli through the remainder of the current round. There are at most four local CZ layers. The resulting old data Pauli does not spread under later ordinary rounds, by identity 2. Its check flips agree with all subsequent old readings, so it can contribute only to comparisons at the faulty round and its successor. If the successor is the transition, the P contraction gives the same cancellation with the next old values. Any earlier fault gives **zero** outgoing check and Y discrepancies across a clean transition, by identity 3. This accounts for long-lived changes in raw meter results. A detector difference is local even when the individual results are not.

For a transition fault the actual data Pauli and the changed records are supported within five CZ steps of its targets. P and Q add at most two units. In all cases, including a fault just before the transition, one may conservatively enlarge the old spatial box by 16 doubled units in each direction to include the affected final meters and data, including the second endpoint of a faulty gate. Consecutive measurement layers are at most 13 elementary ticks apart. The final comparison with the next template uses its ordinary incoming port. This gives a constant-radius source column in comparison time and space, apart from the label bit itself.

For a decoder built from edges, split the *output effects* of a faulty layer as follows.

* An old flipped meter enters its own comparison if present, and the next comparison. The last old meter enters the P comparison.
* Each old residual data X or Z contributes at most two checks at the next comparison by the incidence bound. This includes the transition by the P contraction. Its later Q and Y label differences vanish by the arbitrary-input identity.
* An individual final record change touches one P and one Q row, plus its bit in y. An outgoing data X or Z toggles at most two ordinary check signs and the corresponding intersection with the logical lines.

These are formal columns, including the case of a lone detector on a boundary. There are only a bounded number of such columns per physical fault. To apply the cancellation proof to arbitrary sums of these columns, restore each old data edge to its defining data Pauli, then propagate through the remaining clean gates. This recovers its full changes to the final measurements and outgoing data, with exactly the edge's specified signature. In particular an old edge ending on P can contribute to Δm even though it was represented without an outgoing Q or Y discrepancy. In probability estimates retain the original location as the common cause of the edges it produces.

Consider now a **silent** fault set, including the case of a set crossing into the subsequent gate. Work with differences relative to the same noiseless record branch. If every source fault is earlier than the transition, the clean transition already gives zero source label and outgoing check discrepancies, irrespective of how those earlier errors were grouped. Otherwise suppose the box is short enough that an old measurement round precedes its first fault. Any duration less than 10⌊d/2⌋ elementary ticks meets this requirement for a box hitting the final transition. Silence on the ordinary comparisons pins the differences in the last old readings to zero. Hence PΔm=0 by the transition comparisons. Here Δm includes the **total** changes propagated through the transition, including those caused by old data errors.

The P partition forces all nonzero Δm to be unions of the pairs

\[
 (a,d-a),\quad(a,d-a+1), \qquad 1\le a\le d-1.
\]

Each pair flips y once and toggles exactly the X check at (a,d−a) and the Z check at (a,d−a+1) in Q. Move the X representative from the top to row r and the Z representative from the left to column c. This multiplies Y by all the X checks with b ≤ r and all the Z checks with a ≤ c. Each pair's contribution to the new reported Y sign is

\[
 1\oplus [d-a\le r]\oplus[a\le c].
\]

Choose lines avoiding the enlarged box. If it meets the anti-diagonal choose X strictly above with Z strictly to the right, or X strictly below with Z strictly to the left, with a one-site margin for the pair. Either choice cancels every pair, and the outgoing data Pauli also misses both lines. Such a choice exists whenever the enlarged spatial box has diameter less than d/3 in index units for sufficiently large d. If neither choice were possible the box would have to span opposite edges or reach the northwest or southeast corner as well as the anti-diagonal. More explicitly one can take (r,c)=(0,d−1) or (d−1,0), and at least one avoids the box in this case. If the box misses the anti-diagonal there are no pairs and any two avoiding lines suffice.

Thus the **true relative Y label is zero in these representatives**, while the outgoing Q signs can still have local differences. Across a port the successor must use the same representatives and the actual shared comparisons. No ideal measurement at that port was used. For a standalone source with perfect check closure, one may translate back to the original Y using those comparisons. In a gate proof one must instead carry the chosen lines through the surgery or use guard rounds. An optional buffer of d−1 six-layer stationary rounds fits after the transition in the same pitch, leaving d leading empty layers. This is an alternative scheduling allowance, absent from the generated source.

## Reproduction

~~~sh
python -m php.walk_y_scaling
python -m php.walk_y_scaling --archive /path/to/circuits.zip > docs/walk-y-scaling.json
python -m unittest tests.test_walk_y_scaling
~~~

The archive is needed only for the historical comparison. The generator reads the existing local masks. The finite Clifford verifier needs Stim.
