# Inside a physical recovery

Run `python3 -m php view --seed 7` and open `build/index.html`. The
viewer opens at the first sampled circuit fault. Choose **Full circuit · 1D**
and select q12 at tick 22 in **Ring faults**. The miniature ring shows
its station, while the circuit zooms to the failed gate output.

**Play** moves the ring by one tick at a time. With playback paused,
**Shift + ← / →** steps one physical layer along the selected row.
**Next gate** skips transport. The stage menu jumps directly to
ancilla preparation, extraction, checks or repair. At level zero
there is no recovery.

## When a faulty ancilla damages the data

This animation isolates the seven lanes of q12 for two visits.

![Recovery on the clocked ring across two stations](ring-recovery.gif)

The gate fault at tick 22 is on q12, a workspace slot.
No Pauli fault has reached its data at the input to station 10.
The X pass also finishes cleanly. During the Z pass a Y hits the
**output of the encoder** on ancillary wire a0. The first CNOT then
uses a0 as control and d0 as target. Choose **Next use of a0** to see
the amber path branch at the CNOT. The X component reaches d0.
The Z component on a0 flips the X-basis
readout and induces a spurious Z correction on d0. The slot leaves
with both components, equivalent to Y up to phase.

The records below are in lane order, with lane 0 on the left.
Read the syndrome in the opposite direction, s₂s₁s₀.

| Tick | Pass | Measured bits | Syndrome | Pulse on d0 | Frame on d0 after the pass |
| --- | --- | --- | --- | --- | --- |
| 22 | X | 0001111 | 000 | none | I |
| 22 | Z | 1101010 | 001 | Z | Y |
| 23 | X | 1010110 | 001 | X | Z |
| 23 | Z | 0111111 | 001 | Z | I |

At the CNOT choose **Follow q12 d0**, then **Follow q12 d0 to S11**.
The two new sets of ancillas now detect the actual bit and phase errors.
The **X · apply repair** and **Z · apply repair** stages show where the
pulses meet the data. X cancels the bit error and Z cancels the phase
error. The highlight ends when that last difference vanishes.
Switch to **Full circuit** for the inspector's **In**, **Repair** and
**Out** rows, which summarize the visit. Click a repair gate for
the frame before and after that individual pulse.

## Why the individual data states stay the same

The seven circles d0 through d6 are the physical qubits of one
[Steane block](steane.md). For any encoded payload the reduced density
matrix of any one of these qubits is I/2. A single Pauli conjugates
I/2 to itself. Measuring that qubit alone in any basis still gives two
equally likely outcomes. The **½** symbol in the animation denotes this
whole reduced state. The small orange letters, like the Pauli labels on
the live qubit wires, are known only to the simulator. The chip has no
access to those labels.

The first joint observable is Z₀ Z₂ Z₄ Z₆. A clean encoded block has
eigenvalue +1. A Y on d0 anticommutes with the first Z, so the product
has eigenvalue −1 after the fault. It flips the corresponding X product
as well. The following controlled experiment isolates this effect.

## The two passes at tick 38

To isolate one Y on the output of T at d0, run

```sh
python3 -m php view --seed 7 --fault 38:T0:gate:0:Y -o build/y.html
```

![One physical Y detected and repaired at tick 38](recovery.gif)

Open `build/y.html` and select **Full circuit · 1D**. At tick 38 the
highlight starts on T0 d0. At the end of each pass inspect the
**apply repair** stage to see which part of the frame survives.
The following strings put lane 0 on the **left**. The hex masks in the
trace put it in the **least significant** bit.

| Pass | Fresh ancilla | CNOT for each lane | Measure ancilla | Recorded bits | Syndrome | Data pulse |
| --- | --- | --- | --- | --- | --- | --- |
| X, detect bit flips | logical plus | data → ancilla | Z | 0100110 | 001 | X on d0 |
| Z, detect phase flips | logical zero | ancilla → data | X | 0101001 | 001 | Z on d0 |

