# Following a compiled gadget

Open **Encoded device → Full circuit · 1D** or append `#device1d` to
the exported HTML file's URL. Every active register at the selected
ring tick appears once. Registers that interact share a ribbon. This
includes both sides of the controlled-S across stations 9 and 10,
even on the first and last ticks when one side uses an edge block.
Click a wire and choose **Sites** to inspect the selected group. The
older `#ribbon` link opens this same view.

Changing **Classical links** rebuilds the ribbons at the same tick.
**Fit all** scales either layout to fill the plot. Compare the two bars
above it for the length of the longest group at this tick. Open
**Layout and replay checks** for both lengths of the selected group.
The [§6 grid](grid-1d.md) uses the same controls to follow a Bell pair
from preparation through measurement to a delayed correction.

![Routed memory, switches, controlled-S, T, H and meter at tick 43](device-1d.png)

Read from left to right. Each row starts at local station zero. Short
rows end when they return their output. No extra idle links are inserted
to equalize the lengths. At this scale the lines summarize bundles of
wires. Click a row or a fault, then choose **Sites** for individual
qubits, measured bits and repair pulses. **Register** selects another
path from the same ring station. Selecting a data wire also offers a
link to its destination at the next ring tick.

**Play** keeps the same station and lane in view, including at **Stage**
and **Sites** scale. Pan or zoom while playing to change the area you
are watching. As the ring fills and drains, idle groups keep their place
in the drawing. Only live groups count toward the displayed operations
and SWAPs.

## Follow one instruction

Read the dashed columns on the left from top to bottom. Each dot is a
delay in a classical shift register. At tick `t`, delay `d` shows the
received bit for issue `t − d`. Teal means 1 and gray means 0. A pale
empty dot has no input yet. Each horizontal branch reaches the first
flag of a switch. The station ruler counts local operations within a
tick. Advancing one delay takes a whole ring tick.

![CS from issue 48 at the first entrance switch at tick 56](instruction-wires.png)

In the interference example, use **Trace CS broadcast · t 56**, then
**Fit all**. Click the teal dot at **a in**. The inspector shows the
history of this one issue, including any changes in transit. Jump
between **Issue** (48), **a in** (56), **b in** (57), **a out** (60)
and **b out** (61). The second entrance takes its bit one tick later
so it can steer q1. The operands meet at tick 58. **Classical logic**
shows how the protected inputs produce those bits.

## Follow a broadcast

Export with `python3 -m php view --broadcast --seed 7` or run the
interference example with **Fast wires**, level one and seed 7.
The same ring program still issues 96 symbols. What changes is the
length of the physical ribbon inside each visit.

1. In **Full circuit · 1D**, choose **Trace CS broadcast · t 56**.
   At tick 48 the program issued a controlled phase. Eight ticks later
   its control bit reaches the entrance switch. At local station 1,136
   the bit on CS.a0 f0 reaches all six other flags in the block.
   Dashed teal means one, dashed gray means zero.

   ![A single classical one arrives at the six other flags in the CS switch](broadcast.png)

2. Click **Follow CS.a0 f6** and **Next use of f6**. The interleaving
   network brings the two d6 qubits together. The bit now enables the
   CNOT from q0 d6 to CS.a0 d6. Two more controlled CNOTs complete the
   exchange. Click either qubit to track its subsequent interactions.

   ![The control flag and two physical data qubits at the first CNOT](controlled-cx.png)

3. Choose **Next broadcast** to inspect the other arm of the switch.
   Its bit is zero in this shot. The same routing network runs, and the
   three conditional CNOTs are disabled. The two switch arms and their
   recovery circuits occupy 5,128 stations together, down from 13,910.
4. **Next fast wire** also finds individual classical dependencies.
   In memory, follow a measurement into the Hamming checks, then follow
   the accumulator to its conditional Pauli. Each batch of Boolean gates
   still takes one station. At higher levels a single wire can send a
   correction bit to all the leaves of its child block.

