# A second way to check the mixed Y handoff

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

[Main audit](walking-proof-audit.md) · [Station and notation](walking-y-scaling.md) · [Independent checker](../php/walk_y_audit.py) · [Results](walk-y-audit.json)

There are two distinct risks at the launch. One is a systematic minus sign in the supposedly positive Y state. The other is a silent path from one of the old check boundaries through the mixed transition to the first moving join. Here are checks of both.

## Count the minus signs

Use the emitted layers of the last transition, numbered 0 through 12. Start with the **Hermitian** Y on the top row and left column times the specified Z readout product. Conjugate backwards, gate by gate. The checker uses explicit inverse Pauli tables independent of the original tableau routine. In particular a CZ acting on two X or Y factors introduces a minus exactly when one factor is X and the other Y. The H signs on a Y factor also matter.

In doubled coordinates put \(n=2d\). For a CZ the named site below is its odd endpoint. The negative gates have the following support.

| Layer | Gate | Sites | Count |
|---|---|---|---:|
| 12, 10 | H | \((1,1)\) at each layer | 2 |
| 9 | CZ | \((1,1)\) | 1 |
| 7 | CZ | \((1,n-1)\) | 1 |
| 6 | H | \((1,3+4k)\) for \(3+4k<n\), and \((5+4k,1)\) for \(5+4k<n-1\), \(k\ge0\) | d−2 |
| 5 | CZ | \((x,n-x)\) for odd \(3\le x<n\) | d−1 |
| 1 | SQRT_X | \((1,n-1)\) | 1 |

The total is \(2d+2\), always even. Only Z factors on fresh resets remain. The [checker](../php/walk_y_audit.py) checks the **locations** of the negative gates as well as the resulting sign. Both the displayed mask and actual gate contributions are local functions of the clipped side and anti-diagonal data in the [finite reduction](walking-y-scaling.md#why-these-identities-hold-for-every-odd-distance). Thus one can use its coverage of local configurations and count the displayed sites directly, without extrapolating total phase parity. This still relies on the locality and finite-coverage argument. The additional sizes 41, 63, 65, 81 and 101 are tests outside the original cutoff.

## A detector combination for an entire neighborhood

The [earlier argument](walking-cleaning.md#mixed-y-and-its-first-moving-join) pushes late faults through the transition and cancels pairs of changed records. We can also give an explicit linear combination of detector rows that works simultaneously for every allowed source column in a neighborhood. This avoids choosing a representative after seeing which pairs are present.

Use *undoubled* coordinates in this section. Meter coordinates are integral, data coordinates half-integral. Let \((s,t)\) be the center of the region in these coordinates, clamped to the square, **divided by d**. The table allows a further \(d/32\) in either axis beyond the indicated center regions. This contains the source part of a ball used by the [cleaning proof](walking-cleaning.md), including its constant gate margin. Values L and H in the table mean \(\lfloor d/4\rfloor\) and \(\lfloor 3d/4\rfloor\). Use row r for the X line and column c for the Z line.

| Center region | r | c | Selected old comparisons |
|---|---|---|---|
| \(s\le1/2,\ t<3/8\) | H | H | none |
| \(s\le1/2,\ t\ge3/8\) | L | H | Z |
| \(s>1/2,\ t\le5/8\) | H | L | X |
| \(s>1/2,\ t>5/8\) | L | L | none |

Every line misses the corresponding enlarged region by a linear margin for sufficiently large d. They are also separated from the patch edges by order d. At the handoff the stationary and moving origins coincide. Their relative motion during a cleaning ball is at most \(2(R+64)\) doubled units, much smaller than the line margins. Periodicity modulo pitch therefore permits the same choices throughout the moving part.

Write \(P_q\) for the contraction at the transition of old check q and \(Q_v\) for the new outgoing sign of check v. For each final record m let \(p(m),v(m)\) be its unique owners in P and Q. Define
\[
 \phi(m)=[a_m+b_m\le d]
 +[v(m)\text{ is X and }b_{v(m)}\le r]
 +[v(m)\text{ is Z and }a_{v(m)}\le c]\pmod 2 .
\]
This is the coefficient of m in the **shifted** reported Y sign. Across the port the added Q factors are matched by changing the successor's incoming lines using the real shared comparisons.

For every record in the indicated enlarged region,
\[
       \phi(m)=[p(m)\text{ is selected in the table}].
\]
To verify it, the first and last regions are strictly northwest and southeast of the anti-diagonal respectively. Both line conditions hold in the first region and neither holds in the last, giving zero. In the southwest region only the Z line condition holds. At and northwest of the anti-diagonal, the old and new check types have opposite names, so \(1+[\text{new Z}]=[\text{old Z}]\). To the southeast the types agree, including the shifted second record of an old diagonal product. The extra east and south records in Q follow the same rule by the [P and Q tables](walking-y-scaling.md#three-maps-of-the-final-records). The northeast region exchanges X and Z. These statements use the actual owner type, including any one-site offset at the edge.

For a ball reaching the end transition choose the sum of the selected old comparisons, back through the repeated old layers to a clean earlier report. Its action on the independent generators can now be checked directly.

* Every affected old report occurs twice in this sum or zero times. The old start of the sum is outside the ball.
* A data Pauli at an old cut meets either zero or two selected checks at the next comparison, including P. In the southwest the old Z checkerboard is complete up to the west and south edges. The absent southwest corner center has just one neighboring datum, itself absent. In the northeast the old X checkerboard is complete up to the north and east edges, and the northeast corner has the opposite parity. There are no one-ended edges of the selected type in the respective regions.
* A final record flip contributes once exactly when its P owner is selected. This equals \(\phi(m)\). A final data Pauli misses the shifted lines.

Thus the shifted Y discrepancy equals the selected sum of old comparisons on the **entire local span**, including combinations of old data and transition errors. It vanishes on silent words. This argument preserves the adjacent Q comparisons, which need not vanish separately. It uses the ordinary source flows to identify the old cut data columns. For an earlier ball missing the transition the clean preparation flows already give zero source discrepancy.

The independent checker reads the emitted detector and sign indices directly. It checks the table on the union of all enlarged regions for each choice at every odd distance 17 through 41 and four larger sizes. Removing one Y-sign term breaks both the phase and local parity tests.

