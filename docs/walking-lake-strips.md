# Fixed bridges between walking strips

[Archived handoff in the lab frame](strip-bridges.png) · [Program format](walking-lake-program.md) · [Run a job](reproduction.md)

**Earlier layout.** This page and its viewing instructions describe the archived
parked-strip experiments. The [current viewer](gallery.md) shows the
[forward-only port](forward-port.md) with two continuously walking modules.

The factory uses two circular strips, F and W. The computer uses D and V.
Each strip can run syndrome extraction on its own. Every inter-strip quantum
gate uses one of six fixed groups of couplers. We call one such group a
**bridge**. A single bridge on F–W serves F0, F1 and F4 at different times.
Horizontal ZZ joins use the ordinary walking memory couplers anywhere on a strip.

| Boundary | Fixed laboratory panels | Use |
|---|---|---|
| F–W | 1 | Factory ancillas and routes |
| W–D | 5, 3 | Bell handoff concurrent with a computer instruction |
| D–V | 0, 1, 2 | Computer routes, including parallel SWAP measurements |

The physical assumption is that connections between modules have a separate
cost or a hard limit. [Field et al.](https://arxiv.org/abs/2308.09240) give
examples of tunable couplers between superconducting chips. The design here
assumes local CX gates across a bridge with the same duration and error model
as other CX gates. The package, control electronics and any difference in
link quality require separate engineering.

## One handoff, three joins

Use **Lab** and expand **Bridge schedule** on the PORT instruction in
**Strips · Bell handoff**. The 18-byte program selects the data operation
while the local controller chooses its actual start. Every interval is
half open. These times count surface-code rounds.

| Tick | What happens |
|---:|---|
| 206,296 | The selected layer is known. Alignment starts with all four strips moving. |
| 206,352 | D arrives after 56 rounds. Its memory checks continue in place. |
| 206,384 | W arrives after 88 rounds. |
| 206,400 | V arrives after 104 rounds. F continues walking. |
| 206,456 | W5–D5 opens at physical panel 5, D0–V0 opens at 0, and W6–W0 opens across the W wrap. |
| 206,464 | Inspect the simulated D0 fault. In **Physical gates**, layers 2, 3 and 4 use 6, 6 and 14 cross-strip CX gates across the two bridges. |
| 206,784 | Both bridges close. W, D and V resume motion during the full separation guard. |
| 207,112 | The guard has elapsed. The controller can collect the corrected joint signs. |

![Gate layer 4 with seven cross-strip CX gates at W5–D5 and seven at D0–V0](strip-couplers.png)

The same input in **Strips · reject and retry** has a deliberate Z on
the first seed. CHECK gives 3, then 0 on the second attempt. The handoff
begins at 433,720. Live data continues to accumulate syndromes during the
extra attempt. The serial program has no list of handoff times.

## Addressing and timing

There are seven logical slot addresses on each strip. The number of
physical panels can be larger. In the example the lengths are 8, 7, 9 and
10, giving lap times of 128, 112, 144 and 160 **moving** rounds at distance 7.
Extra panels are vacant space on the tape. Increasing length does not extend
the five-wire instruction set.

Let $P=2(d+1)$ be a panel pitch in doubled coordinates and $N_r$ the
physical panel count on row $r$. The lab x coordinate of slot $j$ is

$$
x_{r,j}=(s_r+P c_{r,j}) \bmod (P N_r).
$$

$s_r$ is the row's accumulated displacement. Usually $c_{r,j}=j$.
Use $c_{W,0}=7$ modulo the W length. The installed routes need W6 adjacent
to W0. They never join W0 to W1, so spare W panels go in that gap.
Slot order and all other reserved gaps are checked against the layer ROM.

The [off-board compiler](../php/walk_lake_program.py) still chooses routes.
The bytecode, four local feedback bits, serial data and load wires are unchanged.
An instruction's duration depends on the layers it actually issues. It also
depends on the chosen branch, attempts, decoder readiness and installed lengths.
A lap is a property of one strip. Block retirement has no shared lap barrier.

1. Once a branch selects its next layer, the controller reserves
   $R=P\max_r N_r$ rounds if the layer contains any XX join. All the
   simultaneous joins share this reservation. No speculative positioning
   before the decision is needed. A layer containing only ZZ skips alignment.
2. For target panel $b$ walk each participating strip for
   $(Pb-x_{r,j})\bmod (PN_r)$ rounds, then extract checks in place for
   the rest of $R$. Uninvolved rows continue walking. Each strip has its
   own position counter. No least common multiple of lap times enters the rule.
3. All participating strips stay parked for the $H$ joined rounds. A concurrent
   ZZ uses whichever extraction circuit its strip is running. At the split
   normal walking resumes for all $H$ guard rounds. For the three upper
   decoder levels in RTL, $H=328$. A controller stall holds the offered plan.
   It cannot consume a second report or issue a second gate on the same row.

For an isolated computer layer, put its lowest D–V contact at 0, so a
neighboring simultaneous contact reaches 1. During PORT, W5–D5 at 5 leaves
D0 through D2 on available bridges. For a concurrent D3 or D4 join, send
W5–D5 to 3 instead. D3 and D4 then reach 1 and 2. This explains the second
handoff bridge even though the six recordings use the first. The
[ROM test](../tests/test_walk_lake_strips_rom.py) exercises all 125
collision-free combinations of join operands formed from the installed layer
tables, including combinations that a particular control flow never selects.
The controller rejects an unavailable alignment. It has no fallback to dense
links. Extending the installed routes requires rerunning this check.

## How much hardware changes?

The [grid](../rtl/walk_lake_strip_grid.sv) checks that both participants
are stopped and aligned at the same installed panel. Count undirected
nearest-neighbor links used by CSS extraction, including every horizontal
memory and join position. Each parked vertical stencil crosses its cut on
$2d-1$ links with at most $d$ active in one layer. The original continuously
moving XX stencil visits the whole cut in a lap.

| Distance seven | Within strips | Across strips | Total |
|---|---:|---:|---:|
| Seven panels each, continuous | 6,720 | 336 | 7,056 |
| Seven panels each, fixed bridges | 6,720 | 78 | 6,798 |
| Eight, seven, nine and ten panels, fixed bridges | 8,160 | 78 | 8,238 |

This counts distinct hardware pairs, excluding single-qubit controls,
station circuits and classical wiring. Unequal lengths are a synchronization
stress test. The extra panels cost area. A benefit over optimized stationary
layouts depends on the physical cost of links, alternative routing and noise.

## Simulator, RTL and decoding

* [Python motion](../php/walk_lake_strips.py) uses a small placement search.
  [RTL](../rtl/walk_lake_strip_motion.sv) computes the installed placements
  directly on three rails. A reserved internal control word requests alignment.
  A separate issue edge opens the layer after all the ordinary comparison
  rows have been accepted. The host never supplies positions.
* [The channel](../php/walk_lake_channel.py) samples actual gate and idle
  faults during alignment and parking. A parked extraction uses zero
  displacement in both axes. At even cuts, the outgoing expansion and the
  next incoming contraction refer to the same checks. Their XOR continues
  through mode changes without resetting the decoder or reading a perfect
  boundary. [Mixed-circuit tests](../tests/test_walk_lake_parked.py) check
  both bases and find graphlike distance $d$ for an isolated XX experiment
  at $d=3,5,7$. These checks do not prove a decoder threshold.
* [The physical pin adapter](../rtl/walk_lake_strip_pins.sv) maps both halves
  at acquisition into the existing seven-bank decoder coordinates. It saves
  the cut for late station faces. FIFO service cannot move the physical tape.
  The decoder still advances its **virtual** bank every pitch of comparison
  time. Its state is associated with the patch, but can reside in a different
  physical column while that patch is parked. This version assumes a separate
  classical fabric with strip-wide permutations and the existing inter-row
  state paths. The sparse link constraint applies to quantum couplers.
* [The integrated device](../rtl/walk_lake_device.sv) selects this layout with
  `WALK_LAKE_STRIPS` alongside `WALK_LAKE_PROTECTED`, `WALK_LAKE_PINS` and
  `WALK_LAKE_SPATIAL`. Use parameters NF, NW, ND, NV, each at least 7 and
  $R\le 1023$ for the 10-bit row counter. Physical pins are the parity
  interface. The older standalone raw-report reducer assumes continuous motion.
  `position`, `walk`, `st_row` and `st_x` describe the lab coordinates.
  `bank`, `phase`, `st_addr` and `st_phase` in the internal schedule refer
  to the virtual ring.
* [The gate audit](../php/walk_lake_strip_grid.py) compares the emitted
  controls with independent lifetimes and positions, including every change
  of gait, launch, split and measurement. The full-bus adjacent CX regression
  compares 111,132,672 five-bit commands in 4,256 physical rounds.
  The [grid replay](../tests/check_walk_lake_strip_grid.py) evaluates 7,113
  representative frames in Icarus and reuses identical strip commands.
  All 7,847,776 strip lookups across the six recordings are checked against
  an independent reconstruction. The [archive loader](../php/walk_lake_strip_gates.py)
  checks 11,473 physical fault locations against the gate words displayed.
  The station matcher and quantum noise simulator run in Python.

## Reproduction

Build the [gallery](gallery.md), install the [dependencies](reproduction.md)
and run the following commands from the checkout.

~~~sh
python -m php.walk_lake_pair build/programs/handoff.lake --protected --seed 4 --p 2e-6 --trace build/hand.json
python -m php.walk_lake_pair build/programs/handoff.lake --protected --lengths 8 13 9 11 --seed 4 --p 2e-6
python -m php.walk_lake_pair build/programs/handoff.lake --protected --lengths 7 7 7 7 --strike-at 0
python -m unittest tests.test_walk_lake_parked tests.test_walk_lake_strips_rom tests.test_walk_lake_strip_pins
python -m unittest tests.test_walk_lake_strip_grid tests.test_walk_lake_strip_grid_integration
~~~

The command line defaults to sparse bridges. Pass `--continuous` for the
older fully connected schedule. Python callers opt in with
`Run(strips=Strips())` or `RTLRun(strips=Strips(), protected=True)`.
A trace includes half-open motion segments, cumulative displacements,
movement masks and the actual reservation times. The RTL co-simulator
independently checks comparison parity, signs, controller choices and
decoder register snapshots.

All six [archived strip recordings](walk-lake-strips.json) passed their
individual output checks. At the simulated budget of 100 classical clocks
per round, they recorded zero additional acquisition stalls. The reserved
travel and parked rounds are already charged. This result is specific to
the sampled trajectories, assumed station interface and controller model.
There is no placed timing result or large-distance fault-tolerance claim.