This combines the [classical feedback option in §2.5](https://arxiv.org/pdf/2611.23919#page=29)
with the fast-wire assumption of [§2.4](https://arxiv.org/pdf/2611.23919#page=24).
Only classical bits can take shortcuts. The 1D quantum interactions,
including the interleaving networks and encoder CNOTs, remain local.
The demo reserves the five rails and models a fixed broadcast path with
ideal transmission. It does not solve physical wire placement or fanout
loading. Splitting the tape into cells is a separate [§6 experiment](fast.md).

## Follow a SWAP fault

Export with `python3 -m php view --seed 7` for **Local relays**. Choose
**Full circuit · 1D**, then select q5 at tick 43 in **Ring faults**.
The view centers on the failed SWAP. **Next SWAP fault** skips unrelated
gate faults.

![The buffer SWAP changes a3 from a clean frame to Y at station 2500](swap-fault.png)

1. The highlighted ancilla a3 belongs to memory register q5 at ring
   station 6. The address `q5:swap.2500.1.a:3:Y` denotes a Y at the
   handoff to the buffer at local station 2,500. Its physical lane is
   11. Step back one layer to see the clean input, then forward to see
   the Y follow the same qubit through the diagonal transport.
2. **Next use of a3** skips the remaining routing to the encoder output.
   Press it again for the CNOT at 2,656. The amber highlight splits.
   The X component propagates to d3. The Z component on a3 flips the
   X measurement at 2,658 to 1. A copy reaches the parity accumulator
   at 2,863. To inspect this branch, keep pressing **Next use of a3**.
3. Back at the CNOT, choose **Follow q5 d3**. The measured word is
   `0x5a`, with syndrome `100`. A Z repair on d3 combines with the
   propagated X, leaving Y. Choose **Follow q5 d3 to S7** to follow
   that state into tick 44. Both checks now report `100`. The X
   repair leaves Z, and the Z repair restores a clean frame. The
   highlight ends there. Advance another tick to see it gone.

The [highlight](../php/web/fault_delta.js) compares the recorded shot
with a replay that removes just the selected fault and holds the sampled
measurement branches fixed. Solid amber follows changed qubit frames.
Dashed amber follows changed bits until their last use. An ordinary
wire click switches back to tracking one wire. Use the inspector's
**Follow** buttons to change operands while retaining all branches.

## Follow a gate fault

![Seed 7 at tick 22, from a sampled ancilla fault to a classical readout](ribbon.gif)

In the same shot at tick 22, an ordinary gate fault lands on the
Z extraction ancilla of q12. Select that entry in **Ring faults**.

1. **Sites** centers the fault at station 2654 of this compiled gadget.
   The Y on a0 is pink. The top wire d0 carries clean data.
2. Press **Shift + →** twice. The first SWAP hands a0 to a buffer in
   lane 2. The second carries it diagonally into lane 1. The flag that
   occupied lane 1 moves to lane 2 on a different SWAP.
3. **Next use of a0** locates the CNOT at station 2656. The control's
   X component propagates to d0. The inspector now offers **Follow q12 d0**.
   You can follow either wire. Staying with a0 and pressing **Next use**
   again takes you to measurement at station 2658. The ancilla becomes
   a classical 1. Its next use copies it into a parity accumulator.
4. Continue following the bit through the checks, or select a stage in
   the menu. **Next gate** jumps over routing to the next local operation.
   **Crossing** jumps to the next incoming exchange. It follows the
   current wire if involved and otherwise selects one of the two paths.
   **Fault here** cycles through the sampled faults in this gadget.
5. **Fit all** shows all visits at this tick. **Stage** shows the current group
   of operations. Type a station number to jump directly to its gate
   layer. Click any wire to track it. The left margin gives
   physical lane numbers and the wire names at the cursor. Later layers
   are faint until the cursor reaches them. Clear **Fade later layers**
   to see the full recorded trajectory at once.
6. **Play** advances one ring tick at a time at a fixed cadence. Pause
   and use **Shift + ←** and **Shift + →** to move by one physical
   layer. At tick 58 choose slot q1 and register CS.b1 to see the two
   arms of a controlled-S, including the interleaving of whole blocks.
   Tick 56 on q0 shows the two entry switches.

## What the three layers do

[Construction 4.3 and Figure 7](https://arxiv.org/pdf/2611.23919#page=40)
use position along the ribbon to represent time in the 1D gadget. One
application of the same three-layer circuit acts at every station. To read
the display, follow one moving slot to the right.

| Clock layer | Operation |
| --- | --- |
| 0 | Local gates act on even row 2s of station s. A routing station can be idle here. |
| 1 | Each even-row site swaps with its buffer on odd row 2s + 1. This also vacates the next station's gate sites. |
| 2 | Each buffer swaps with a gate site at the next station. Straight links preserve the lane. Two diagonal links exchange adjacent lanes. |

A data path can cross a path carrying a basis bit. In this model a site
can carry either kind of state. Squares and dashed paths mark classical
data. Teal means 1, slate means 0. Circles and solid paths indicate
quantum data. Orange, purple and pink on these paths show X, Z and Y
relative to the ideal quantum trajectory. A blue wire can be entangled
even with a clear Pauli frame. The highlighted path tracks a wire
through permutations. A gate can send information to additional outputs,
so the inspector lets you change which operand to follow.

## What suppresses correlations?

![One XX failure on a direct SWAP versus a diagonal transport SWAP](exchange.png)

Consider a single faulty two-qubit operation that leaves X on both
outputs. A direct SWAP of A and B damages both states in the advancing
slot. In the crossed implementation, A swaps with a returning state v
and B swaps with u. A fault on the first diagonal puts the two Xs on
A and v. B never touched that operation.

Run `node tests/exchange.cjs` to compare the [two local circuits](../tests/exchange.cjs).
The test tries all 16 ordered output Pauli pairs on the direct gate and
on each diagonal. It checks the four state labels and their errors after
each layer, including the clean case `II`.

The prior knowledge fixes which physical links fire at each station,
so every clock period uses the same wiring. The protection against this
particular two-data error follows from the disjoint gate supports.
Preprogramming a direct SWAP would still expose A and B to one fault.
A later CNOT can still spread an error. Two bad diagonals can damage
both advancing lanes. The argument also assumes the two diagonal
operations have distinct fault locations.
A shared physical failure mechanism can violate that assumption.
See [Figure 7](https://arxiv.org/pdf/2611.23919#page=41) and
[Proposition 4.4](https://arxiv.org/pdf/2611.23919#page=45).

## The implementation

[The compiler](../php/web/compiled.js) expands one interacting set of
registers at a time. It reads the incoming Pauli frames, switch taps,
raw outcomes and fault addresses of the selected shot. It calculates
the new frames, syndrome, decoder outputs and feedback locally and
checks the resulting masks against the shot. The two CS arms use
different source ticks. At a switch it includes the memory and every
participating auxiliary register, even if a control is off.

I used five lanes per physical leaf, in a fixed order.

| Label | Role |
| --- | --- |
| d | Data |
| f | Relay for a control or correction bit |
| a | Syndrome or magic ancilla, then readout |
| s | Decoder scratch |
| r | Accumulated repair bit |

With n = 7^L leaves, each register occupies 5n lanes. This particular
layout serializes many operations for clarity. A remote quantum operation moves
one operand next to the other, applies the gate and restores the lane
ordering. Disjoint groups at the same level run together. For transversal
gates a triangular shuffle interleaves two complete registers, then its
inverse separates them. A local control bit beside each pair enables
the three CNOTs of a controlled exchange. Switching the pulse leaves
the physical permutation unchanged.

The [decoder](../php/s4_3_steane.py) uses three XOR chains, two literal
ANDs per candidate, seven correction XORs and six parity XORs per node.
The compiler routes all 36 outputs, temporary copies and local return
pulses. It recovers the effective flip by comparing the old and
corrected bits, including any fault in the correction XOR. Each higher
level sends its decision to the affected descendants, one cell per
step with local relays or in one broadcast with fast wires.
Their contributions accumulate into r by XOR before the repair.

[The line representation](../php/web/line.js) stores each batch and
the values that changed on each wire. It derives the permutation at
the requested station without allocating the entire plane. This matters
even for one memory visit. At level 1 local relays use 35 lanes, 4,176
stations and 292,320 physical sites, including buffer rows. Fast wires
use the same 35 lanes, 1,284 stations and 89,880 sites. A visit with
W lanes and D stations reserves 2WD sites. The open segment uses
2W(D − 1) transport SWAPs between its input and output. Each lane
exchange uses two of the second-layer SWAPs in a crossed configuration.
The exchange count is already included in transport. Local operation
counts include copies, resets and encoder output identities.

## How transport noise is sampled

Each SWAP carrying a live qubit has probability **SWAP p** of adding a
uniform X, Y or Z to its advancing output. This is a marginal probability
on the output that continues to compute. A two-output Pauli can also
affect the returning state, which never interacts with the computation
again. The [crossed transport tests](../tests/test_crossed_transport.py)
check both outputs.

The transport count in the drawing covers the whole five-rail layout,
including spare rails and classical wires. The count by the simulation
form covers just the trials that can damage a live qubit. Both straight
and crossed links count, including waits during classical decoding and
other registers' work in the same group. With local relays a memory visit
at level 1 uses 292,250 transport SWAPs, of which 74,410 carry live data
or ancillas. With fast wires 33,922 of the 89,810 transfers carry qubits.
Measurement ends a qubit's lifetime. Classical relays, copies and empty
rails have no SWAP error in this model. Measurement and Boolean gate
errors use **Decoder p**.

For the default interference circuit the gallery sets the probability
before sampling, using approximately twelve divided by the trial count.

| Steane levels | Local transfers | Local SWAP p | Fast transfers | Fast SWAP p |
| ---: | ---: | ---: | ---: | ---: |
| 0 | 84,574 | 1.4e-4 | 84,574 | 1.4e-4 |
| 1 | 301,283,752 | 4e-8 | 131,949,748 | 9.1e-8 |
| 2 | 17,272,387,202 | 6.9e-10 | 7,104,599,670 | 1.7e-9 |
| 3 | 867,565,018,068 | 1.4e-11 | 351,210,273,008 | 3.4e-11 |
| 4 | 42,684,773,833,366 | 2.8e-13 | 17,221,177,787,002 | 7e-13 |

The [timing compiler](../php/s4_4_transport.py) stores live intervals
and gate times per kind of ribbon. For each ring tick the
[sampler](../php/s5_3_transport.py) assigns registers to groups and uses
geometric skips through their independent trials. At any layer the
physical lanes are a permutation of the wire addresses, so each sampled
wire identifies one actual transport output. Work scales with the
number of groups and hits. Very high rates can still be expensive.

Between two operations on a wire, a Pauli travels with its qubit.
For simulation the sampler can apply it at the preceding gate on
that wire, or at the first incoming move for an already live qubit
waiting for another block's preparation. The gate simulator then
propagates it through **all** subsequent interactions. A fault inside
an encoder uses only the remaining encoder gates. The browser uses
the saved transfer address to restore the precise change of frame
between the two operations. Multiple errors can cancel on the same
wire while remaining individually visible.

## Scope and checks

This is a concrete compilation of the simulator's Steane gadget with
local classical feedback, an option discussed in
[§2.5](https://arxiv.org/pdf/2611.23919#page=29). The paper's main
construction uses coherent feedback. The input control bits enter from
the protected interface. Measurements use the shot's sampled branch.
Fresh basis and magic inputs, local overwrites and conditional operations
are primitives here. The displayed width and depth are implementation
choices. This does not perform whole-chip placement, balance all pipeline
latencies or establish a threshold for the gadget.

The [timing tests](../tests/test_transport_timing.py) compare the
Python and JavaScript schedules for all fourteen group types, both
wiring choices and levels zero through four. The [system tests](../tests/test_system_transport.py)
check the counts, injection branches, readout and repair across ticks.

[Physical replay tests](../tests/compiled.cjs) explicitly move the
occupants of adjacent sites, execute the gates and check the result
for representative level 0–2 visits. At levels 3–4 they sample each
batch's first, middle and last columns. [Bell-pair tests](../tests/test_crossed_transport.py)
track all four states through the quantum tile implementation and check
every two-output Pauli product on each candidate faulty gate.
