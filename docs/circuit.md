# Reading the physical circuit

[Construction 5.5](https://arxiv.org/pdf/2611.23919#page=52) fixes the
hardware. Each new instruction advances the registers through it.
In **Encoded device**, **Full circuit**, **Full circuit · 1D** and
**Classical logic** share one ring simulation. **Full circuit · 1D +
teleportation** opens the [§6 grid](grid-1d.md) with its own schedule and
settings. **Run simulation** executes a fresh shot in the
[browser worker](runtime.md).

Above the drawing, the miniature ring shows where each slot is now.
The logical circuit shows the source instructions. Select a gate to
jump to its execution. **Issue** names the command entering the device,
**Taps** shows the delayed controls at the switches, and **On data**
shows the operations reaching payloads at this tick. All three can differ
while several instructions are in flight.

![All stations and their physical wires at tick 58](circuit.png)

## Follow one register

1. In **Full circuit**, set **Seed** to 7 and choose level 1 with the
   default probabilities and **Local relays**. Start the simulation,
   select q12 at tick 22 in **Ring faults**, then click **Gate** to
   see the faulty encoder output.
2. **Block** backs out to show
   the neighboring wires. **Fit all** returns to the full device.
   Scroll over a point to zoom there, drag the diagram to pan, or click
   a row label to select that register. Hover over a gate for its name,
   addresses and classical output. Click a gate in either recovery
   to inspect its stage. For the exact routed path, select the fault
   and switch to **Full circuit · 1D**. **Sites** shows the individual
   qubits. **Next use of a0** jumps to the CNOT that spreads the error.
3. Return to **Full circuit** and select the logical CS at tick 58.
   The first column gives the station, the path and the
   slot. The two active controlled-S operands are q0 at station 10 on
   CS.a and q1 at station 9 on CS.b. The advancing arm has skipped a
   delay. Trace their two T injections, the first joint CNOT, T† on
   the parity and the second joint CNOT. Unused operation paths also
   execute. Their ancilla outcomes can differ from those of the payload.
4. Click q0 in the miniature ring and move one tick forward. The
   purple register advances. The shift at
   the right edge connects each outgoing lane to the indicated row's
   input at the next tick. The last memory station returns to station 0.
   Auxiliary paths terminate at their exit switches.

The horizontal axis orders operations within one station visit. Column
widths are for reading the circuit, and do not set the duration of a
hardware gate. Each tick shows the **whole recorded visit**, including
later outcomes. The 1D drawing separates gates, buffer SWAPs and the
next station's incoming SWAPs into three physical layers. Use
**Shift + ← / →** to step through these layers while holding the tick fixed.
Unoccupied stations during startup and drain have no measured bit values.

## Follow the wires

![Tick 22 at gate scale. The fault on q12's lane 0 precedes the CNOT. X readouts feed the dashed decoder wires.](gate.png)

Solid rails carry physical qubits. A filled dot controls a CNOT on a
circled plus. Orange dots mark sampled faults.
Dashed rails carry classical values. Teal means 1 and slate means
0. A crossing by itself is not a gate. At gate scale, round + and &
symbols denote XOR and AND. Small digits give the actual Boolean
outputs. The readout below the canvas identifies the probed operation.
The **Taps** columns on the left contain the travelling one-hot control
lines, including copies at successive delays. For a switch with delay d
at tick t, the source instruction is at t − d. The second CS arm
consumes its copy one step later.

Selecting a fault highlights the affected wires in amber. The highlight
follows changed values through gates, measurements and the decoder, then
stops separately on each branch. For the q12 example, one branch enters
d0 at a CNOT while the other becomes a measurement bit. A residual reaches
tick 23 and disappears there. Click **Clear trace** or select an ordinary
wire to leave the comparison. See the [two passes](physical.md) and the
[compiled walkthrough](ribbon.md#follow-a-gate-fault).

The two extraction regions draw all physical ancilla preparations,
transversal pairs, measurements and corrections. The diagram uses the
recorded paths including idle blocks, the meter and the two exceptional
CS stream edges. The decoder reconstructs noisy intermediate values
from the measured word and its logic mask. At L levels there are 7^L
data qubits per register and (7^L − 1) / 6 seven-input nodes per
decoding tree. Each node has 36 Boolean outputs. A child correction
feeds back to its own descendant leaves, where the different levels
combine by XOR. Read [the Steane circuit notes](steane.md) for the
gate order.

At full occupancy the interference program has 28 simultaneous block
recoveries. At L4 that gives 67,228 data lanes and 22,400 recovery
decoder nodes per tick. When many lanes share a pixel, the canvas
shows occupied bands and the outermost operations. Zooming expands
the inner groups and actual wire values. The viewer reconstructs the
visible regions from compact masks and the encoder template.

## Inspect the protected interface

**Classical logic** shows the metronome, command, optional native T
and readout banks at the current issue time. Step the main clock to
follow changing bit values. The final drain holds the last input column.
Hover or click to see the gate and its source ticks. For example, the
metronome at time t needs samples at t, t+16, …, t+240. The host marks
one position per 16-tick word on a separate wire. Nine or more marks
at the same offset in 16 successive words select that offset as a word
boundary. A tie gives zero. The resulting bit gates the decoder window.
The physical clock still advances on every tick. A delay can
send a bit from a previous window to a different column. The previous
layer's bit at that source time determines the wire color.

The overview displays each protected Boolean output, including the
internal sorting layers. An orange marker here means protection changed
the result of the operation. Select a gate and choose **Open bit decoder**
to expand the protection into physical lanes. The travelling controls
have the same protection. In **Full circuit**, click a D in the Taps
column to open its decoder at the corresponding source tick.

**Next bit fault** visits the recorded flips in processing order, including
ones that do not affect the output. For seed 7 at level 1, the first
example is a flip on lane 5 of clock.window[2] at source tick 84.
The upper, middle and lower checks give 0, 1 and 1. Together they select
lane 5 (binary 110 minus one). The corrected parity is 0.

![A clock bit flips on lane 5 and is repaired by the seven-bit decoder](bit-decoder.png)

The [interface circuit](encoded_interfaces.md) simulates errors relative
to the encoded basis bit using packed planes. The drawing uses the
all-zero or all-one representative of that bit. Any representative of
the same Steane coset gives the same syndrome and decoded parity. The
intermediate XOR values are for the displayed representative. The
orange markers in this expanded view show net lane or decoder flips.

## Test locality

**Full circuit · 1D** uses the actual station count of each compiled
group. The left margin identifies the ring station and register.
The top axis gives the local station in the ribbon. One controlled-S
row group spans registers at two ring stations. Click **Sites** to
read individual lanes and follow their changes at each layer. An
orange marker identifies the physical location of a fault. In the
compact **Full circuit**, the same SWAP error appears at an equivalent
gate output on its wire. See [the example](ribbon.md#follow-a-swap-fault).

Each group includes the local gates and the two transport layers of
Figure 7. The compiler includes the partner registers
for switches and controlled-S, syndrome computation, local fanout and
repairs. See [the ribbon guide](ribbon.md) for the three-layer clock and
the experiment comparing direct and crossed SWAPs.

Run `node tests/routing.cjs` to check the [Steane encoder on a line](../tests/routing.cjs)
at levels 0 through 4. This test replaces each nonadjacent
encoding CNOT with a route on a line. The control moves next to its
target using SWAPs, then returns to its original position. Disjoint
groups act in parallel.

| Level | Physical lanes | H and CNOT | Additional SWAPs | Depth on the line |
| --- | ---: | ---: | ---: | ---: |
| 1 | 7 | 21 | 80 | 101 |
| 2 | 49 | 168 | 1,336 | 898 |
| 3 | 343 | 1,197 | 15,000 | 6,567 |
| 4 | 2,401 | 8,400 | 144,752 | 46,340 |

This is one explicit routing, with no claim of optimality. Comparing
every single-lane X and Z generator with the original encoder checks
the ideal Pauli map. The ring's SWAP count comes from the five-rail
compiled ribbons. The [separate planar experiment](planar.md) samples
faults on an actual nearest-neighbor extraction circuit and local decoder.

## What the drawing represents

The circuit is an expansion of the executable model. It preserves
the paper's distinction between a circuit and its conversion into a
two-dimensional periodic array in [§4.4](https://arxiv.org/pdf/2611.23919#page=39).
It does not perform physical placement and routing of the whole processor
or instantiate a threshold-proven version of Ingredient 4.2. The
travelling outputs of the transport SWAPs are shown, and unused
counterpropagating outputs are contracted. The full drawing uses the
classical decoding option discussed in §2.5.

| Code | Responsibility |
| --- | --- |
| [System](../php/s5_3_system.py) | Record all active registers, control taps and protected outputs with `full=True`. |
| [Circuit](../php/web/fabric.js) | Place the hardware rows, registers, inter-tick ports and physical fault locations. |
| [Gadgets](../php/web/wires.js) | Expand nested encoder gates, switches, injections, decoder gates and repairs. |
| [Interfaces](../php/web/control.js) | Reconstruct dependencies, including lookahead and delays in the protected circuit. |
| [Bit protection](../php/web/protection.js) | Unpack one basis bit's physical flips and rebuild its decoder. |
| [Encoder test](../tests/routing.cjs) | Compare a nearest-neighbor routing with the original Steane encoder. |
| [Ribbon](../php/web/compiled.js) | Compile the entire interacting gadget and replay its recorded faults. |
| [Full 1D circuit](../php/web/array.js) | Place all interacting groups at a common origin and expand the visible wires on demand. |
| [Program](../php/web/program.js) | Connect source instructions, issued commands, taps and payload actions. |
| [Fault replay](../php/web/fault_delta.js) | Compare the recorded visit with a replay omitting one sampled fault. |
| [Fault propagation](../php/web/fault_trail.js) | Carry frame differences between visits and project them onto both drawings. |
| [Canvas](../php/web/atlas.js) | Select a register or operation, pan, zoom and follow a trajectory. |
