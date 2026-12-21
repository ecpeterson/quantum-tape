# Can delayed signs or a change of branch spoil the computation?

[Adaptive bound](walking-lake-adaptive.md) · [Feedback regressions](../tests/test_walk_lake_feedback_review.py) · [Interpreter](../php/walk_lake_pair.py) · [Conditional operator](../php/walk_lake_evolution.py)

**One silent fault can change the physical schedule and leave a
nonzero final `residual` at arbitrarily large distance.** This falsifies
two tempting stronger criteria. The bound on the released *operator*
survives. The distinction matters if a future controller, simulator
or error-rate study uses those stronger criteria.

This review assumes the isolated-group clearance, signed chart equations
and source interface of the [adaptive argument](walking-lake-adaptive.md).
It checks the next inference, from those signed identities to the
actual adaptive computation.

## A one-fault test

Run three requests implementing T on D0, T dagger on D4 and T on
the parity of D0 and D4. In the middle request, the first corrected
factory selector enables *two* consecutive CX04 operations. The
machine reads that bit twice before replacing it. Two enabled CX04s
cancel exactly. Two waits also preserve the data. The request also
cancels the compulsory return CX04. The
[contract checker](../php/walk_lake_program.py) verifies this request
for every retry and head history.

The second factory starts during the first FIX. In that fused INIT,
insert IX after the first-layer CX from doubled site $(0,2)$ to
$(1,3)$ on F0. The production [noise plan](../php/walk_lake_rect.py)
gives $u=\{(1,1)\}$, empty $v$ and one X discrepancy. The missing
comparison is opposite to the X preparation, so there is no detector.
The local gates and low line involved are independent of distance.
An X on this freshly prepared $|+\rangle$ fixes the state.

With seed 3, dock coins 1, 0, 0 and no other noise, the middle factory's
installed S word changes from 457 to 1278. The pair of CX04s becomes
two waits. The middle dock bit changes from 1 to 0. The times below
are ticks of that decision, starting from the beginning of the job.

| Distance | Clean | With IX | Time saved |
|---:|---:|---:|---:|
| 7 | 510328 | 474600 | 35728 |
| 17 | 516376 | 480592 | 35784 |
| 19 | 1515472 | 1408792 | 106680 |

All six jobs release with conditional entanglement fidelity one.
The clean job has `known_frame=512` and `residual=0`. With IX these
become 0 and 512 respectively. The simulator splits a branch into
a diagonal amplitude and a Pauli. Moving a sign from one factor to
the other preserves the operator. `known_frame` is a real correction
advertised by the controller. `residual` belongs to the scorer and
cannot be used in isolation to count failures.

This comparison deliberately fixes the simulator's *latent* fair
coins. The coin labels can change under a change of Pauli representative.
It does not predict a detectable shift in the branch distribution of
a physical experiment. The distance-7 test is automated, with manual
checks at 17 and 19. The code-distance-independent statement follows
from the same local fault, the same issued gates and the algebra below.

## Exact factory identity, including marks and rejected outcomes

Freeze the installed string $J$, and let $(s,z,f_X)$ be the discrepancy
[signature](../php/walk_factory_theory.py). Here $f_X$ is the final
factory X discrepancy. Write $x$ for a five-bit basis label and
$t_i(x)=m_i\cdot x$ for its 15 binary parities. Use eighth-root phase
units. To ask for a particular four-bit CHECK result $h$, define

$$
 E_h(x)=-x_0+2\sum_i (2J_i-1)s_i t_i(x)
             +4[(z\oplus(2h))\cdot x] \pmod 8 .
$$

Summing $\exp(i\pi E_h(x)/4)$ separately on the two low-bit fibers
gives the unnormalized output before the final X. The physical order
of its components is adjusted by $1\oplus f_X$, including the known
conversion of T dagger to T.

For an initial $X^g$ let $d_i=t_i(g)$. Its propagation adds
$(d,\bigoplus_{i:J_i d_i=1}m_i,g_0)$ to the signature. Two identities
of the installed masks are

$$
 \sum_i t_i(x)=-x_0\pmod 8,\qquad
 \sum_i t_i(x)t_i(g)=-x_0g_0\pmod 4 .
$$

The first follows by counting the nonzero four-bit columns. The second
follows by applying the first to $x,g,x\oplus g$ and using the integer
identity for XOR. Substitution now gives

$$
 E'_h(x)=E_h(x\oplus g)-E_h(g) \pmod 8 .
$$

In detail the mixed selector term in both expressions is
$-4\sum_i (2J_i-1)s_i d_i t_i(x)$. The remaining new term on the
left is $-2\sum_i d_i t_i(x)$ after the S byproduct is included.
That equals the extra $2g_0x_0$ on the right. Translation permutes
the fibers according to $g_0$, which the changed final X undoes.
Each CHECK projection therefore agrees up to one phase, including
its norm and its possible vanishing. This holds for arbitrary $s,z$,
even with multiple marked T resources. It permits a gauge shift
independently on each failed attempt.

There is also a consistency check on the simulator's next coin.
Since all $m_i$ have odd weight, complementation of all five inputs
complements all 15 parities. Thus $E_h(x\oplus31)=E_h(31)-E_h(x)$.
The two sums are complex conjugates times a unit phase. Every nonzero
accepted branch gives an equatorial resource even on a badly damaged
batch. The parity measurement with any data input has two equally
probable outcomes, including for data entangled with a reference.

## Eliminating the provisional resource frame

