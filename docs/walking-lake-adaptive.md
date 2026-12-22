# Fault tolerance across decisions on the two rings

[Walking argument](walking-lake-threshold.md) · [Live processor](walking-lake-pair.md) · [Program](walking-lake-program.md) · [CCZ](walking-lake-sequence.md) · [Exact checks](walk-lake-adaptive.json) · [Regression map](walking-lake-proof-checks.md)

**The protected part and the raw inputs scale differently.** The argument
below extends the proposed walking bound to the adaptive CSS computation,
including the live Bell port and the next request. With the present single
round of distillation, increasing the code distance alone cannot make the
whole computer arbitrarily reliable at fixed nonzero seed noise. Three
seed errors suffice for a wrong released CCZ at *every* distance.

The [adversarial review](walking-lake-review.md) gives attacks on
several weaker assumptions, a stronger Y sign proof and the certificate
now used for each source correction.

The optional [cultivated source](walking-lake-cultivation.md) is another
finite resource preparation. Treat its conditioned logical error and
the joint distribution of residual errors on its open face as separate
hypotheses. The 15-to-1 seed argument below does not cover this source.

## Proposed bound

Use the current [full-resolution hierarchy](walking-lake-density.md),
`Calendar.scaled(d)` and `Run.execute_sequence`. Take an ideal data input,
faithful classical processing and communication, the programmed geometries
in comoving coordinates, and one ideal terminal comparison and drain for
the entire job. Use off-board verified contracts for every corrected
control history. Parsing bytes by itself gives no such guarantee. Allow
an arbitrary input state including entanglement with other systems.
This argument concerns the signed Pauli circuit model. It assumes the
sources meet the prescribed ports. Lab placement of a working launch
station, classical faults and a terminal interface without a probe
remain separate questions.

Let $N$ count all requests, let $F$ index the parity-phase and `TakeT` requests,
and put $A=\sum_{i\in F}\ell_i$ for their total attempt budget. The
[standalone Clifford and readout requests](walking-lake-hadamard.md)
and [Measure and When](walking-lake-auto-t.md) need no factory attempts.
Let $U$ count direct T resets on D4. The [parity packet](walking-lake-parity.md)
consumes a resident state. A frame-only When contributes no walking volume.
Any new Y launches must obey the same source assumptions. Currently $N\le16$, $\ell_i\le3$.
Use the following noise hypotheses.

* Walking circuit faults are local stochastic Paulis, including faulty
  reports. A faulty two-qubit location costs one fault. Include in this
  set any equivalent **local** Pauli errors supplied by the sources at
  their departure cuts. The joint strength is $\rho$.
* In addition a T port can carry a **mark**, an arbitrary logical Pauli
  on its ideal T. For any specified $k$ distinct raw T slots, the
  probability that they are all marked is at most $q^k$. Slots are
  indexed by request, attempt and rotation before seeing the run.
  A Y sign fault needs its own protection.
* Allow exceptional launch and reader events of total probability at most $b$.
  Include the [destructive reader term](walking-lake-reader-bound.md) once
  per potential MY site and charge its equivalent final-idle Paulis in
  the joint walking bound. With at most $N$ reader visits the added term
  is $O(N d^3)\exp(-\Omega(d))$ at sufficiently small physical noise.
  The two preceding bounds can be joint bounds with the complement
  of that event. Neither requires conditioning on successful matching,
  measurement outcomes or release. The [source argument](walking-lake-source-bound.md)
  gives sufficient conditions for these hypotheses.

