# The Pattison–Haah–Preskill simulator

[Open the simulator](https://ecpeterson.github.io/quantum-tape/) · [Project overview](../README.md) · [Paper, version 1](https://arxiv.org/abs/2611.23919v1) · [Walking processor](gallery.md)

Run the commands from the repository root.

**Original processor · Python 3.11+ and the standard library.** Run from this directory. The
module name `php` comes from the authors' surnames.

```sh
python3 -m php view
python3 -m php run examples/interference.phpq --device system --levels 2
python3 -m php run examples/phase.phpq
python3 -m php run examples/bell.phpq --shots 100
python3 -S -m unittest tests.test_state tests.test_tiles tests.test_steane
```

Open **`build/index.html`**. Change **Steane levels**, **Gate p**, **SWAP p**,
**Decoder p** or **Wire p**, then click **Run simulation**. A blank
seed gives a fresh shot. A fixed seed lets you repeat it. Changing
**Classical links** rebuilds the displayed circuit immediately. The page runs
the same Python simulator locally in a WebAssembly worker and needs no
server. The last live shot for each wiring choice stays available
alongside the recordings until you reload or close the page.

For a **fully offline** export, run `npm ci --ignore-scripts --no-audit --no-fund`
once before `python3 -m php view`. Without the npm package the recordings
still work offline and the first new simulation downloads the pinned Python
runtime. See the [browser guide](runtime.md) for details.

## Try fast classical wires

```sh
python3 -m php view --broadcast --seed 7
```

**Encoded device** opens in **Full circuit · 1D** with fast classical
links. Click **Trace CS broadcast · t 56**. The bit issued at tick 48
reaches seven physical controls in one station. Choose **Follow CS.a0 f6**
and **Next use of f6** to see the adjacent qubits it controls.
[Follow the broadcast](ribbon.md#follow-a-broadcast) through the switch.

With one Steane level, the interference circuit uses 1,284 stations per
memory visit with fast wires, down from 4,176 with local relays. That
shortens the time qubits spend moving during decoding. Over a shot the
live quantum SWAP count falls from 301,283,752 to 131,949,748. Change
**Classical links** to switch layouts at the same tick. **Fit all**
rescales the plot, so compare the station counts and bars above it.
Keep **SWAP p** fixed to compare exposure.

**Full circuit · 1D + teleportation** implements the §6 layout. Split one tape into short
tapes and use Bell pairs between neighboring cells to reach distant
operands. In the default gallery, choose **Compare layouts** or append
`#compare` to the URL. It runs [the same interference program](../examples/remote-interference.phpq)
on two 16-slot devices. q5 travels four places each way on the long tape.
On the grid, it arrives beside q0 in a single exchange. Click either
row to inspect its CS, or **See the transfer** for the Bell measurements.
The [grid guide](fast.md) breaks down the costs and shows how
another choice of operands can favor the tape.

Open **Full circuit · 1D + teleportation** or append `#grid1d` to
the page URL. Choose **Distant pair** in **Circuit**, then select CS in **Logical circuit**.
The [seven stages](fast.md#why-does-one-cs-take-220-ticks) account
for all 220 ticks. Click **Fetch** and **Bell · t 267**. Open **How
teleportation works** to see both transfers and select a measurement.

To see a noisy transfer, click **Next changed fixup**. Use
**Follow bit →** below the physical circuit to step from the meter
through the decoder, shared row wire and XOR gates to the receiver's
X control. **Input fault · B2** at the meter traces the change back to
[one faulty SWAP](grid-1d.md#a-faulty-swap-changes-a-correction).

## Read the circuit

![The full physical device at tick 58 with both CS arms live](circuit.png)

Without `--broadcast`, **Encoded device** starts in **Full circuit**. Read each register from
left to right and follow the shift at the right edge to its next station.
Scroll to zoom and drag to pan. **Gate** centers the selected physical
operation. **Fit all** shows every station again. Arrow keys step the
clock and Space starts playback.

- **Full circuit** expands every level of the quantum encoders, extraction,
  decoder trees and physical repairs. Solid blue lines carry qubits.
  Dashed teal and gray wires carry classical 1 and 0. The [drawing
  guide](circuit.md) explains the abstraction boundaries.
- **Full circuit · 1D** routes all live registers at the selected ring
  tick. Select a row or an orange marker, then choose **Sites** to see
  individual buffer and advance SWAPs. **Next SWAP fault** jumps to
  a sampled transfer error. Follow the data output into the next tick.
  Use **Shift + ← / →** to step through the three layers of each
  physical clock. The [ribbon guide](ribbon.md) traces one sampled
  ancilla fault.
- **Full circuit · 1D + teleportation** adds the §6 array, Bell
  measurements, broadcasts and parity trees. Under **Input**, choose
  **Ring program** and click **Run grid** to compile the same source.
  Each layout keeps its own recording and tick position.
- **Classical logic** traces the protected clock, program and readout.
  Click a gate for its inputs, source ticks and output. **Open bit
  decoder** expands that gate's protection. **Next bit fault** finds
  physical flips even when the decoder restored the original bit.

The miniature above the circuit shows the occupied stations or the
selected grid path. **Logical circuit** shows the source gates. Select a
gate to jump to its first scheduled operation. In the ring, **Issue**
shows the current command, **Taps** shows delayed controls at the
switches, and **On data** lists the operations acting now. For example,
[the interference program](../examples/interference.phpq) issues CS at
tick 48. Its two operands reach the switches at ticks 56 and 57 and
interact at tick 58. Click a dot in the [instruction lines](ribbon.md#follow-one-instruction)
on the left of the 1D drawing to follow that bit through the delays
and on to both return switches.

Expand [**Instruction encoding**](encoded_interfaces.md#watch-the-host-encode-a-command)
below the logical circuit to see how each command bit reaches the chip.
The panel shows the host's parity calculation, the transmitted and received
words, the recovered frame marks and the decoder output for the current issue.

## Follow a fault through the compiled gadget

![All live ribbons at tick 43, with the faulty q5 ancilla highlighted](device-1d.png)

Run `python3 -m php view --seed 7`. In **Full circuit · 1D** select the q5 fault at
tick 43 in the strip below the circuit and choose **Sites**. A buffer SWAP puts Y on q5's ancilla a3 at
local station 2,500. Click **Next use of a3** twice to reach the CNOT.
X spreads to the data and the measured syndrome triggers a Z repair
on the same qubit. Both components survive until the next ring tick.
See the [step-by-step trace](ribbon.md#follow-a-swap-fault).

## Follow a circuit fault around the ring

With seed 7, click the q12 fault at tick 22. A Y hits the Z ancilla.
**Crossing** follows the transport. **Next use of a0** reaches the
CNOT that spreads X onto d0. A misleading syndrome adds a Z pulse there.
At tick 23 the next station detects and removes both components. At
tick 24 the highlight disappears. See the [physical walkthrough](physical.md)
for the measurement bits, parities and repair pulses.

![On the fast-wire layout the affected qubit and the repair pulse meet at station 1,282. The amber lines end at that Z gate.](repair-trail.png)

**Play** advances at a fixed tick cadence, including events. **Next
fault** jumps to a recorded location. Select a slot or wire to inspect
it directly. **Clear trace** returns to ordinary wire tracking.
Select a different **Circuit** for an independent recording, or sample
another shot with **Run simulation**.

The amber path compares two replays with the same sampled measurements
and the same other faults. It follows differences on quantum Pauli
frames, measurement and decoder bits, and the feedback circuits. A
branch stops where its values agree again. A changed readout or
conditional S gate is called out separately. Only Pauli differences
propagate beyond a changed phase choice. The trace does not resample
subsequent logical measurements or predict the resulting amplitudes.
See [local replay](../php/web/fault_delta.js) and [tracking between ticks](../php/web/fault_trail.js).

## Choose the noise and code

The default ring gallery records three level-one shots. Each ordinary quantum
gate output independently gets X, Y or Z with total probability 0.00002.
For the level-one interference example the automatic SWAP rate is
`4e-8` with local relays and `9.1e-8` with fast wires. Both target about
12 transport faults. After changing levels or wiring, **Set SWAP p for
≈12 faults** recalculates that rate for the selected circuit.
Decoder and measurement bits flip with probability 0.0000002. No locations
are scheduled or resampled to ensure a fault. Custom circuits, other
levels and explicit circuit noise settings record one shot by default.
Use `--samples` to choose the number of consecutive seeds.
The grid includes its own level-one **Distant pair** recording with
fast wires and a SWAP rate chosen for its schedule. Use **Run grid**
to vary the code, rates or layout independently of the ring.

```sh
python3 -m php view --seed 7 --levels 2 --samples 2 -o build/level2.html
python3 -m php view --physical-p 0 --p 0 -o build/clean.html
python3 -m php run examples/interference.phpq --device system --seed 7 \
    --p .012 --physical-p 2e-5 --logic-p 2e-7 --swap-p 4e-8 --trace build/shot.json
```

The [whole-system guide](system.md) explains fault addresses,
timing, parallel paths and how to compare the same controlled fault
at different code levels. The same code runs with zero to four levels.
T and CS use encoded magic states throughout.

## How does the chip locate a program word?

The physical gate clock runs continuously. The chip needs to find
the first bit of each 16-tick frame on its noisy input wires.
[Equation (4)](https://arxiv.org/pdf/2611.23919#page=20) protects
that alignment with a dedicated metronome wire. The host repeats a 1
followed by fifteen 0s. For every candidate start t the receiver votes
on t, t+16, …, t+240. Nine or more ones enable that frame. A tie gives
zero. This is why a single flipped marker usually leaves the program
unchanged, and why the sample includes 240 extra clock bits.

In **Classical logic**, compare the 16 samples with the protected
output. The displayed tick is aligned with the decoded command after
the input pipeline delay. See [the interface code](../php/s5_1_interfaces.py).

## Reading the implementation

Section numbers follow the [v1 PDF](https://arxiv.org/pdf/2611.23919v1).
The same pieces appear in the overview and the later formal construction.

| Paper | Start here | What runs |
| --- | --- | --- |
| [§2.1, Eq. (1), Fig. 1](https://arxiv.org/pdf/2611.23919#page=10) | [`s2_1_tapes.Figure1`](../php/s2_1_tapes.py) | Two SWAP layers, fixed T and H, then both flanks of each external switch. |
| [§§2.2, 4.1–4.3](https://arxiv.org/pdf/2611.23919#page=14) | [`s4_5_memory`](../php/s4_5_memory.py) and [block channels](blocks.md) | A concrete coherent correction circuit and its action on Pauli faults under concatenation. |
| [§3.3, Eqs. (8)–(16)](https://arxiv.org/pdf/2611.23919#page=34) | [`s3_faults.Family`](../php/s3_faults.py) | Small finite examples of avoidance, weight enumerators, sums, products and composition. |
| [§§3, 4.3, Ingredient 4.2](https://arxiv.org/pdf/2611.23919#page=39) | [Fault locations](../php/s3_locations.py), [Steane blocks](../php/s4_3_steane.py), [gadgets](../php/s4_3_gadgets.py) and [physical reference](../php/s4_3_reference.py) | Concatenated CSS encoders, recovery, transversal gates, magic injection and faulty decoder logic. |
| [§§4.4–4.5, Figs. 7 and 9](https://arxiv.org/pdf/2611.23919#page=40) | [`s4_tiles.Tile`](../php/s4_tiles.py) | Turn a 1D gadget into a depth-three periodic ribbon. Compare physical `tick` with comoving `follow`. |
| §§4.4, 5.3 | [`s4_4_transport.timeline`](../php/s4_4_transport.py), [`s5_3_transport.Transport`](../php/s5_3_transport.py) | Count and sample individual transport SWAPs across the device, including within encoders and during decoding. |
| [§§2.3, 5.1, Figs. 2, 4 and 11](https://arxiv.org/pdf/2611.23919#page=48) | [`s5_1_interfaces`](../php/s5_1_interfaces.py) and [wire guide](interfaces.md) | Encode, inject errors, reconstruct framing, decode commands, then serialize and decode readout. |
| [§5.1, Constructions 5.2–5.4](https://arxiv.org/pdf/2611.23919#page=49) | [`s5_1_encoded`](../php/s5_1_encoded.py) and [circuit guide](encoded_interfaces.md) | Protected clock votes, command and readout circuits with faults between layers. |
| [§§2.1.2, 4.2, 5.2](https://arxiv.org/pdf/2611.23919#page=51) | [`s5_2_operations.compile_circuit`](../php/s5_2_operations.py) | Sort distant partners into adjacent slots and lower gates to native instructions. |
| [§5.2, Fig. 12](https://arxiv.org/pdf/2611.23919#page=52) | [`s5_2_reference.Figure12`](../php/s5_2_reference.py) | Inspect every auxiliary register, including H on unused paths, and the relative delay for CS. |
| [§§3.1, 5.3, Eqs. (7) and (24)](https://arxiv.org/pdf/2611.23919#page=53) | [`s5_3_processor.run`](../php/s5_3_processor.py) | The complete logical tape. Only decoded symbols drive the gate bank. |
| [§5.3, Construction 5.5](https://arxiv.org/pdf/2611.23919#page=52) | **[`s5_3_system.run`](../php/s5_3_system.py)** and [system guide](system.md) | Execute the encoded ring from input pins through protected controls, gates, memory and correction to host readout. |
| [§§2.4, 6.1–6.5, Figs. 13–14](https://arxiv.org/pdf/2611.23919#page=60) | [`s6_fast.Memory`](../php/s6_fast.py) and [grid guide](fast.md) | Serial addressing, two-way Bell measurements, parity trees and delayed Pauli corrections. |
| §§6.1–6.5 | [1D transport](../php/s6_1_transport.py), [protected controls](../php/s6_3_controls.py), [`s6_5_encoded`](../php/s6_5_encoded.py) and [physical grid guide](grid-1d.md) | Route Bell pairs, measure the two blocks at each hop, decode the reports and apply conditional Pauli gates after one tape rotation. |
| [§6.6.1, Compilation A and B](https://arxiv.org/pdf/2611.23919#page=65) | [`s6_6_compilation`](../php/s6_6_compilation.py) | Fetch individual operands or align a dense layer by edge coloring. |

[Simulation notes](simulation.md) explain the exact phase arithmetic,
what can be contracted, and where each trace changes its time convention.

## Write a circuit

Start with `QUBITS n`. Give one instruction per line. Indices start at 0,
comments begin with `#`, and `q0` is the **leftmost** bit in reported states.

```text
QUBITS 2
CX 0 1    # |11⟩ → |10⟩
H 0
CX 0 1    # (|00⟩ − |11⟩) / √2
M 0
M 1
```

| Instruction | Effect |
| --- | --- |
| `H i`, `T i`, `S i`, `X i`, `Z i` | Hadamard, phases π/4 and π/2, or a Pauli. |
| `CS i j`, `CZ i j` | Apply i or −1 to the amplitude of the two-qubit \|11⟩ component. |
| `CX i j`, `SWAP i j` | Controlled X with first operand as control, or exchange. |
| `M i`, `RESET i` | Measure Z and prepare \|1⟩. Only M appends the old bit to the result. |

```sh
python3 -m php run examples/route.phpq --trace build/route.json
python3 -m php view examples/route.phpq -o build/route.html
python3 -m php run examples/remote.phpq --device grid --side 3 --slots 4
python3 -m php run examples/broadcast.phpq --device grid-1d --levels 1 --swap-p 7e-8
python3 -m php memory Y4 --physical
python3 -m php memory X0 X1
python3 -m php run examples/bell.phpq --shots 100 --memory-p .05 --levels 3
```

- **`run`** reads a file or `-` for standard input. `output` contains
  decoded M results in source order. `probabilities` describes the **final**
  quantum state conditioned on that shot, including resets. It is `null`
  when the full register exceeds the small enumeration budget. Use
  `--shots` for a histogram of measurement strings. Seeds start at 7 by
  default and increment by one per shot.
- **`view`** records the encoded ring and two physical grid examples.
  It also records your custom program on the grid when it fits the
  replay budget. The grid starts with three rows and three columns,
  growing the number of slots per cell as needed. Use **Run grid** to
  change either the array size or the tape length. Long tapes show the
  gate bank and contract the idle return path. The HTML includes the
  circuit, trace and outputs. Share it only if you intend to share those.
- **`memory`** entangles a data qubit with an untouched reference, encodes
  it, injects the listed faults together, and tests Bell fidelity after
  recovery. `--physical` runs every SWAP on the entire ribbon.
  `Y4` gives 1. The simultaneous pair `X0 X1` gives 0.

## Scope of the simulation

**`--device system`** integrates the computation code with the §5 ring.
**`--device grid-1d`** uses the same code for the §6 grid.
**`--device tape`** (the CLI default) and **`--device grid`** execute
logical tiles. The paper specifies [Ingredient
4.2](https://arxiv.org/pdf/2611.23919#page=39) by its required properties.
This implementation does not supply the complete family of fault-tolerant
physical gate gadgets, a folded chip layout, or a threshold verification.

- Equation (24) uses H, CS and measure/reset with **13 pins**. Source T
  gates select a variant with the fixed T tile from §2.1 and four extra
  encoded input wires. That variant uses **17 pins**. S, X, Z and the
  two-qubit derived gates need no extra wires.
- **`--p`** flips individual tape interface bits independently. It defaults
  to zero for `run` and .012 for the illustrative `view` recordings. The
  classical program and readout code is a concrete [16, 4, 8] linear code.
- **System** and **Grid 1D** use a Steane block with 7, 49, 343 or 2,401 lanes per
  logical qubit. Level 0 is bare. `--physical-p` adds independent
  gate-output faults. `--logic-p` sets the decoder and measurement
  flip probability. Outside the automatic gallery it defaults to the
  physical rate. `--swap-p` sets the probability of a Pauli on each
  quantum transfer, including the two original incoming moves. Set it
  to zero for ideal transport. Outside the automatic gallery, omitting it
  retains only the two incoming draws at `--physical-p`. Providing any
  circuit rate or an explicit `--fault` disables the automatic rates.
  Fresh encoders are unverified.
- The CLI logical tape with **`--memory-p`** adds independent physical Pauli faults before one
  ideal recovery per slot per lap. `--levels 0` selects a bare qubit,
  `--levels 1` a nine-qubit Shor block, and higher levels concatenate it.
  This experiment excludes faults inside the recovery gates.
- Both **Grid** modes use Compilation A and ideal intercell classical
  broadcasts. **Grid 1D** defaults to fast wires within each gadget.
  Use `--local-relays` to route those bits along the line. See
  [the Python example](fast.md) for logical Compilation B.

The [quantum engine](../php/state.py) handles non-Clifford circuits directly.
Arbitrary circuits can still require exponential work. `--max-terms`
limits a single materialized factor to 262,144 terms by default. It stops
with an error instead of dropping amplitudes. See the
[scaling examples](simulation.md#scaling) before running large jobs.