Let $A_0,A_1$ be the physical accepted amplitudes in the estimated
frame used by `Prefix.from_packets`. The program tracks a provisional
Pauli $(f_X,f_Z)$ already included in $A$. Let $p_X,p_Z$ be PORT
discrepancies, $v$ the incoming data discrepancy, $\mu$ the FIX
selector discrepancy, $\eta$ the ten remaining FIX signs and $j$ the
installed dock choice. Put $I=1$ for a T dagger request. The return
map $C$ is conjugation by CX04.

In `Evolution.dock` the internal coin $a$ satisfies

$$
 b=a\oplus f_X=j\oplus I\oplus v_{X4}\oplus p_X\oplus\mu .
$$

The code strips the provisional Pauli by taking
$r_l=(-1)^{lf_Z}A_{l\oplus f_X}$. Substitute in the phase ratio and
move its factor $(-1)^{f_Z}$ into the outgoing frame. It cancels
the explicit $f_Z$ update there. Relative to the requested correction
convention, the resulting two pieces are

$$
 \text{odd multiplier}=(-1)^{Ij} i^j\frac{A_{1-b}}{A_b},
 \qquad
 \text{data Pauli}=C\!\left(v\oplus (p_Z\oplus jv_{X4}) Z_4\right)
                 \oplus\eta .
$$

The ratio is defined by the equatorial identity. The new expression
has no provisional $f_X,f_Z$. The previously established gauge phase
on $A$ drops out. The factors also show exactly how any number of
simultaneous open ends can cross delivery.

* An early F0 difference $e$ at WAIT_OUT contributes $X^{e_X}Z^{e_Z}$
  to $A$ and the same Pauli to $p$ through the other side of the cut.
  The exchanged components are undone by the change of $b$. The
  remaining sign $(-1)^{e_Z}$ is undone by the change in $p_Z$.
* A difference $w$ on D5 at the end of PORT adds $w$ to $p$ and
  adds $w_X$ to $\mu$, $C(w_Z Z_4)$ to $\eta$. Both expressions are
  unchanged.
* A simultaneous data difference $u$ at that boundary adds $u$ to
  $v$, $u_{X4}$ to $\mu$, and $C(u\oplus j u_{X4} Z_4)$ to $\eta$.
  Both expressions are again unchanged.

All three substitutions hold on the same frozen branch. The effects
compose by XOR, up to an irrelevant scalar phase. No assumption
about independent groups, mark locations or retries enters this step.
A rejected attempt uses only the CHECK probabilities and the data
transport. Its unused F0 never interacts with the computer.

## The last tick really needs an output interface

A different one-fault test gives a **wrong bare line**, even in a
completely ordinary request. Force the first dock coin to one, use
clean inputs, and place X at doubled site $(2,6)$ on D1 on the final
occupied idle in layer 5. This site lies on the low Z representative.
The last step is downward since the block ends on a revolution
boundary. The line flips but the check change is a pending expansion.
No observed detector, decision or installed bit through the end of
the block has changed. The same construction with Z at $(6,0)$
flips the low X representative. Both sites and their incident checks
exist at every allowed distance.

If one simply skips `Channel.finish` and treats the provisional
bare-line statistic as a finished answer, the discrepancy is 2 or 64
and the apparent fidelity is zero. Neither is evidence of irreversible
logical damage. The normal ideal closure gives fidelity one. A
separate test instead keeps the pending comparison, continues with a
physical memory interval ending in destructive readout in the detecting
basis, and lets the remaining fields drain. The late sign on D1
adds precisely one to the estimate and zero to the truth packet,
canceling the earlier difference. No ideal probe occurs in this
continuation. The [regression](../tests/test_walk_lake_feedback_review.py)
checks both bases at distances 7 and 19 with the rest of the circuit
clean.

Moving the cut later without retaining the syndrome state just
moves the adversary's last idle later. A correct contract can export
an encoded state with a continuing decoder, specify a terminating
readout, or use an ideal recovery map for scoring. Immediate accuracy
of both bare representatives is too strong. The readout example
tests this particular cancellation. The [terminal instruction](walking-lake-hadamard.md) now performs the
destructive continuation in the noisy machine, including an RTL regression
with both kinds of late signs. The physical output link remains open.

## Scope and checks

The [tests](../tests/test_walk_lake_feedback_review.py) exercise all
352 one-wire Pauli placements across the first 33 packet boundaries
through WAIT_OUT. For each, 121 choices of $J$ of weight at most two
suffice. The pair of templates at one boundary depends on at most
one bit of $J$. With that bit fixed, the signature is affine in all
others. The zero and one-hot choices on the remaining bits occur in
this set for both values of the fixed bit. The test checks the
actual meter masks and packet propagation. A separate test exercises
3,072 combinations at delivery, including nonzero gauges, discrepancies
on both sides of PORT and incoming data differences. The projection
tests include all 16 CHECK words, mixed marks and zero-probability
outcomes.

This argument keeps the transcript fixed while evaluating sign
differences. A different physical schedule need never run with the
same random tape. Every corrected history is checked against the
program contract. For the currently bounded machine the number of
possible action histories is independent of distance. An argument
for longer streams would need to retain the joint stochastic bound
on potential addresses or to control any growth of that history count.
The [H and terminal readout extension](walking-lake-hadamard.md) adds
transport and deadline checks for the installed basis changes. Future
instructions branching on arbitrary live frame bits would need their own.

~~~sh
python -m unittest tests.test_walk_lake_feedback_review
~~~
