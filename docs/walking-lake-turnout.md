# A continuously walking Bell port

[Layout experiment](../php/walk_lake_turnout.py) · [Gate checks](../tests/test_walk_lake_turnout.py) · [Signed Bell experiment](../tests/test_walk_lake_loop_bell.py)

**Earlier layout.** This page describes the [recorded switch and bank transfers](walk-lake-turnout.json)
on a [switched device](../rtl/walk_lake_device.sv). Its viewing instructions
refer to the original six-row replay. The [main viewer](gallery.md#two-panel-bell-port)
now shows a [forward-only port](forward-port.md) on the main lanes.

**Wiring caveat.** The six rows are a schematic. The loop exits connect end faces. At distance seven each exit raises 14 sites to six possible neighbors. See the [connectivity audit and two-panel surgery alternative](walking-lake-aperture.md) for the coupler graph, a nonplanarity witness and a circuit experiment that removes the switches.

## Where a SWAP helps

Build each module as a pair of equally long lanes with ordinary local
couplings throughout. F and W share a circumference, as do D and V.
Only connections **between modules** are scarce. All four lanes advance
one doubled lattice coordinate per round, with the same alternating
vertical motion. The lengths of the two modules can differ.

For example, SWAP D2,D3 first uses XX on D2,V2, then simultaneous ZZ
on D2,D3 and V2,V3, then XX on D3,V3. The [installed route](../php/walk_lake_machine.py)
includes the required preparations and reads. The whole sequence travels
with the lanes. An off-board compiler can use such routes to bring data
to a logical operand of a port. The current computer SWAP addresses are
D0 through D4. The existing port has a dedicated D5 destination.

A SWAP before a merge can change **which state arrives**. It cannot keep
an ordinary moving XX seam on a short fixed bank. Index the crossing edges
by the smaller x coordinate of their endpoints on an unrolled strip. Over
$H$ rounds the two walking templates together sweep $H+2d-2$ positions
for an even start. At distance seven the first round needs 13, the second
already needs 14 and the full 328 rounds visit 340 unrolled positions.
On two equal seven-panel rings the seam would use the whole 112-link cut.

## Make the pair where the couplers are

The only inter-module contact in the installed program is XX on W5,D5.
Both are freshly prepared in the Z basis. We can choose their birthplace.

1. Put a one-panel circular walking lane on each side of the module boundary.
   Reserve the W5 and D5 spaces on the long lanes, leaving them vacant.
   Initialize W5 and D5 on the short loops. Use their ordinary decoder
   addresses from birth.
2. Measure XX for the ordinary $H$ rounds across the two loops. Each loop
   has circumference $P=2(d+1)$, exactly one panel. The seam can walk all
   the way around it repeatedly. The other simultaneous contacts, including
   W6,W0 and the computer's local XX, proceed on the long lanes.
3. Split the pair. During the guard, independently divert each half into
   its moving vacancy. A loop can keep circulating while the other half
   is already on the long lane. Finish the usual [Bell protocol](../php/walk_ring_port.py)
   with F0,W0 and W5,W6, then the four destructive measurements.

A **turnout** is a fixed alternative set of CX couplings at a transverse
cut. Ordinarily the loop's last column couples back to its first.
For one pitch, send its crossing CX gates to the start of main panel 1
instead. The corresponding slot arriving from main panel 0 is vacant.
No logical SWAP, measurement, additional CX layer or decoder reset is
needed to transfer a half.

Take the start of the turnout to be round $a$, a multiple of $P$. For a
gate operand at local coordinate $x$ in round $t$, let $u=t-a+x$. Before
the turnout, use loop coordinate $u$ modulo $P$. During the turnout use
the same rule for $u<P$, and main coordinate $u$ modulo $NP$ otherwise.
After round $a+P-1$ all surviving data are in main panel 1. The walking
template spans $0$ through $P-2$ in x. It fits once on the short loop,
and the diverted portion lies inside the vacancy. A CX across the switch
has endpoints at loop $P-1$ and main $P$. Add the vertical gait before
assigning sites to the two loops during a merge.

## Timing and programming

In a module with $N$ panels the left edge of column $j$ is at $t+jP$
modulo $NP$. Leave spare factory work panels between W4 and W5, so
W5,W6,W0 occupy columns $N_F-2,N_F-1,0$. D5 is at column 5. This keeps
the installed wrap join local. With split round $s$, a local counter gives

$$
a = s + ((-jP-s) \bmod NP).
$$

Delivery takes less than $(N+1)P$ rounds after the split on each side.
The controller checks delivery before closing the ordinary guard. No least
common multiple or host decision is needed. Both modules require the same
pitch phase. Longer strips can need extra guard time. The fixed program
faults if delivery would overrun the guard. Extending it would require
sampling those additional noisy walking rounds.

For the **continuous reference** at $d=7$, the factory has 8 panels per
lane and the computer has 9. Times below are half open.

| Rounds | Physical operation |
|---|---|
| 200256–200584 | Prepare the pair on the loops |
| 200584–200912 | Walk XX around the loops for 328 rounds |
| 200944–200960 | Route D5 to the computer |
| 200992–201008 | Route W5 to the factory |
| 201240 | End the guard and start the next contacts |

Both deliveries fit in 96 of 328 guard rounds. For 24 factory panels and
9 computer panels the same reference split would need 24 extra rounds.
The host can keep the existing PORT instruction. Other applications
would need an explicit protocol for consuming the shared Bell pair.
The loops alone cannot measure an arbitrary pair of occupied remote
logical qubits.

## RTL and the decoder

Build `walk_lake_device` with `WALK_LAKE_PROTECTED`, `WALK_LAKE_PINS`,
`WALK_LAKE_SPATIAL` and `WALK_LAKE_TURNOUT`. Set NF and ND to the two
module sizes. The panel address order is F, W, W′, D′, D, V. The long
programs use the accelerated co-simulator with the same controller,
aperture, decoder and gate descriptors. The full gate bus is combinational.

* **Control.** [Three copies](../rtl/walk_lake_turnout.sv) track both
  physical displacements, loop occupancy, split and exit state. They
  advance only on acquisition. Two matching trusted words must agree at
  the selector. A dissenting rail stays excluded until reset. Guard
  violation, an unavailable seam or loss of quorum suppresses issue.
  The existing simultaneous Z preparations distinguish the Bell pair
  from the H4 scratch use of D5. No additional program bits are needed.
* **Gates.** The [physical grid](../rtl/walk_lake_turnout_grid.sv)
  separates the two pieces of a moving panel for every one of the six
  layers. CX words retain their local direction. The external exit
  selectors choose which coupler carries that direction at the cut.
  In a 16-round exit, the first two rounds arm the selector before the
  walking stencil touches it. The viewer counts CX commands on each layer
  from checked bus samples, including zero.
* **Acquisition.** The [pin router](../rtl/walk_lake_turnout_pins.sv)
  takes the incoming check sheet at time t and the outgoing sheet at
  t+1. In a switch pitch it combines a suffix of the loop with a prefix
  of main panel 1. Even the last expansion, already wholly on the main
  strip, belongs to this acquisition. The late instrument face retains
  its original cut. The comparator and input queues keep seven virtual
  addresses per row. No queue has to cross a switch.
* **Service.** The [decoder](../rtl/walk_lake_spatial.sv) has 36 physical
  panels and 72 sector engines at 8/9. Dispatch uses its own position and
  the queued timestamp. Each loop holds both sectors and all four planes.
  After the last comparison of the exit pitch, the loop bank transfers
  into panel 1 while the vacant panel 0 clears the loop. A live array
  transfers 396 bits per sector per clock for seven clocks. With the
  entire array empty, only metadata advances, in one clock. Syndrome
  coordinates stay attached to the same lifetime throughout.
* **Remaining classical wiring.** The receiver still treats the two
  halves as a joint decoding problem until the guard ends. After an exit
  the two banks can be far apart. They use a selectable classical path
  for state, detections and results. The pin and comparison permutations
  are also wide. Their physical latency and routing cost are unmeasured.
  The 16-link count describes only the inter-module quantum couplers.

The [directed run](walk-lake-carry.json) tests a live transfer.
At 200,956 two X faults on last-layer D5 idles
leave one visible endpoint. At 200,960 the live decoder bank moves from
D′ to D panel 1. The endpoint reaches level 1 at 200,964. At 201,004
two Z faults on W5 repeat the experiment in the other sector. At
201,008 W′ hands off to W panel 1.

## Which classical connections cross the gap?

The decoder banks are fixed in the lab. The dots in the close-up walk
one doubled lattice step per round. The **brackets** mark the bank
holding the state for the selected comparison. It owns a whole patch for
a pitch, even when some measurements arrive from the next panel.
The strips below the volume identify the two owners directly. On a
short loop the same bank can own several pitches in succession.

All 1,946 ordinary along-lane contacts in the switched recordings use
consecutive panels, including wraps. The 735 ordinary transverse contacts
pair F with W or D with V at equal columns. Their equal circumferences
preserve alignment within a module. There are nine W5,D5 contacts
between modules. Those start at physically adjacent loops.

The interesting case comes *after* the split. The table gives physical
bank addresses for the [directed replay](walk-lake-carry.json).
Each bracketed number refers to a fixed panel on its own strip.

| Comparison | W5 bank | D5 bank | Event |
|---:|---|---|---|
| 200,912 | W′ | D′ | Quantum XX ends |
| 200,957 | W′ | D′ | D5 charge appears at a site on D[1] |
| 200,960 | W′ | D[1] | D5 decoder transfers |
| 201,005 | W′ | D[3] | W5 input toggles Z on D5 |
| 201,008 | W[1] | D[4] | W5 decoder transfers |
| 201,016 | W[1] | D[4] | W5 level-1 exit toggles Z on D5 again |
| 201,075 | W[5] | D[8] | Last delayed decoder link has closed |
| 201,240 | W[7] | D[0] | End of guard |

Once both halves have left, the two addresses at comparison $t$ are
$(6+\lfloor t/16\rfloor)\bmod 8$ and
$(5+\lfloor t/16\rfloor)\bmod 9$. The 48-round head start of D5
gives a three-panel offset immediately after W5 arrives. Equal speeds
preserve that offset until one strip wraps. Physical wire lengths depend
on the layout. A single fixed connection between equal panel numbers
would miss this pair.

Three kinds of communication have different lifetimes.

* **Local motion.** The [bank shift](../rtl/walk_lake_spatial.sv) runs
  east, around a loop or across a turnout. The pitch transfer carries
  the state of both sectors. The syndrome backlog stays at the input.
* **Decoder neighbors.** A split takes effect at different times in the
  [lane](../rtl/walk_lake_lane.sv). The axial seam closes on Fine, L1,
  L2 and L3 at offsets 0, 7, 19 and 55. The transverse links close at
  offsets 7, 19, 55 and 163. The receiver uses its final boundary rule
  from offset 163. Until then, cells across the old seam can still
  interact. In this run the banks have separated for 115 of those rounds.
  Across all nine deliveries, no recorded charge moved between the two
  halves after the first bank left its loop. Only Fine and L1 had any
  recorded state on the pair during the separated part of the link
  window. Other noise samples could still use the upper links.
* **Sign accounting.** In the [joint sign convention](../php/walk_lake_channel.py)
  W5's incoming parity at 201,005 and its high boundary exit at 201,016
  each contribute the same Z on D5. They cancel. These are two committed
  XORs from a local trajectory on W5. After unlink, each side could
  accumulate the signs it owes the other and send a few bits by the
  next consumer, including the parity of unfinished chains at close.
  See the [change of reference](walking-lake-adaptive.md#3-signed-surgery-with-a-moving-reference)
  for why unfinished chains matter.

The current RTL retains a wider connection through the entire guard.
While paired, a sector with work runs on the W side. It selects D's
2,772 state bits and 28 detector bits and returns D's updated state and
flags. These are logical bus widths. The simulator models no propagation
delay for this selection. This also differs from the physical pin to
virtual comparison queue permutation, which needs its own routing design.

### A later exit can keep the wide connection local

A scheduling alternative is to let both halves **keep walking** on
their loops until split + 163. Each then takes its next vacancy
independently. No need to wait for an empty decoder. For the directed
case that gives D5 at 201,088 and W5 at 201,120, finishing at 201,136
with 104 spare rounds. In the nine handoffs the remaining margin ranges
from 24 to 136 rounds. Even the bound $163+9\cdot16+16=323$ fits the
328-round guard for these two lengths.

This [calendar check](../tests/test_walk_lake_port_locality.py)
leaves the recorded RTL unchanged. Exploiting it needs separate lane
execution after unlink, local accumulation and timely exchange of sign
bits, and replay with the injected faults retimed to the new exits.
The experiment still uses the earliest vacancy and joint engine.

## Cost and evidence

At distance seven the loops use **16 distinct inter-module CX links**.
Each local exit adds 15 links. Each loop occupies one extra 128-site panel
including its ordinary wrap couplings. Dense connectivity inside each
paired strip is part of the cost. These numbers assume that the loop wraps,
inter-module links and selectable exits can run the standard six-layer
circuit with the ordinary gate durations and noise.

Run from the repository root with the [walking dependencies](reproduction.md).

~~~sh
python -m php.walk_lake_turnout --lengths 8 9
python -m unittest tests.test_walk_lake_turnout tests.test_walk_lake_loop_bell
~~~

* All 125 collision-free join groups in the installed tables have local
  operands apart from the fresh W5,D5 pair. The check covers equal, coprime
  and unequal noncoprime module lengths.
* The layout audit places eight Bell deliveries from the continuous gallery,
  including the high-noise failure and two deliveries in the reuse program.
  The longest took 144 guard rounds. From birth through the first round
  after both transfers it checks 7,866,624 individual site commands and
  matches 200 recorded fault locations. It checks that every surviving
  data wire has the same physical address at the next input. This is a
  placement check on the affected rectangles. It preserves the original
  logical outcomes, including any failures.
* The separate Stim experiment uses a shorter $P$-round join and different
  exit times. It verifies both signed Bell correlations, including logical
  flips inserted between the exits. The shortest graphlike error had length
  $d$ in each basis at $d=3,5,7$ under the test circuit's noise model.

### Regenerate the switched runs

~~~sh
python -m php.walk_lake_gallery
python -m php.walk_lake_pair build/programs/handoff.lake --turnout 8 9 --seed 4 --p 3e-5
python -m php.walk_lake_turnout_view --jobs 3
~~~

The [recorder](../php/walk_lake_turnout_view.py) reruns the eight
continuous inputs and a [directed transfer](walk-lake-carry.json). It
compares hardware detector events and internal passes with the reference
at runtime. Before reusing the gallery traces it checks the gate
descriptors, aperture words, frame outputs, physical movement, recorded
decoder passes and per-row service times. The [bus audit](../php/walk_lake_turnout_gates.py)
expands selected full frames including every exit round, a joined pitch
for each pair, and all recorded fault rounds on the pair up to delivery.
Unchanged combinational inputs share one expansion. The standalone
[raw T regression](../tests/test_walk_lake_device_replay.py) uses the
uncompressed device with its full bus.

The nine runs cover **3,046,512 walking rounds**, 303,768 detection
events and 1,386,910 nonempty state snapshots. All 18 exits were
delivered without parking. At 100 clocks per round there were no
delayed acquisitions and the busiest row took 37 decoder clocks.
Instrument results still require local buffering. The audit checked
30,081,024 five-bit site commands across 1,088 sampled frames, including
all 204 recorded faults on the pair through delivery. There were 629
distinct gate expansions.

The [transfer test](../tests/walk_lake_turnout_spatial_tb.sv) fills
both sectors with complementary synthetic payloads. It checks every
register bit through every transfer clock, both orders, simultaneous
delivery, and a detector row queued behind the move. [Control
tests](../tests/walk_lake_turnout_control_tb.sv) inject independent
storage faults and a guard overrun.

The original high-noise recording still releases an incorrect result.
In the directed run, extending either two-site idle string to three
sites toward the interior can instead trigger rejection at 201,240.
The [same rejection](../tests/test_walk_lake_turnout.py) occurs in the
unswitched reference circuit at this seed. These are selected cases and
give no estimate of a threshold or rejection rate. Common faults on a
selector or voter, correlated link errors, timing closure and fault
tolerance at scale remain open.
