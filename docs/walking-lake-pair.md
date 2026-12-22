# Two walking rings with a live Lake decoder

The [forward-only port](forward-port.md) uses the same serial program on
eight- and nine-panel modules. Exact ticks and viewing instructions below
refer to the earlier continuous layout. See the [gallery](gallery.md) for
the current replay cues.

[Run](../php/walk_lake_pair.py) · [Logical program](../php/walk_lake_machine.py) · [Signed channel](../php/walk_lake_channel.py) · [Circuit noise](../php/walk_lake_rect.py) · [Sources](../php/walk_lake_sources.py)

The factory distills a T state, sends it across the rings by Bell
measurements, and the computer uses it to apply a phase of $\pi/4$ to
the odd parity of D0 and D4. A failed distillation check can force a
second attempt while the parity stays on the computer. One decoder
keeps both CSS sectors live through the wait, the handoff and the
conditional correction. **There is no decoder reset or perfect syndrome
read between blocks.**

The recordings use the default [compiled request](walking-lake-program.md).
The same interpreter now accepts programs with local feedback, other
CX and SWAP routes, and signed phases on arbitrary five-wire parities.

The [programmable RTL](walking-lake-rtl.md) drives the four handoff
recordings in co-simulation with Python and Stim. The experiment assumes
reliable classical logic.
The [adaptive argument](walking-lake-adaptive.md) extends the
[NARROW analysis](walking-lake-threshold.md) to live data, delayed
signs and measurement deadlines. It assumes the [source matching
conditions](walking-lake-source-bound.md). The [spatial decoder](walking-lake-spatial.md)
and [protected controls](walking-lake-protected.md) address distribution
and specific classical faults. Raw T errors and faults in trusted control
logic still need separate budgets.

## Replay the experiment

