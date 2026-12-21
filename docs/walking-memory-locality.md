# One physical fault in the closed walking memory

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

[Bridge](../php/walk_bridge.py) · [Step generator](../php/walk_circuit.py) · [Local identity check](../php/walk_memory_locality.py) · [Result](walk-memory-locality.json)

For every odd d ≥ 3, any number of rounds and either gait of `bridge(..., noise="circuit")`, a single failed location has a bounded set H of detector flips and two bits L and R. The bits satisfy

~~~
|H| mod 2 = L ⊕ R,       R = actual flip of observable 0.
~~~

All hits lie within radius eight in the comoving maximum norm of an anchor at the failed location. Each nonzero boundary bit requires that anchor to be within eight of that boundary. Multiple faults add these signatures by XOR. The statement covers arbitrary Pauli choices at failed one- and two-qubit locations and flipped classical readouts. This is a closed Z-check memory with a known input and destructive final Z measurement. The calculation does not cover a surgery interface or the signed atlas.

## The local measurement formulas

Use the doubled template grid of the generator before translating or wrapping it. Write q = (2i,2j) for an old Z center, S(q) for its data support and v = (1,s) for a walking step with s = ±1. The trailing row is j = 0 for s = 1 and j = d for s = −1. The leading row is the other one. The following sets of physical readouts contract the old stabilizer and expand the new one.

| Center | C(q) | E(q+v) |
|---|---|---|
| Trailing | {q} | {q, q+v} |
| Interior | {q−v} | {q+v} |
| Leading | {q−v} | ∅ |

For the stationary step v = 0 both sets are {q}. In the walking case, XOR all C and E sets together. Every nontrailing C term with i > 1 cancels the expansion for q−2v. On the trailing edge the two copies of q cancel. The remaining terms lie at template columns 1 and 2d−1. Call them O_R and O_L respectively. The reversed names arise because decoder x = d−i. In the stationary case both sets are empty. The logical Z update in `bridge` is exactly O_R.

### Why these formulas hold for all d

Here is a finite local identity proof using the actual CX layers. Let U denote the four-layer Clifford. View sets as Pauli supports, with union on disjoint sites. The [verifier](../php/walk_memory_locality.py) checks the three identities

~~~
U Z(S(q) ∪ {q}) U† = Z(C(q))
U Z(A(q)) U†       = Z((S(q)+v) ∪ E(q+v))
U Z(F_R ∪ B) U†    = Z((F_R+v) ∪ O_R)
~~~

F_R is the physical data column at x = 1 in doubled coordinates. A(q) consists of reset q and, on a leading row, the extra reset q+(2,0), or on the adjacent row, q+(0,2s). B is the extra reset (2,0) only on the northeast step. Stationary steps use no extra resets.

The finite reduction uses the generator's local geometry. CX conjugation propagates support by at most one doubled unit per layer. All proposed check sources and outputs start within two units of q, so a box of radius eight suffices even allowing for the one-site translated grid test in `_couplings`. For a whole-column identity check membership of each output site separately by its four-layer backward cone. Membership in O_R also uses only the displayed formulas within one unit. The layer masks inside any such box depend only on distances to each side up to eight and both coordinates mod 4. Indeed the old and shifted squares are clipped checkerboards, the extra resets are the unfilled shifted data sites, and the layer signs depend only on parity and the sum mod 4. At odd d > 19, reproduce any local view in d = 19 by keeping offsets within eight of either edge and otherwise choosing an interior coordinate of the same residue. This works independently in both axes since all side lengths 2d are congruent mod 4. Smaller odd d are checked separately. The 27 templates also check the X analogues, disjoint CX pairs and complete readout partition. Thus this check covers all local cases, including corners.

The expansion is unique despite the global elimination in `_flows`. On the outgoing data the propagated A(q) give independent Z checks. In a nonempty product, the leftmost center column exposes a nonempty left data column since the checks in that column have disjoint supports. Remaining extra Z resets each propagate to a single leading-row data site plus a departing measurement. Those sites alternate along the row, and each anticommutes with a distinct neighboring X check that touches none of the other selected sites. The extra columns of the elimination matrix are therefore independent modulo the Z checks. Exchanging axes gives the X argument. Since replacing reset q by A(q) only adds extra generators, the reset-to-data map has full column rank. The local solutions above are the ones returned by the circuit code.

## Propagate a fault only to the next interface

For an error in round t let r mark its flips of that round's Z readouts, and e its X component on surviving data immediately after the round. All inner products below are mod 2. The detector differences caused by this error alone are

~~~
t       C(q) · r
t + 1   E(q+v) · r  ⊕  (S(q)+v) · e .
~~~

The second line compares the new stabilizer's assigned and actual signs. Every later detector compares two consistent signs by the same flow identities. At the last noisy round the second line uses the destructive readout directly. The first round uses the initially known signs. The logical transport identity telescopes through every remaining noiseless step, so the final observable flip is O_R · r ⊕ (F_R+v) · e. Define L by the corresponding expression at the opposite edge. Every outgoing data site belongs to two Z checks except in the outer data columns, where it belongs to one. XOR of both detector rows now gives exactly L ⊕ R. This argument uses Clifford propagation and linear readout differences, so it also gives the sum rule for simultaneous faults.

Choose either endpoint (u,w) of a failed gate in the unshifted doubled coordinates of its round. Use anchor (t, d−floor(u/2), floor(w/4)), optionally clamping the column to the check grid. A gate partner differs by at most one unit per axis, and at most four CX layers remain. Every site in r or e is thus within five doubled units of this endpoint. The displayed detector supports add at most two units, giving the claimed conservative radius after rounding. Nonzero boundary flags similarly require proximity to physical columns 1, 2d−1 or their one-site translates. The moving strip has a unique local lift through a wrap. Six disjoint layers on a bounded-density lattice give a bounded number of location labels at each anchor. Circuit-level stochastic assumptions can therefore be placed on locations directly, without assuming independence of the detector hits or decomposing a correlated Pauli into separate faults.

~~~sh
python -m php.walk_memory_locality > docs/walk-memory-locality.json
python -m unittest tests.test_walk_memory_locality
~~~
