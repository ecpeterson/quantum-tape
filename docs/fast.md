# Following a qubit through the fast processor

[§2.4 and Figure 5](https://arxiv.org/pdf/2611.23919#page=23) introduce a
grid of short memory tapes. [§6 and Figures 13–14](https://arxiv.org/pdf/2611.23919#page=59)
combine the two legs of the route into one teleportation protocol.
[`s6_fast.py`](../php/s6_fast.py) runs that combined design at the logical
side of the classical–quantum transducers. A cell can send a qubit to the
primary and receive another qubit in the same tick. All operation tiles
live at the primary.

## Compare layouts in the browser

Open **Full circuit · 1D + teleportation** or append `#grid` to the exported HTML URL.
For the following examples, use `python3 -m php view --broadcast --seed 7`.

### Same program, same 16 memory slots

Choose **Compare layouts** or open the page with `#compare`. Both devices
execute [Remote interference](../examples/remote-interference.phpq).
It has the same gates as [Interference](../examples/interference.phpq)
with the second operand moved from q1 to q5 on **both** machines.
The two H gates prepare q0 and q5, T acts on q0, CS couples them, and
two more H gates convert relative phases into observable probabilities.
The other fourteen qubits start in |1⟩ and should return there.

| Cost in the two recordings | §5 tape | §6 grid |
| --- | ---: | ---: |
| Initialization | 16 | 78 |
| Program after initialization | 1,616 | 128 |
| Final drain | 15 | 0 |
| **Total logical ticks** | **1,647** | **206** |
| Logical SWAPs inserted for routing | 8 | 0 |
| Physical SWAPs carrying a live qubit | 2,239,900,852 | 30,489,858 |

Click the **§5 Tape** row to inspect the requested CS. The strip below
the score follows q5 from slot 5 to slot 1 and back. Each neighboring
SWAP takes twelve 16-tick laps. Eight SWAPs plus the gate's own lap
occupy **1,552 issue ticks**. The host issues CS at t 816 and the
operands meet at t 826. Select a SWAP to inspect its first pulse.

Click **See the transfer**. On the 2 × 2 grid, q5 occupies slot 1 of
cell (1,0). Exchanging it with slot 1 of the primary puts it right beside
q0 in slot 0. q1 travels the other way and comes back when the exchange
reverses. **Fetch** takes ticks 116–125, with Bell measurements at 121
and corrections at 125. Two ticks of alignment and a four-tick turn
put the CS at 128. **Return** takes ticks 132–141. That is **26 ticks**
including the transfer in both directions. The layout tabs also let you
switch between the two recordings at the corresponding source gate.

The benefit depends on the placement. The grid uses additional Bell
ancillas, short local tapes and fast classical links. Each device counts
its own logical ticks, which may have different durations. The physical
SWAP counts include transport inside the protective circuits. Each
counted SWAP exposes an advancing qubit to transport noise. The two recordings
use one Steane level, fast wires and identical per-location probabilities
for gates (2 × 10⁻⁶), decoders (2 × 10⁻⁸), SWAPs (10⁻⁸) and external
wires (10⁻³). The ideal probabilities for 00, 01, 10, 11 in q0, q5
order are ⅛, ⅜, ⅛, ⅜ on both layouts. Individual readouts can differ.

### How much does placement matter?

Choose either 36-qubit example in **Circuit**. All exports include both.

| Circuit | §5 tape | §6 grid |
| --- | ---: | ---: |
| [Distant pair · q0 and q35](../examples/broadcast.phpq) | 29,556 | 516 |
| [Remote pair · q34 and q35](../examples/remote.phpq) | 180 | 396 |
| Setup included in each row | 36 | 228 |

Both programs contain two H gates, a CS, another H and two measurements.
On the long tape, q34 and q35 already sit next to each other. Moving
q35 next to q0 costs many rotations. In a 3 × 3 array with four slots
per cell, q0 lives in the primary and q34 and q35 share the opposite
corner. The compiler can fetch their states by teleportation. It pays
to initialize the array and to fetch and restore remote operands even
when they started together.

The table compares **logical ticks** on each device's own clock.
[`tape_timing`](../php/s6_demo.py) counts the §5 reset lap and every
issued symbol including idles, excluding the final pipeline drain.
The §6 counter includes setup, serial addresses, slot alignment, Bell
measurements, wait for feedback, local gates and return transfers.
The counts imply no particular wall-clock ratio. The [physical grid](grid-1d.md)
advances one tick at a time, including memory recoveries between
exchanges. Expand **Program and timing** for the schedule comparison.

### Why does one CS take 220 ticks?

In **Distant pair**, select `CS q0 q35` on the logical circuit. The
requested controlled-S acts **once, at tick 370**. The compiler spends
most of the instruction moving q0 along the primary tape. The browser
uses [Compilation A](https://arxiv.org/pdf/2611.23919#page=65), which
fetches the operands of each instruction and puts them back afterward.
The preceding H on q35 already returned that state to its home cell.
The strip below the logical circuit shows each move and its duration.
Select a move to jump to its start, or **Apply CS** to jump straight
to the pulse. The miniature shows which logical qubits the compiler
intends to occupy the primary slots. During a SWAP it shows the
assignment before the first pulse. The physical circuit below replays
the actual received controls and noise.

The primary cell starts with q0 in slot 0. The exchange brings q35 to
slot 3. Although the slots circulate, [this compiler](../php/s6_6_compilation.py)
uses pairs 0–1, 1–2 and 2–3 for local two-qubit gates. It doesn't use a
3–0 shortcut across the rotation boundary.

| Ticks, inclusive | Cost | Where the states go |
| --- | ---: | --- |
| 260–271 | 12 | Load the address, exchange slot 3 with cell (2,2) at 267, correct both ends at 271. |
| 272–319 | 48 | Swap primary slots 0 and 1. q0 is now in 1. |
| 320–367 | 48 | Swap slots 1 and 2. q0 is now in 2, beside q35 in 3. |
| 368–371 | 4 | Slot 2 reaches the gate at **370**. Physical registers `q2` and `q3` carry the logical states q0 and q35. |
| 372–419 | 48 | Swap slots 1 and 2 back. |
| 420–467 | 48 | Swap slots 0 and 1 back. |
| 468–479 | 12 | Load the address again, exchange at 475, correct at 479. Every state is home. |

Why 48 ticks per swap? A [logical SWAP](../php/s5_2_operations.py)
uses three CNOTs. Each CNOT uses H on the target, two CS gates
($\mathrm{CS}^2=\mathrm{CZ}$), then H on the target again.
[The scheduler](../php/s6_fast.py) reserves a full four-tick rotation
for each of those twelve pulses. This explains the other **24 CS and
24 H** gates in the trace. All four swaps together cost 192 ticks.
Changing **Classical links** changes each local circuit's station count
while leaving this schedule intact.

For comparison, **Remote pair** fetches q34 and q35 from the same
cell in slots 2 and 3. They arrive adjacent. Its CS instruction takes
**28 ticks** (284–311), with just one CS pulse at 298.

### What changes when an exchange starts?

Compare ticks **266, 267, 268 and 271**. **Fixed layout** keeps the
cell rows and station scale in place. **All** fits just the active
groups to the canvas at each tick. Each group numbers
its own stations from the left. At 266 all nine cells run memory
recovery. At 267 the two endpoints exchange the contents of slot 3.
This activates 25 groups in total.

* **Toward the primary**, q35 takes the path
  (2,2) → (1,2) → (0,2) → (0,1) → (0,0). B1–B4 prepare one Bell pair
  per edge. M1 measures q35 with the first half of B1. M2 measures the
  other half of B1 with the first half of B2, and M3 and M4 continue
  the chain. The unmeasured half of B4 holds q35 up to a Pauli correction.
* **Toward the remote cell**, B5–B8 and M5–M8 do the same in reverse,
  using independent pairs to send the old contents of primary slot 3
  back to (2,2). The measurements consume both original inputs. Each
  intermediate cell keeps its own stored data.
* **Memory** accounts for the remaining nine groups. R1 and R2 store
  the two surviving halves. The seven other cells run ordinary recovery.

The four hops in each direction share one grid tick. At 268 the
tapes present slot 0 and the Bell groups go idle. The muted diagram
keeps the reports visible until slot 3 comes around again at 271.
Each receiver holds two classical parity bits during this wait.

![The incoming chain at tick 267. Blue arcs join Bell pairs and green arcs join the qubits measured together.](inward-chain.png)

In the seed-7 recording, M1–M4 give ZZ bits `1110` and XX bits `0110`.
The odd ZZ parity enables X at the primary. The even XX parity leaves
Z off. The reverse chain gives `1110` and `0100`, enabling both X and Z
at the remote end. These corrections account for the random Bell
outcomes even on a fault-free device. The Steane recovery inside each
group separately handles physical errors.

### Trace a correction

1. Select **Distant pair**. The first exchange after initialization
   fetches slot 3 from (2,2) for H on q35. **← Address · t 232** shows
   how the serial bits `1010` select that cell. Follow the latch and
   exchange links to return to tick 239.
2. Select a Bell report. **Follow bit →** steps through its physical
   measurement, the shared classical wire, XOR gates and return path.
   Two incoming ones cancel at an XOR. ZZ reports control X pulses and
   XX reports control Z pulses.
3. Continue to tick 243. Slot 3 has returned to the receiving station.
   The tap copies the bit to the local correction gates. For an example
   with a changed correction, follow [the faulty SWAP at tick 511](grid-1d.md#a-faulty-swap-changes-a-correction).

**Run grid** recompiles the current program or the selected **Ring
program** with Compilation A. That option imports the instructions alone.
Choose **0 · Bare** or one to four Steane levels. All use ideal row
and column broadcast wires. If all input
qubits fit on the primary tape, the program needs no exchanges. Vary
**Array** and **Slots per cell** to see how placement changes the cost.
Blank slots choose the smallest tape that fits both the data and a serial
address. With ideal controls a fresh seed changes Bell reports without
changing the schedule.

## Watch a single exchange

Run from the repository root in Python. In the Python API the register
starts in the all-zero state. `RESET` prepares a one. `M` returns the
measured Z bit and prepares a one. The command-line program first calls
`p.initialize(n)` to reset the user's registers, grouped by cell.

```python
from php.s6_fast import FastProcessor

p = FastProcessor(side=3, slots=4, seed=7)
q = p.index(2, 1, 3)
p.apply("H", q)
p.apply("T", q)
before = p.state.bloch(q)

p.exchange(2, 1, [3])
address, exchange, fixup = p.trace[-3:]
print(address["bits"], address["columns"], address["rows"])
print(exchange["to_primary"], fixup["primary_fix"])
assert fixup["tick"] == exchange["tick"] + p.slots
assert p.state.bloch(3) == before
```

The address is `1001`. With `L = side` and `R = slots`, register
`(x, y, s)` has index `(y * L + x) * R + s`. Address `(0, 0)` selects the
primary at bottom left. The tape supplies `s = tick % R`, so the address
wires only carry the cell coordinates.

1. **§6.3, `AddressPort`.** A metronome latches one binary address every
   `2 * ceil(log2 L)` ticks, with at least one bit per coordinate. The
   column and row comparators produce `1110` and `1100` for this example.
   The final zero lets even the last cell see the `10` end marker.
   An access-enable bit selects the desired subset of slots. The simulator
   skips retransmissions of the same word while the address is held.
2. **§§6.2 and 6.4, `route`.** Two neighboring column bits and two neighboring
   row bits identify a relay, corner or endpoint. The outward path is
   `(0,0) → (0,1) → (1,1) → (2,1)`. The two directions consume independent
   Bell pairs along each link. The middle cells keep their own data.
3. **§§6.1–3, `teleport` and `correction`.** For each direction, every
   source and relay reports one pair of measurement bits. Horizontal
   reports use the column wires to the north edge. Vertical reports,
   including those at the corner, use the row wires to the east. Multiple
   writes to one wire use OR. Each edge computes a balanced XOR tree and
   the two results combine by XOR.
4. **§6.5, `Memory._access`.** The two destinations carry a pending correction
   flag until the slots return one full turn later. The primary and the
   remote cell each use the parity of the chain ending there. An
   `exchange` event records the uncorrected transfer and a `fixup` event
   records when the correction acts. `snapshot()` exports all events as
   JSON-compatible data. With `trace=False` old events are discarded.

For the northbound endpoint on the west column, the receiving half is
on the link to the **south**, from which the state arrives. This resolves
an apparent inconsistency in the subscript of §6.4 rule 4. At the primary
we use the complementary endpoint of the active chain. Pure horizontal
and vertical paths need no corner measurement.

## Why no Bell-pair register is needed

Write `xx` and `zz` for the bits indicating negative eigenvalues of XX
and ZZ. For a payload and a fresh Bell link, contracting one Bell
measurement gives the linear map

```text
(⟨Bell(xx, zz)| ⊗ I) (|ψ⟩ ⊗ |Φ+⟩) = ½ X^zz Z^xx |ψ⟩.
```

This holds with an identity on any entangled reference. Every outcome has
probability 1/4. By repeating the identity along a chain we can sample all
reports independently and compose the Pauli operators up to global phase.
`State.swap` relabels the two payloads. Then `teleport` actually changes
each payload by its sampled Pauli. The independent wire and parity
calculation later supplies the two corrections in `[fx, fz]` order. A bad
classical bit can therefore change the output. The
[tests](../tests/test_fast.py) check this and compare the uncorrected
channel with explicit Bell preparations and measurements, including
all two-qubit Pauli correlations with a reference.

## §6.6.1 programming

[`s6_6_compilation.py`](../php/s6_6_compilation.py) implements both schedules.
Primary gates use the same adjacent-gate expansion as §5.2. The fixed
one-valued partner of CS for an S operation is contracted out. A standalone
T uses the optional §2.1 tile.

- **Compilation A** uses `p.apply("CS", i, j)` for one gate. It fetches
  operands, routes them to adjacent primary slots, executes the gate, and
  reverses the moves. If both operands occupy the same slot index, the
  compiler parks one in a neighboring primary slot before fetching the
  other. Reversing the moves restores even an occupied parking slot.
- **Compilation B** uses `p.apply_layer(gates)` for a disjoint two-qubit
  layer. Gates between cells form a multigraph of degree at most R. Greedy
  edge coloring uses at most 2R−1 colors since each endpoint has at most
  R−1 previously colored neighbors counting multiplicity. For each of two
  batches the compiler maps colors to slots, visits each cell to sort its
  tape, executes same-column gates, and restores the original order.
  Pairs within one cell are sorted next to each other and processed in
  a separate visit. Disjoint primitives share a rotation.

This example compares the two schedules on 16 CNOTs whose partners
appear in reverse order.

```python
from php.circuit import Gate
from php.s6_fast import FastProcessor

a = FastProcessor(2, 8, trace=False)
b = FastProcessor(2, 8, trace=False)
layer = [Gate("CX", base + i, base + 15 - i)
         for base in (0, 16) for i in range(8)]
for gate in layer:
    a.apply(gate.op, *gate.targets)
b.apply_layer(layer)
print(a.tick, b.tick)  # 10528 7682
```

These are **logical ticks**. One layer costs R ticks, and the address
period must fit inside R. This schedule waits for the final fixup before
the next access. On small layers the sorting overhead can make B slower.
Python also does work that the device would do in parallel, including
O(L) wire and parity operations for each exchanged slot. The implementation
omits the physical computation code, the detailed layout delays, and the
noisy external interface at this abstraction level. The classical wires
are ideal as assumed in §6.