Run `python -m php.walk_lake_view` and open `build/walking-lake.html`.
The [gallery](gallery.md#handoff) includes four handoff experiments that
load the same program, `build/programs/handoff.lake`. Use the **Tick** field
to jump to the events below. Enter digits without thousands separators.

To replace the archived handoff records, use
`python -m php.walk_lake_view --record-rtl` with the [simulation and RTL
dependencies](reproduction.md). The seed alone may give different Stim
samples on other platforms.

The two original processor shots have distance 7, gate error probability $3\times10^{-5}$
and idle error probability $3\times10^{-6}$. Times include the final
probe and drain. The detection count covers folded CSS inputs to the
walking decoder. The stationary sources handle their own internal checks.

| Recording | Seed | Ticks | Detections | Corrected CHECK | Dock raw XOR repair |
|---|---:|---:|---:|---|---|
| [Retry](gallery.md#controller-upset) | 7 | 449,553 | 102,598 | 0011, then 0000 | 1 XOR 1 gives discard |
| [Direct](gallery.md#handoff) | 4 | 248,289 | 56,195 | 0000 | 0 XOR 1 installs S |

Both completed with zero residual output frame and conditional
entanglement fidelity one to numerical precision. These are selected
trajectories. They give no useful estimate of a logical failure rate.

### A spacetime volume trailing the tape

Select the [three-fault handoff](gallery.md#three-x-faults), enter
203235 in **Tick** and choose W5 in **Live layers**. This shows the whole
decoder at one physical tick. The quantum tape is on top. In the comoving
view the two horizontal coordinates move with the code.
Each patch sweeps out a column ending at a pink readout face. Its
column below that face persists because it records the past. Drag to
rotate and click a patch to focus on it and its partner. To compare all
positions, try **Whole tape** in the [controller upset](gallery.md#controller-upset)
at 422,016.
Select a level to isolate its activity. Counts are charges and directional
messages across the entire tape.

A horizontal cut locates the current registers of level $k$ at its
readout delay $\Delta_k$. In this run the cuts are 0, 7, 19 and 55
ticks behind the tape. The axis expands short intervals to keep adjacent
cuts distinct. The bottom mark at 163 is the receiver's boundary query.
All arrows and charges are from the selected pass. The age beside a
charge counts ticks since it entered that level. Delays and ages answer
different questions. At 203235, L3's read clock is 203180 and the age
of the W5 charge is 66. Its input arrived at 203235 − 55 − 66 = 203114.
Joins and preparations use twice the delay. Each solid seam and dashed
transverse link is evaluated on its own schedule, including the grace
period after a split.

On the same run at tick 203,263, select W5 and set **History** to 163
ticks. This view uses the same columns with an elapsed-time axis. Read it from
bottom to top. The decoder path continues past the physical readout
face, ending at the open circle. Violet rings mark promotions. Click a
ring or event label to seek. Moves share a tick, and only charges
remaining after its last pass continue into the next tick. Faint arrows
sample older message fields on the selected wire. All motion edges in
the window are retained. The counts still refer to the current pass.
The [renderer](../php/walk_lake_space.js) uses the same recorded data in both views.

### Compare the two time scales on the whole tape

Open the [three-fault handoff](gallery.md#three-x-faults) at tick 200,688
in **Live layers**. Keep the whole tape visible and follow W5. Rows F
and W belong to the factory and D and V to the computer. At 200,689
the W5 charge crosses the inter-ring seam and cancels on D5.
At 203,208 four factory readouts leave the resource on D5.

Orange hexagons locate the three deliberate physical X faults in the W5
example. Paired pink triangles show cancellations after even-parity
arrivals. A timeout is marked with an exclamation point. Mint ⊕ marks
an actual XOR contribution at its recorded tick. An individual
contribution can be canceled by a later contribution before any
controller decision. The volume has no proposed physical repairs.

In the [high-noise run](gallery.md#high-noise), choose **History**, follow D0
and compare **Linear time** and **Log time** for the same 163 ticks ending
at 200,889. Use pass 1 and keep both rings in view.
An event $a$ ticks ago in a span of $L$ ticks is drawn at fractional
depth $a/L$ or $\log(1+a/7)/\log(1+L/7)$. Seven is the Fine dwell.
Both use exactly the same events and samples. D0 promoted to L3
11 ticks earlier. The distance between this promotion and the present
increases from 6.7% to 29.6% of the time axis. Older events bunch up
on the log scale. Linear time makes it easier to compare durations.

| Recording | Fine inputs in the plotted span, endpoints included | Promotions | Charges / messages at 200889, pass 1 |
|---|---:|---:|---:|
| [Reference](gallery.md#handoff) | 27 | 1 | 0 / 0 |
| [20× window](gallery.md#high-noise) | 782 | 65 | 10 / 111 |

### Read the arrows on D0 and V0

**Each message plane has its own field.** In the [high-noise run](gallery.md#high-noise)
at tick 200,889, pass 1, select D0. In **History** with log time and 163 ticks,
the vertical coordinate is time since the decoder executed a pass.
Every current register has age zero on that axis, even when L3 is
working on older geometry. This projects all current fields onto the
top face. In **Live layers**
the vertical coordinate is geometry delay. The same L3 registers are
at the 55-tick cut. The Fine rule examines a local neighborhood directly.
Only L1 and above have the three persistent directional fields.

At 200,889, pass 1, select D0 and isolate L3 in **Live layers**. Here
one stationary L3 X-check charge on the shared XX seam has populated
63 directional message registers, 33 on D0 and 30 on V0. This seam
belongs to the computer's concurrent CX. The charge entered L3 at
200878. The physical split is at 200912. L3 sees it 55 ticks later
at 200,967.
The charge exits and contributes Z·V0. There are still 51 messages in
the two patches. They have cleared by 200970.

An arrow describes the two allowed directions for forwarding a message.
In local coordinates violet means +u or +v, mint means +u or −v and pink
means −u or +v. The X-sector chart exchanges the displayed axes.
A diagonal glyph can send a copy to each of two axial neighbors.
Multiple fields can occupy one site. A nearby charge consults these
fields when it chooses a move. The [update rule](../php/walk_lake_route.py)
forwards a field one link per tick on the first pass. Two more motion
passes can move the charges without forwarding those fields again.
The logarithmic axis gives comparable room to the geometrically growing
upper time budgets of 12, 36 and 108 ticks. Message reach depends on
hops, age and the current geometry. There is no logarithmic weighting
of influence in the decoder.

The [live calendar](../php/walk_lake_patient.py) keeps the same grid
and update rate on all three upper planes. Promotion passes the surviving
charge at its current coordinates. The receiving plane starts its own
timer and emits fresh messages. Old signals can lose to younger ones or
expire. A lone eligible message still causes a full move. In a hypothetical
coarser grid, spacing divided by update period determines signal speed.
Increasing both in the same proportion would preserve that speed, though
transfer time and changing boundaries would still matter. For the current
[isolated pair calculation](walking-lake-balance.md), a drift period of
three and timer growth by three give a limiting first-contact time of
half a level's budget along a freely separating trajectory.
See [why retain these grids](walking-lake-density.md) for the
tradeoff against a spatially coarsened hierarchy.

The [stress run](../php/walk_lake_busy.py) replaces the walking circuit noise
on both rings from 200584 through 201567, inclusive. The gate and idle
probabilities are $6\times10^{-4}$ and $6\times10^{-5}$ in that window.
Outside it the seed-4 background is preserved. The window produces 4,645
detector inputs versus 227 originally. Local seed 19 was selected for
visible activity across the hierarchy from a screen of 21 seeds.
The geometry and controller decisions match the direct handoff.
**The computation has a logical failure** despite completing without a
decoder timeout. The residual frame is 32 and conditional entanglement
fidelity is zero. This selected example gives no rate estimate.

### Watch a charge survive a readout

Neither original run sends a charge past L1. To make the full hierarchy
visible during the same program, choose the [three-fault handoff](gallery.md#three-x-faults)
and select W5 at 203,208. The [extra faults](../php/walk_lake_showcase.py)
are three deliberate X errors on neighboring W5 data idles in circuit
layer 5 at 203,113.
The entire seed-4 experiment ran again with the same sampled background.
Only the changed data are stored in [the additional recording](walk-lake-burst.json).
The extra string produces one additional Z-sector detection and leaves
the controller decisions unchanged. It was selected to illustrate the
timers and delayed geometry.

| Tick | What to follow on W5 |
|---:|---|
| 203114 | A Z check at (4, 2) drops into Fine. |
| 203121 | Seven ticks later the charge passes to L1. Its local age restarts. |
| 203133 | After 12 ticks on L1 it advances to L2. |
| 203169 | After 36 ticks on L2 it enters L3, with 108 ticks available there. |
| 203208 | W5 is read in X and the resource arrives on D5. L3 still holds the W5 charge, now age 39. |
| 203263 | L3 reaches the readout 7 + 12 + 36 ticks late. The charge exits at the temporal boundary with no frame toggle. |

Compare the [reference handoff](gallery.md#handoff) at 203,208 with W5 selected.
The program ribbon follows the 15 rotations, check, handoff or retry,
and dock. The S or dash appears when a decision arrives. Click a rotation
to enter it, then scrub the factory and computer tracks within the selected
instruction. Each program block can take many physical turns.

Choose **Tracks** on the [controller upset](gallery.md#controller-upset)
at 422,016, pass 2, and select W5 for the flat view. The same cursor cuts
across the patch worldlines, decoder planes and frame. The darker region previews the rest of the recording. Click a wire
name to follow that slot across the layers. Ideal role labels track
computational-basis parities up to Pauli frames. A charge's height within
a layer projects its local u coordinate. The small maps show both
coordinates of the selected patch. Their counts cover the entire tape.
Purple bars indicate message activity on the selected wire. TTL gives
the dwell time, and Δ gives the accumulated geometry delay. The solid
and dashed strokes below each plane show the condensing seam and
transverse link. The receiver (Rx) has no persistent charge register.

### Other moments to try

Choose [Handoff · controller upset](gallery.md#controller-upset) for these events.
The controller upset at 12,880 and the deliberate Z fault on a bare T
seed are separate interventions.

* At 136,300 both sectors have just promoted on W1. Inspect L1 during
  the W1–W2 joint in **Live layers**.
* At 199,584 the first CHECK rejects the faulty batch. The four raw
  bits 1111 and correction 1100 give 0011. The controller discards the
  state and the computer runs its outgoing CX once.
* At 420,896 both CHECK words are 0101. The controller opens PORT.
  Focus on W5 at 421,450. Two Z-sector charges sit on opposite sides
  of the XX contact. Advance to 421,451, pass 1. The W5 charge crosses
  to D5 and the two arrivals cancel.
* At 422,016, pass 2, both joints are active. In **Tracks**, click the
  frame annotation to go back to 421,972, when a charge on L1 toggles Z
  on W5. Later, two equal X terms on W6 cancel.

For comparison, the [reference handoff](gallery.md#handoff) shows
the dock correction changing which suffix executes at 224,280.

Click a patch to magnify it, or a plane to isolate it. Space toggles play.
Arrow keys step one of the three motion passes. Shift and an arrow move
one whole tick. The history lists the most recent signed contributions.
Identical terms cancel. Read the indicated tick's entry and exit labels
before interpreting a marker as a net correction. The
[recorder](../php/walk_lake_view.py) saves the actual motion edges before
XOR and the charge and three message fields after each pass. Tinted trails
show the previous eight ticks. The browser only unpacks and draws them.

### Earlier decoder examples

The [trace archive](walk-lake-traces.json) also contains eight isolated
decoder records for analysis. In `pair`, the distance-17 example reaches
an upper plane at tick 23, pass 2. In `grace`, synthetic inputs isolate
the crossing after a split on F1 at 1,047, pass 3. Compare `walk` (drift
phase zero) with `reject` (phase one) at 6,127 for the same noisy NARROW
shot. The latter times out at 6,271. These records are available in JSON
only. The [three-fault handoff](gallery.md#three-x-faults) shows the upper
planes within a running processor.

## The retimed program

F and W are the factory and its work row. D and V are the computer and
its work row. Each row has seven slots, with horizontal ZZ surgery
including the wrap from 6 to 0. Vertical XX surgery connects neighboring
rows at the same slot. The compiler expands each logical block into
disjoint preparations, joins and reads. The two rings can share a layer.
Every other live patch keeps walking and accumulating noise.

1. Prepare F0 through F4 in $|+\rangle$ and run NARROW. Repeat the
   injection fifteen times. Each injection grows a T state at F5,
   measures ZZ with F4, reads F5 in X and launches a fresh Y+ at F5.
   The corrected ZZ bit selects an S correction or a discard. The first
   fourteen corrections share a block with the next NARROW route.
2. Read F1 through F4 in X, then walk F0 through a waiting block. The
   four corrected signs, F1 least significant, give the factory check.
   A nonzero result retires F0 and restarts the factory. During the last
   block of the **first** attempt, the computer runs CX from D0 to D4.
   It only stores that parity on subsequent attempts.
3. On acceptance, prepare W6 and W0 in X, W5 and D5 in Z. Measure
   ZZ on W6–W0 and XX on W5–D5 together. Then measure XX on F0–W0
   and ZZ on W5–W6 together. Read F0 and W0 in Z, W6 and W5 in X.
   These eight signs teleport F0 to D5. In this order, with zero-based
   indices, the X byproduct is $m_0\oplus m_3\oplus m_4\oplus m_5$ and
   the Z byproduct is $m_1\oplus m_2\oplus m_6\oplus m_7$.
4. Measure ZZ on D4–D5, read D5 in X and launch Y+ there. Both
   branches have exactly this prefix. Use the corrected ZZ result to
   choose S or discard, and undo the parity computation with the same
   CX. The factory can begin the next initialization and route while
   the computer finishes.

The old 35 entries per factory attempt now count **logical blocks**.
Each ends at a whole revolution of $7(2d+2)$ noisy rounds. Use the
[scaled timers](walking-lake-patient.md) with sum $B$ and a slot of
$H=4\lceil 2B/4\rceil$ rounds. At $d=7$, the timers are 7, 12, 36
and 108, so $B=163$, $H=328$ and a revolution is 112 rounds. A
standalone NARROW block here takes 88 revolutions. This scheduler
inserts guards by layer, so its spacings differ from the standalone
NARROW experiment.

| Layer | Physical action and time allowed |
|---|---|
| CSS preparation | Reset at the beginning and walk for $H$ rounds. |
| Source | Allow $H$ rounds for launch, then $H$ rounds of walking. |
| Join | Extract the merged rectangle for $H$ rounds, split, then walk separately for $H$ rounds before taking the meter. |
| Read | Walk for $H$ rounds ending in destructive readout, then give the decoder another $H$ rounds while the survivors walk. |

The fine plane uses the [guarded local rule](walking-lake-guard.md)
with three passes per comparison and no separate filter. Upper planes
use directional messages and drift every third comparison. The split
guard lets every plane finish changing its seam geometry.
If a plane has delay $\Delta$ equal to the sum of the lower timers,
its condensing seam opens at $J+2\Delta$ and closes at $S+\Delta$
for a physical contact $[J,S)$. Its transverse links open at
$J+\Delta$ and persist through the split for $\Delta$ plus that
plane's own timer. New faults can still arrive throughout the guard.

## From gates to signs

For a single square or joined rectangle the [sampler](../php/walk_lake_rect.py)
uses the six physical layers of the walker. Each gate has fault
probability $p$, each occupied idle $p/10$. A faulty CX draws one of
the 15 nonidentity Pauli products. Both sectors see the same draw.
Geometric waiting times skip quiet locations. The decoder can skip
empty time only when there are no inputs, charges or messages.

Push a fault through the remaining gates of its round. Let $r$ be
its departing report flips and $e$ its error on the translated data.
With the [rectangular incidence matrices](walking-surgery-locality.md),
the two comparison contributions are

$$
u=Cr,\qquad v=Er\oplus B_{\rm check}e.
$$

The incoming half $u$ combines with the previous round's outgoing
half $v$ at each surviving check. A new seam's first contraction
contributes to the joint meter. The last seam expansion has no next
comparison. At a destructive read the matching sector's last expansion
combines with the final read. The other sector ends at an absorbing
face. This carries a pending row across every ordinary cut.

The sign of a transported line $\ell$ flips by
$\ell^T(Dr\oplus e)$ in comoving coordinates. Track the leftmost Z
column and the top X row. Their sign flips are respectively the X
and Z Pauli frame bits. On a horizontal pair the full X row is the
product line, and both Z columns are tracked individually. Exchange
X and Z and transpose for a vertical pair.

### Changing the sign reference at a contact

Consider the measured sector of a join between A and B, with A on the
left or above. Write $a,b,m$ for XOR masks that toggle the two frame
registers and the joint meter. A free patch's low lip pays its frame
mask. Its high lip pays zero. A detector enters with zero in this
reference. A chain ending twice on the same lip cancels, while crossing
the patch flips the line once.

The measured product uses the facing lines. Moving A's low line to its
facing line multiplies by the strip of intervening checks. Thus the
simulator's meter flip is the XOR of both incoming low-line flips,
the parity of A's pending expansions in this sector and the first seam
contractions. The decoder sees the comparisons alone. To account for
the same strip, it changes the reference of every **unresolved end**
on A, including those already on upper planes.

During the contact and its guard let $L=b\oplus m$ before the split
and $L=b$ afterwards, using the plane's delayed split clock. The
labels in [LocalGeometry](../php/walk_lake_channel.py) are

| Measured sector | Entry | Low lip | High lip |
|---|---|---|---|
| A, including the folded seam | $b$ | $a\oplus b$ | $L$ |
| B | $0$ | $L$ | $0$ |

Both facing lips agree. Across A the two lip labels differ by
$a\oplus m$ before the split and $a$ afterwards. B gives the analogous
result. The disappearing $m$ is exactly the sign of a path crossing
the surgery in time. In the transverse sector the joined rectangle
transports a single product line, so both low lips use A's register
and the other labels vanish.

At opening, XOR the two accumulated frame bits into the meter. If
$P_A$ is the parity of stored charges on A in this sector across all
planes, also XOR $P_A(b\oplus m)$ into the decoder word. At the end
of the split guard recompute $P_A$ and XOR $P_A b$ to restore the
free reference. These are the differences of the old and new high-lip
labels. Only an odd number of ends matters because paired ends cancel.
For example, a report error straddling the join leaves one prior hit
and one pending expansion. The prior charge contributes $b\oplus m$
on opening. The second hit pays $b$ on entry and cancels the charge,
leaving just $m$, as required by the strip. The parity reduction over
a patch and its planes is an explicit classical operation whose layout
and latency are still uncosted.

## What the experiment decides and measures

The [off-board compiler](../php/walk_lake_machine.py) solves signed
Clifford flows once per logical block and produces XOR masks for each
meter and surviving line. The run accumulates separate packets for the
physical sign discrepancies and the decoder's estimate. The simulator
uses the former to generate noisy reports and to score the result.
The controller combines a report with the estimate when choosing a
branch. Reading a packet clears its accumulated signs while charges,
messages and pending comparisons continue. The [logical amplitude
calculation](../php/walk_factory_theory.py) supplies the non-Clifford
statistics and the conditional output fidelity. The model assumes
the compiled program and reliable classical processing are available.

The [stationary sources](../php/walk_lake_sources.py) use software
matching on their own internal detectors. The [source graph check](walking-lake-source-bound.md)
runs once per cached graph and switches to a unit-cost graph if the
weighted projection fails its test. A separate [check of each correction](walking-lake-matching-review.md)
limits the effect of a long or inaccurate match. The T seed is open in the
Clifford simulation and grows for $d+1$ rounds using the
[inclusive diagonal reset pattern](walking-tip-audit.md#inclusive-diagonal-preparation). Faults during growth
can give an undetected logical error. The Gidney Y+ source uses
$2d+2$ rounds, shifting its start earlier in the existing padding to
include $\lceil d/2\rceil$ noisy CSS extraction rounds after the
non-CSS transition. This separates the transition from the open
matching boundary. Only the product of the two line signs matters
for Y+. The source's departure probes cancel against the next walking
comparison and are hidden from matching. Its predicted check changes
and frame bits pass to the CSS channel.

Three outcomes matter when reading a result.

* A nonzero factory check permits retry. Running out of attempts sets
  `exhausted`. The default limit is three.
* A final Lake promotion with no legal absorber sets a sticky
  `rejected` flag. This aborts release of the entire computation,
  including a factory success. The controller stops before the next
  decision. The incomplete word can depend on the open chain's sign
  reference. The experiment supplies no recovery for that live data.
* Only an accepted attempt without that abort sets `released`. The
  conditional entanglement fidelity of the five-wire operation is a
  separate score. A release flag alone cannot certify the answer.

The one ideal terminal syndrome probe closes the remaining CSS data
after the program. The simulation then allows two guard slots to drain.
[Consecutive requests](walking-lake-sequence.md) now share that single
terminal probe. Continuing past the final scoring cut remains open.

## Verify

Run from the repository root with the [walking dependencies](../requirements-walk.txt) installed.

```sh
python -m tests.check_walk_lake_proof
python -m unittest tests.test_walk_lake_rect tests.test_walk_lake_sources \
  tests.test_walk_lake_machine tests.test_walk_lake_pair \
  tests.test_walk_lake_examples tests.test_walk_lake_view
python -m php.walk_lake_channel_audit --adjacent
```

The tests compare physical fault propagation with the gate schedule,
replace the source probes by a clean walking round, check the signed
packet maps and replay the two dock branches with identical noisy
prefixes. The [boundary audit](../php/walk_lake_channel_audit.py)
injects each single physical fault in the first and last two extraction
rounds of an XX or ZZ join and the adjacent single-patch rounds. At
distance 7, drift phase zero, 81,624 physical alternatives reduced to
26,816 cases. [All passed](walk-lake-channel-audit.json) without a wrong sign or timeout.
For the [browser checks](reproduction.md), run `npm run test:browser` after setup.

To force a retry in an otherwise clean experiment, flip
the first T seed and fix the dock coin.

```sh
python - <<'PY'
from php.walk_lake_pair import Run

run = Run(d=7, p=0, seed=1, strike=True)
result = run.execute(coin=1)
assert [a["syndrome"] for a in result["attempts"]] == [3, 0]
assert result["released"] and result["fidelity"] > 1 - 1e-12
print([(run.steps[i]["left"], run.steps[i]["right"]) for i in (34, 69)])
PY
```

The two pairs are `REJECT` with `CX` and `PORT` with `WAIT`. The
computer computes the parity exactly once while the factory incurs
two attempts.