Import the local identities, erosion and first-interaction estimates of
[the NARROW argument](walking-lake-threshold.md#2-what-can-one-isolated-group-do).
For small enough $\rho$ and large odd $d$, write

$$
 \epsilon=b+M\exp(-c d^\eta),\qquad M=O((A+N)d^3),\quad c,\eta>0.
$$

For a job with a fixed verified target on success, the following are
**unconditional** bounds.

$$
\begin{aligned}
 \Pr[\text{receiver abort or erroneous release}]
   &\le \epsilon+Uq+A(35q^3+168q^5),\\
 \Pr[\text{no release}]
   &\le \epsilon+\sum_{i\in F}(15q)^{\ell_i}.
\end{aligned}
$$

An erroneous release means that the corrected conditional operator,
including the advertised frame, differs from the requested one up to
an overall scalar. For a quantum output the first bound also bounds
release-weighted entanglement infidelity. With a terminal read the
corresponding success criterion is the requested product measurement
on the corrected output, including its classical labels. The outcome
itself can be intrinsically random. For a bound conditioned on release divide
by a positive lower bound on the release probability from the second
line, when available. Count $\epsilon$ once for the union of both failure modes. With
ideal sources $q=b=0$ and $\rho=p$, so the probability of *any*
unsuccessful job is bounded by the walking term alone. No numerical
threshold or minimum operating distance follows from this estimate.

For the seven-request CCZ, $A=21$. Both the wrong-release term and
the exhaustion term can be cubic in $q$. Forcing a strike in a
[demonstration](walking-lake-sequence.md) is an intervention, outside
this rate calculation.

## 1. Freeze the transcript, including the mistakes

Take the schedule actually issued, including every S or discard, all
retry outcomes, register writes, addresses and FIX suffixes. Evaluate
its **sign differences** with the geometry fixed. Keep the entire
measurement transcript when reasoning about an earlier decision. In
particular deleting faults in this calculation never runs the controller
again on altered inputs. If it already aborted, complete the current
physical schedule with arbitrary admissible choices ignoring the stop
flag. The flag is sticky and does not steer the cells. A proof that no
timeout occurs there rules out the original abort.

The motion can be nonlinear. The physical sign differences on a fixed
schedule are linear, as are the effects of exits, live charge parity at
a chart change and the packet maps once the motion history is given.
For two noninteracting histories these contributions XOR. The task is
therefore to show that each removable group pays the right **linear
functionals at their actual deadlines**. It would be too strong to
require equal truth and estimate words on every block boundary. It
would also be wrong to assume the actual schedule had been selected
independently of faults.

## 2. The geometric argument is local to one change

Write $B$ for the sum of the timers and $H=4\lceil 2B/4\rceil$ for the
physical slot. Both are $\Theta(d)$. Let $\Delta$ be the delay to one
stored plane and $T$ its timer. We have $\Delta+T\le B$. The
[interpreter](../php/walk_lake_pair.py) serializes different kinds of
layers and runs disjoint operations of one kind together.

| Physical operation | Time to the next layer |
|---|---|
| Ordinary preparation | $H$ rounds on the prepared patch |
| Source launch | $H$ rounds reserved, then $H$ walking from the port |
| Join at $J$ | Split at $S=J+H$, next layer no earlier than $S+H$ |
| Read | $H$ rounds ending in the read, then $H$ on the survivors |
| Read followed by a fused Z birth | $H$ up to the read, a pitch for a parked reader if present, then $H$ on the new and surviving patches |
| Empty memory block | At least $H$ of memory |
| Standalone When | No walking operation |

The [live timing regression](../tests/test_walk_lake_adaptive.py)
executes all 544 paired reservations at distances 7 and 19. It checks
the spacing between physical switches and the actual read times of
the meters with clean source stand-ins. Revolution padding only adds time. A source and ordinary preparations
queued together have their reserved time before the walking births.
Work slots are vacated before reuse. A request boundary has no physical
switch of its own. The condensing join uses $J+2\Delta$ and the split
uses $S+\Delta$. Transverse links run from $J+\Delta$ to
$S+\Delta+T$ (exclusive). Thus all link grace periods end by $S+B$.
The local chart can be retired safely at $S+H$. A retired lifetime
has no further comparisons, so its last possible descendants expire
within the guard. A fresh lifetime gets fresh indices.

For a group of diameter $s\le\epsilon_0 d$ choose $\epsilon_0$ small
compared with the fixed erosion and propagation constants. Its entire
isolated history lies in an $O(s)$ neighborhood. In applying the
[NARROW cases](walking-lake-threshold.md#a-switching-boundary) this is
a bootstrap on the deterministic clearance budget, with the geometry
specified throughout that budget. The neighborhood encounters at most
one physical switch in time **on a connected chart**. With a fused
Z birth the old and fresh histories are distinct charts. Their terminal
and initial comparisons never share a site ID, even at the same tick.
The stationary appliance has exclusive physical access during its pitch.
The spare bank receives the new history from birth through the guard.
Copying that full state back, including ages, fields and signs, is a
renaming in the comoving reference. No link is allowed to touch it before
that guard finishes. Simultaneous operations use disjoint patches. Where distinct patches are physically close but have no link,
partition by the actual connected charts. Faults across a joining seam
belong to its rectangle. The wrap W6–W0 unwraps locally. Turning and
exchanging the two CSS axes gives the other contact orientation.
An ideal source cut plus a local Pauli uses ordinary memory comparisons
from birth, with the Pauli's syndrome as the initial pending row.
No temporal absorber is offered there.

The [destructive Y station](walking-lake-parity.md#destructive-y-read-without-a-helper)
keeps both final comparisons, with no temporal absorber in either sector.
The [reader reduction](walking-lake-reader-bound.md) moves a small
component to local Paulis at the final walking idles and a harmless
stabilizer. It uses the reversed graph including the linear CSS lead-in,
the signed reader relation and the same matching assumptions as the launch.
Larger components contribute to $b$. This step retains the pending
expansion, both sign sectors and the incoming decoder state. It does
not require an independently clean input. Use the
[admitted station profile](walking-lake-buffer-bound.md) for uninterrupted
acquisition. A hardware pause that extends the noisy quantum history
would require an explicit additional history.

Thus the same interior, divider, wall, temporal and delayed-link
estimates apply. The part requiring a new check is the *sign* paid by
the group when it reaches those walls.

## 3. Signed surgery with a moving reference

Select one scalar output functional over $\mathbb F_2$. Use a pair of
coefficients per patch for X and Z discrepancies. An X discrepancy
changes a Z read or ZZ contact. For an X read or XX contact exchange
the roles. Pull the functional back through the actual ordered
measurements.

* A CSS read of weight $\mu$ supplies $\mu$ on that discrepancy and zero
  on the other. A Y read supplies $\mu$ on both discrepancies. A preparation must kill any discrepancy in the prepared
  stabilizer. For Y the two weights must agree. T has two open inputs.
* A join of weight $\mu$ adds $\mu$ to **each** measured-sector weight.
  The two transverse weights must already agree. This last equality
  makes it legitimate to track the concatenated transverse line on A.
  Two individual transverse bits may disagree with another choice of
  representative.

The [reverse check](../php/walk_lake_flow_check.py) does this for the
bit masks in `columns`, hence for all linear combinations at once.
It compares the result to the desired input action, checks contact
orientation and checks the simultaneous slot reservations. The current
catalogue gives 111 templates, including 30 linear routes, H4, all 32
terminal read masks, TAKE, both PAR and both DIR suffixes and 26 read-and-replace choices. There are
391 joins, 557 reads, 378 CSS preparations, 13 source preparations and
544 possible paired reservations including conservative combinations. These counts include
the old CX alias. H4 and readout run with an empty or holding factory.
H4 occupies D5, which would conflict with PORT. The reverse check lists
the two D5 source lifetimes separately and reserves V5 for the V4 launch.
The separate [meter compiler](../php/walk_lake_machine.py) checks
the ideal signed flows. Neither calculation proves erosion.

For the measured sector, let $\alpha,\beta$ weight the A and B outputs.
In the notation $L,O,N,H_{\rm lip}$ of the
[rectangular sign identity](walking-lake-threshold.md#why-the-sign-is-local)
take

$$
 L=\alpha+\beta,\quad O=\beta+\mu,\quad N=\beta,\quad H_{\rm lip}=0.
$$

Before the join the line weights are $L+O=\alpha+\mu$ and
$O+H_{\rm lip}=\beta+\mu$. Afterwards they are $\alpha,\beta$.
The detector tap on A and the folded seam is $N$ during the contact.
The facing exits use $O$ until the delayed split, then $N$.
This is the projection of the [live chart](walking-lake-pair.md#changing-the-sign-reference-at-a-contact).

Why may a free patch have zero high reference until the instant of
joining? Adding a constant $u$ to both lip labels and every entry tap
leaves an extra $u$ per open charge. Every pair cancellation contributes
twice, and a completed path contributes zero. Motion and promotion
preserve parity. Sum over **all** planes of A at the switch. If the
parity is $P_A$, `FrameDecoder.change` pays $P_A O$ on opening and
$P_A N$ on closing. Messages carry no parity. The incoming low-line
registers enter the meter at opening. The truth calculation also adds
the last pending expansion strip on A. Those terms have not yet
entered the decoder. Their combined weight is $N+\mu=O$, exactly the
old weight. First seam contractions and dropped last expansions then
agree with the virtual endpoints of the rectangular identity.

This argument converts a whole isolated history in either direction
between the free chart and the chart of the one nearby join or split.
A mere chart retirement deep in a free interval can be removed by the
same parity identity. For the transverse component after the link has
closed, replacing a late payment to A by one to B changes the pair by
$(1,1)$. The equal coefficients annihilate this difference. There is
no scalar change even if a new operation will use A and B differently
after transport through this packet.

The [live chart tests](../tests/test_walk_lake_chart.py) cover 96
physical idles at both changes of reference, both axes, all drift
phases and two stack heights. Dropping either parity payment or the
pending strip breaks the identity. The tests include a transverse case
where requiring the two individual signs would falsely report failure.

## 4. Moving a packet boundary in the proof

A packet snapshot clears the accumulated signs on survivors. It leaves
the pending comparisons, all charges and all messages intact. Consider
only the contribution of an isolated group whose lifetime crosses such
a snapshot. Shrink $\epsilon_0$ so this lifetime is shorter than $H-B$.
There can be at most one packet boundary in it. The interval immediately
*before* that boundary on each survivor is free memory, after any
preceding link grace. A nearby retirement acts on a different lifetime.
A chart closing in this interval can be reduced to the free convention by
§3. In particular the transverse payment can be put back on the correct
survivor **in the departing packet** using that packet's equal weights.

Let $e$ be the group's truth XOR estimate on the free wires just before
the snapshot. For any downstream linear row $f$, the following two
accounts have the same value.

1. Pay the part of $e$ recorded by the outgoing packet and start
   the next sign registers at zero.
2. Move the snapshot for this group's contribution back to just before
   its first fault, carry $e$ in the local registers, and use the next
   packet's incoming columns.

Indeed the difference is $f_{\rm out}(e)+f_{\rm in}(e)$ with the first
row transported to the same cut. Here are the equalities that make
this zero. All arithmetic on signs is XOR.

| Cut | Row used on the two sides |
|---|---|
| Computer gate or memory | `carry_gate` on each Pauli, or identity for WAIT, including failed attempts and the post-FIX tail |
| H4 | Exchange X4 and Z4. The raw branch signs are fixed in the transcript. The three Y sign changes contribute X4, X4 Z4 and Z4 in order. |
| TAKE | Old D4 contributes only its X sign to the discarded Z read (bit 10). Both D5 signs map to the new D4, with the raw ZZ and X byproducts fixed. |
| Measure | Same incoming row as a destructive read, in bit 10. No incoming row on this wire passes into its replacement. |
| DIR with installed bit $j$ | The selector uses $x_2+x_4$. The direct X/Y pair contributes $z_3+z_4+jx_4$ to $z_2$. Clear both retired wires before adding their replacements. |
| PAR with installed bit $j$ | Use $x_2+x_4$ in the selector. Add $z_3+z_4+jx_4$ and $j$ times the helper Y sign to $z_2$. Clear both retired wires before adding their replacements. |
| When | Identity on discrepancies. The known Pauli toggle is fixed by the transcript. |
| Terminal read | Select the X discrepancy for a Z read or Z for an X read, XOR the local read packet and retire the wire. |
| Factory route, HOLD or WAIT_OUT | [`frame`](../php/walk_route.py) for NARROW or identity, on both sectors |
| T+Y | Through data signs, plus incoming $x_4$ in the selector. A raw T contributes $x_T$ to the selector and $z_T$ to $z_4$. |
| T+Y into S or DUMP | Only $u+v$ of the Y's X,Z signs survives. For S, $v$ enters $z_4$ and $x_4+u$ enters the ZZ byproduct folded into $z_4$ before any route. DUMP ignores both. |
| CHECK and PORT | CHECK consumes $z_1,\ldots,z_4$ on retired wires. The two F0 signs pass through WAIT_OUT to D5 via PORT. A reject discards F0. |
| FIX with installed bit $j$ | For D5 signs $(u,v)$ use $x_4+u$ in the selector and add $v+jx_4$ to $z_4$, plus $j$ times the new Y sign. Then apply CX04. |
| Overlapped INIT+NARROW | Pull back through the route and quotient out the five initial X actions as below. The next two HOLDs and any intervening tail already use post-route coordinates. |

The table gives contributions of a **change** to the input, with local
packet terms added separately. [`signature`](../php/walk_factory_theory.py),
[`Evolution`](../php/walk_lake_evolution.py) and the
[packet certificate](../php/walk_lake_flow_check.py) implement these
maps. For F0, changing its provisional Pauli can alter the displayed
resource amplitudes. Strip that same Pauli before using the amplitudes.
The X then enters the selector once, and the Z enters the continuing
frame once. The result is independent of which side of PORT finished
the correction.

The second account includes the **same** pending row, live ends and
arrivals as the first. Opening a join immediately at the cut therefore
uses the missing strip exactly once. The entire group's contribution
can now be evaluated with the single-switch argument of §3 on the next
block, through its exit or its first deadline. No actual wait, clean
memory interval in the noisy run, retroactive instruction change or
fictitious probe is required. For a group finishing inside a block we
apply §3 directly. The terminal comparison supplies the final missing
expansions and the subsequent drain has no new physical inputs.

A concrete case occurs nine ticks before the end of WAIT_OUT. A Z
on the low line of F0 gives discrepancy 32 in that packet and 2 in
the next PORT packet. The latter is the Z sign on D5. They cancel
in the consumer. An X just before the end of PORT instead gives 1
there and 1024 in FIX, canceling in the *choice* of S. The
[deferred sign regression](../tests/test_walk_lake_adaptive.py)
checks 40 cases with both timing offsets, both axes, and both FIX
branches, including F5's Y and F4 through the final S. Each intermediate
packet has a nonzero discrepancy. The final frame discrepancy vanishes.

### Which decisions are already safe?

The factory T selector is packet bit 10. It has only the first ZZ meter and
no outgoing line. It is consumed after the T+Y block. The two FIX
suffixes share the ZZ, X read and Y launch. FIX also uses only the
first ZZ for bit 10, before choosing either suffix. A group near the
choice cannot change that earlier closed meter. For groups near the
measurement, its split guard covers the clearance budget. Subsequent
changes to D4 are handled by the installed $j$ transport. The inverse
request complements the choice and has a known Z byproduct tracked
through CX04 and every later gate. These are ordinary classical
Pauli updates.

PAR and DIR use bit 10 for the XOR of the two ZZ results. Pulling the two
terms through the relay cancels $x_3$. Both joins and their guards
finish before the choice. Only PAR includes the V4 launch before the choice.
Neither suffix has a selector tap. The raw late parity is stored in m1
with its sign corrections carried separately into the output frame.
Apply the same fixed-record argument to that pair together. A basis
error would already have changed the closed prefix. The [branch
checks](../tests/test_walk_lake_parity.py) compare both suffixes to
projectors, including their signs and the surviving spectator columns.

The acceptance test reads only the four retired X results. Their guard
and WAIT_OUT separate them from the decision. A discrepancy still on
F0 at that deadline can affect neither the probabilities of those
results nor their interpretation. Each current decision is thus
covered by a closed row or the input transport above. Control bits
that depend on those results may persist across retries. The program
[contract checker](../php/walk_lake_program.py) tests all corrected
histories of each factory packet against its declared contract. That
packet permutes basis vectors and attaches a specified phase. Equality
on all 32 inputs, including the phases, gives operator equality, so
this packet also works after an earlier H.

For H4 each of the six raw readings is held until its layer guard
closes. No suffix of H depends on them. The [branch identity](walking-lake-hadamard.md#six-raw-bits-and-two-frames)
gives a fixed Pauli times H for every transcript. It changes neither
the clearance budget nor the propagation of a sign difference through
the gate. For an incoming known X value $x_k$, the next FIX selector
includes $x_k$ and the installed S adds $j x_k$ to the known Z. Both
are deterministic on the fixed transcript. The discrepancy term
$j x_4$ in the table remains the change in the decoder lane. Thus a
known X cannot be discarded at the next injection.

In a terminal measurement each destructive read has the usual guard
before its result is consumed. Each desired sign selects just one
incoming row of the transported frame. The cut cancellation above
therefore works separately for every read bit. No future operation
acts on a retired data wire. The controller suppresses the entire
word if the receiver aborts. These substitutions extend the sign
accounting under the same hypotheses. They do not establish the
assumed erosion or source bounds.

### Reusing a measured slot

For [autocorrection](walking-lake-auto-t.md), freeze the corrected bits and
the resulting read bases as well. TAKE gives the old D4 read and the two
teleportation meters columns 1024, 16 and 512. Its overlap with the next
INIT uses the same quotient as FIX. Measure takes the anticommuting
incoming sign, the local bit 10 and the raw read. The result is committed
after the read guard and replacement, before a later request can use it.
Its destination can also be the source of its own basis selection because
that selection uses the previous value. Subsequent retries leave this
register alone.

The replacement has a new lifetime. Only its own signs survive on that
wire. The [reverse check](../php/walk_lake_flow_check.py) first checks
the full exit frame, then tests rows insensitive to the stabilizer of
the fresh state (Z, X or Y). This permits an unobservable stabilizer on
the replacement. A raw T reset has no such quotient and keeps both Pauli signs. The check allows no transport from the old wire. In particular
an X or a Z flips the new Y sign and both together preserve it. The D4
launch requires the usual source bound and the D5 runway reservation.

For a fixed verified sequence, the first wrong use of a bit would
therefore require a discrepancy at a closed read or a violation of the
classical assumptions. A later use of the same bit adds no independent
error event in this model. Apply the argument to the instrument, keeping
each corrected outcome label and the norm of each branch operator.
For the example on clean scratch the four corrected operators are
$T/2$ up to phase, tensored with unchanged spectators and returned
scratch. This supplies the logical contract required above. The general
loader checks encodings and available inputs. Each other adaptive
program still needs its own logical contract.

### Why the initial X quotient matters

On a fresh factory input $|+\rangle^{\otimes5}$ any $X^g$ acts as
identity. The fused start exports a raw NARROW packet. Of its 1,024
dual masks exactly 32 annihilate these five independent X directions.
A closed isolated group therefore leaves at most this X ambiguity
after undoing the first route. A separate INIT can discard such a
contribution before the route. The distinction also covers a group
straddling the separate INIT snapshot, where only its pre-cut X part
may have been dropped.

For the 15 masks $m_i$ in the [factory calculation](../php/walk_factory_theory.py)
and fixed installed S string $J$, an initial $g$ contributes

$$
 s_i=m_i\cdot g,\qquad
 z=\bigoplus_{i:J_i s_i=1}m_i,\qquad x_0=g_0 .
$$

This follows by propagating the X through each linear route and
commuting it through each installed S. The Z byproduct is essential.
The [exact check](../php/walk_lake_adaptive.py) tests the constant
and each of the 15 independent coefficients in $J$ for every $g$.
The dependence is affine because no Z byproduct feeds an X.

At the instrument level apply $X^g$ **before** the same sequence
of projections, including any marked T inputs. It fixes the initial
state, so every fixed physical record gives the same output up to
phase. The formula is its propagation to the end of that sequence.
Consequently a hidden fair coin used by the simulator may be relabeled
even though the controller took a valid branch. See the
[joined calculation](walking-pair-consumer.md) for the corresponding
identity when the last X reaches the consumer. Comparing to a simulation
with the same latent coins and requiring every installed bit to match
would reject some harmless histories.

## 5. Continuing noise and the probability bound

On a fixed transcript a first interaction between two separated
groups requires occupied bits from both below the smaller group's
clearance level. Youngest-age ancestry confines those bits to recent
inputs in the [original proof](walking-lake-threshold.md#deletion-in-an-arbitrary-background).
A closing chart reads a patch parity, but this XOR does not write
the motion fields. The global meter, instruction and stop logic have
no other feedback on this frozen schedule. Thus the deletion argument
applies to motion unchanged. The sign argument above makes each
deleted group's net contribution trivial on the required rows,
modulo the initial stabilizers. Multiple independent such differences
remain in the same linear subspace. On an empty remainder the
transcript has precisely the interpretation of an ideal computation
with the specified raw marks. This establishes correctness for the
realized choices without needing to preserve their latent labels in
a counterfactual rerun.

Use the same isolation scales $s_0 Q^j$ and witness trees as in
[the counting step](walking-lake-threshold.md#counting-real-faults).
Pre-index potential fault locations by comoving space, time, layer
and a bounded type, including the first walking cut of each source.
There are $O((A+N)d)$ ticks on the longest path and $O(d^2)$ sites per
tick. Local volume is $O(r^3)$, including both rings and their periodic
identification. A surviving location needs $2^J$ distinct witnesses
at $J$ deletion scales. The tree count gives $M(C\rho)^{2^J}$ with
$2^J=\Theta(d^{\log_Q2})$.

Here the stochastic hypothesis is on potential addresses or on the
joint event that designated locations are used and faulty. Independent
online draws can be coupled to such a table. One can alternatively
union bound over the finite action histories of this bounded machine,
charging each witness jointly with its history. The number of action
histories is independent of $d$. **Do not condition the noise law on
the eventual branch.** In particular a history containing a failed
CHECK may make some faults much more likely. There is no union bound
over all detector records.

## 6. What one 15-to-1 stage can guarantee

The remaining calculation is logical. It uses the
[factory signature](../php/walk_factory_theory.py) and the actual
rotation order. Each $m_i$ is an odd-weight five-bit mask. Deleting
the low bit gives the 15 distinct nonzero four-bit columns $h_i$.
For a frozen injection record a marked raw Pauli changes the amplitude
by a function only of the parity $m_i\cdot x$. This follows directly
from the ZZ projection. For parity $t$ and outcome $a$ the selected
resource component is $r_{t+a}$, and the X read and S correction are
diagonal phases. Divide by the nonzero ideal amplitude. A Z mark
contributes a parity sign up to a scalar. An X mark interchanges the
two components. Any such function expands as a constant plus a
multiple of $(-1)^{m_i\cdot x}$.

In the ideal circuit the 15 phases leave only the output phase on
bit zero. For low bit zero a nonzero high input has eight odd
parities. For low bit one, odd mask weight complements the parity
count of an input with low bit zero and all four high bits toggled,
giving seven or fifteen. Both are $-1$ modulo eight. The final known
X turns the resulting T dagger state into T.

Expanding the marked factors, each term is indexed by a subset of
the marks. The four X checks on acceptance keep just terms for which
$\bigoplus h_i=0$ over that subset. Since each $m_i$ has odd weight,
the remaining low bit is the parity of the subset size. If **no odd
zero sum is present**, every surviving term is a scalar times the
ideal state. Destructive interference can suppress acceptance. It
cannot change the normalized state of a nonzero accepting branch.
This argument does not assume an output Pauli model for a general
damaged batch.

A minimal odd dependence contains no proper dependence, since removing
an even one leaves an odd one. In four dimensions its size is at most
five. There are no singletons. The exact counts are 35 triples and
168 quintuples. Sum their mark bounds over at most $A$ batches.
A direct T reset bypasses this test. Charge every marked direct reset
as a potential failure, costing at most $Uq$ by a union bound. It adds
no factory exhaustion event. On
the good protected event each rejection also needs at least one mark.
If request $i$ exhausts, choose one of its 15 possible marked positions
on each of its $\ell_i$ attempts. This proves both bounds in the
statement. It uses no independence between attempts, the protected
decoder and the marks.

### A sharp obstruction and an exact check

Take all operations perfect except for logical Z on raw T inputs.
The [regression](../tests/test_walk_lake_adaptive.py) inserts actual
`Z_ERROR(1)` on the seed qubit. With marks on rotations 1, 2 and 5
the XOR is $7\oplus13\oplus11=1$. All four checks pass. The first
CCZ request leaves $Z_0$ on the computer and the whole job releases
with entanglement fidelity zero. The distance-7 regression and manual
replays at 17 and 19 all gave seven zero check words, residual 32
and numerical fidelity below $10^{-15}$. Putting one strike at the start of
each of three attempts instead gives CHECK words 3, 3, 3 and no
release. Each prescribed three-location set can be struck together
with probability $q^3$ and left clean otherwise, satisfying the local
stochastic condition at strength $q$ for every distance.

For **independent** Z marks of probability $q$, let $a=1-2q$. The
per-attempt acceptance $P$ and conditional output Z bias $\beta$ are

$$
 P=(1+15a^8)/16,\qquad
 \beta=(a^{15}+15a^7)/(1+15a^8).
$$

Expand the indicator of zero syndrome in the 16 characters. Each
nontrivial character touches eight raw bits. Multiplying by the
overall parity complements each support. This gives the numerator
for the conditional bias. Retries leave the accepted bias unchanged.
The seven CCZ requests use the seven nonzero masks on three wires.
A wrong accepted phase contributes Z on the selected parity, even for
an inverse request. Each nonzero character of the final three-bit
error thus touches four independent outputs. Only the identity Pauli
has nonzero trace relative to the target. With the current cap,

$$
 P_{\rm release}=[1-(1-P)^3]^7,\qquad
 F_{\rm e\mid release}=(1+7\beta^4)/8 .
$$

| Raw Z probability | CCZ release probability | Conditional entanglement infidelity |
|---:|---:|---:|
| 0.001 | 0.999976866 | $2.4574\times 10^{-7}$ |
| 0.01 | 0.980985949 | $2.5259\times 10^{-4}$ |
| 0.5 | 0.000005236 | 0.875 |

These are exact-model values rounded for display. In particular the first
column is **not** the physical two-qubit error rate. The tests enumerate
all $2^{15}$ input phase patterns and $2^7$ output patterns and check
the rational formulas. The [old top-row preparation](walking-tip-audit.md)
would tend to the last row even with only independent nonseed reset
errors at any fixed rate between zero and one half. The revised launch
removes that mechanism. The three-seed example survives.

## What would complete the scaling claim?

1. Retain the [checked source interface](walking-lake-source-bound.md).
   The graph and correction now have separate checks on physical
   responses and selected edge counts. The [long-correction algorithm](walking-lake-matching-review.md)
   is polynomial but has no demonstrated latency budget.
2. To make the entire job arbitrarily reliable at fixed physical
   noise, reduce the effective raw error as the target is tightened.
   This could mean recursive distillation with protected intermediate
   storage and a stated retry policy. Increasing the walking distance
   protects the existing circuit, leaving its single-stage input floor.
3. Charge the classical computation for faults and latency if relaxing
   the reliable-controller assumption. A loaded program checksum alone
   cannot protect a later incorrect broadcast.

The argument is conditional on the stated mathematical lemmas. The
[checks](walking-lake-proof-checks.md) exercise their dependencies
and counterexamples. They are finite tests, including some deliberate
failures at small distance.