1. **Prepare.** Three H gates and eighteen CNOTs encode the seven
   ancillary qubits. Follow the dot and ⊕ to identify a control and
   target. Click an encoder gate in **Full circuit** for the number
   of mixed ancillas after that gate.
2. **Couple.** The first pass copies an X error from CNOT control to
   target. The second pass uses the opposite CNOT direction because Z
   propagates from target to control. In both cases the checked part
   of the fault reaches an ancilla. The encoded payload stays on the
   data. In the first pass the ideal logical-plus target is unchanged
   by a logical X. In the second pass the logical-zero control leaves
   the ideal data unchanged.
3. **Measure.** Only the ancillary qubits are read. After coupling,
   each individual result is unbiased. The seven results together
   have just 16 equiprobable possibilities. Select a measurement in
   **Full circuit** to see its conditional probability and the number
   of local words still possible.
   In the X basis the plus and minus outcomes map to bits 0 and 1.
4. **Parity.** For the first record the decoder computes

   ```text
   s₀ = a0 ⊕ a2 ⊕ a4 ⊕ a6 = 0 ⊕ 0 ⊕ 1 ⊕ 0 = 1
   s₁ = a1 ⊕ a2 ⊕ a5 ⊕ a6 = 1 ⊕ 0 ⊕ 1 ⊕ 0 = 0
   s₂ = a3 ⊕ a4 ⊕ a5 ⊕ a6 = 0 ⊕ 1 ⊕ 1 ⊕ 0 = 0
   ```

5. **Locate.** Read s₂s₁s₀ as 001. The seven physical lanes have
   addresses 001 to 111 in order. Under the single-error assumption
   only d0 fits this pattern. The second record differs but gives the
   same three parities.
6. **Repair.** The bit-flip pulse turns Y into Z up to an irrelevant
   overall phase. The phase-flip pulse then cancels the Z. No data
   qubit was measured.

For a faulty XOR and an example with two levels of encoding, see the
[controlled experiments](system.md#controlled-comparison-of-code-levels).
At level two, compare **X · L1 checks** and **X · L2 checks** to see
how a parent uses the seven child outputs before any net repair is sent
to the physical lanes.

## Reading the trace

[`Gadgets.recover`](../php/s4_3_gadgets.py) records one entry per pass
on each traced register. `prepared` and `coupled` are the ancilla's
Pauli masks before and after the CNOTs. `data` is the data frame just
after coupling. `word` is the record seen by the decoder. XOR it with
`flips` to recover the actual measurement outcomes. `logic` addresses
decoder gate flips. Missing `logic` and `flips` mean zero. `repair`
is the pulse mask and `after` includes any errors after that pulse.

The [physical encoder](../php/s4_3_microscope.py) supplies single-qubit
states from explicit amplitude evolution. [Replay expansion](../php/web/extraction.js)
reconstructs the faulty Clifford frames, conditions on the recorded
ancilla outcomes and evaluates the decoder with the same gate flips.
It draws no fresh randomness. The animation serializes commuting
operations within a station for inspection. Its step numbers are
local to this recovery.

During a partial transversal CNOT, a four-ancilla check pulls back
to itself times the product on the participating data lanes. A
nonempty proper subset of a check has nonzero syndrome on the data,
so the joint ancilla expectation is then zero. Once all four pairs
have interacted the sign becomes definite. These expectations are
diagnostic predictions. Only the measured word drives the decoder.

For concatenated codes the **Full circuit** inspector follows the innermost
encoder of the selected group. Its first input is the mixed marginal
of a child of the outer code. Probabilities condition on this group's
readings alone. Each higher decoder level uses the actual measurement
record from the entire block. The
[physical tests](../tests/test_microscope.py) check the intermediate
marginals and joint observables against the full fourteen-qubit state
at level one. The [replay tests](../tests/test_physical_view.py)
also check the noisy decoder and high-level groups when Node.js is
available.
