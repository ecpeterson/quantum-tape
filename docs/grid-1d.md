# Follow a physical qubit across the §6 grid

Run `python3 -m php view --broadcast --seed 7`. Open `build/index.html`
and choose **Full circuit · 1D + teleportation**, or append `#grid1d`
to the URL. Select **Distant pair · q0 and q35**. The recording has one
Steane level and fast wires. The grid opens at the first post-setup exchange.

**Fixed layout** keeps the primary P at the top and reserves space
below the cells for the longest Bell chain in this run. Each cell
presents one tape slot per tick. The same station scale applies across
ticks, so shorter circuits leave blank space. **All** fits the active
groups alone. **Group** and **Sites** zoom into the selected circuit.

To follow the [complete CS instruction](fast.md#why-does-one-cs-take-220-ticks),
select its S box in **Logical circuit**. Select **Fetch**, **Bell · t 267**
and **How teleportation works**. The blue arcs show which halves form
a pair, and the green arcs show which halves get measured together.
Click **M2** to open its physical ZZ readout. **Correct · t 271** visits
the receiver. **Apply CS** shows q0 and q35 in primary slots 2 and 3.

![The two Bell chains and parity circuits at tick 267 in Fixed layout](grid-fixed.png)

## Read an exchange

Tick 239 fetches q35 from cell (2,2) for an H gate. Two chains carry
the contents of slot 3 in opposite directions. Each crosses four edges.
Read each group from left to right, then follow the destination at the
right edge. The station numbers start over in each group. For instance,
B2 feeds M3 even though M3 appears to finish earlier on this axis.

![The compact All view at tick 239 with the parity circuits connected to the Bell measurements](grid-1d.png)

- **B1–B8** prepare eight pairs. Each half has its own encoder. H and
  pairwise CX gates entangle the two blocks. The `i` pairs travel toward
  the primary and the `o` pairs travel outward.
- **M1–M8** couple the incoming block to the near half of the next pair.
  After CX and H, the two Z measurements give words for XX and ZZ.
  Selecting **Sites** shows the elementary gates, the two SWAPs per
  transfer and the decoder's Boolean operations. Solid paths carry
  qubits. Dashed paths carry bits, teal for 1 and gray for 0.
- **R1–R2** take the two unmeasured halves through memory recovery.
  **D1–D7** do the same for the active slot of every other cell.
- Four ticks later, **F1–F2** apply the X and Z corrections and run
  recovery. X depends on the parity of ZZ. Z depends on the parity of
  XX. These teleportation corrections are separate from the syndrome
  checks that repair errors inside each block.

The dashed circuits to the right of M1–M8 carry **four** signals, X and
Z for each destination. Click a report or gate to trace it. The enlarged
path below the canvas stays visible at **Sites** scale. Click the arrow
beside **Follow bit** to step backward, including across a tick boundary.
The shared wires and parity gates use their own horizontal spacing.
Their return labels give the tick when the control reaches the receiver.

To see how the grid opens a path, select **← Address · t 232** at the
first exchange. The address bits arrive over ticks 232–235. At **Latch
· t 236** the comparators drive the row and column wires. Only cell
(2,2) sees the pattern `10` across both pairs of neighboring taps.
**Exchange · t 239** returns to the Bell preparation.

## A successful memory repair

From tick 239 choose **Next repair**. At tick 265, D4 in cell (0,1)
has a Z error on data qubit `q13 d1`. A faulty ancilla introduced it
during the X check. The Z check now repairs it.

1. Choose **Extract**. The CX from ancilla `a1` to data `d1` copies the
   Z error back to the new ancilla.
2. **Measure X** shows the result on that wire. The complete word is
   `0x2f`. Choose **Next use of wire** to follow a decoder operation.
3. From the measurement, choose **Repair bit** to follow the resulting
   one on `r1`. **Z pulse** selects the data qubit it controls at
   station 1,282. The purple Z frame clears. The dashed zero controls
   on the neighboring qubits leave those qubits alone.

![The repair bit on lane 9 turns on a Z pulse for lane 5](grid-repair.png)

**Next repair** visits each pass with a nonzero repair mask and selects
the first qubit it targets. A noisy decoder can also fire on a clean
qubit. Compare the frames on the two sides of the gate.

## A faulty SWAP changes a correction

1. From tick 239, click **Next changed fixup**. At tick 511 the inspector
   opens M3 on the way back to the primary. Its ZZ report changed from 0
   to 1. The recorded outcome and the ideal outcome use the same random
   Bell result, so ordinary measurement randomness cancels in this comparison.
2. Click **Input fault · B2**. The advance SWAP leaving station 727
   puts an X on `i1b d0`. The encoder spreads it to all seven data qubits
   of that half. Its X mask is now `0x7f`. Choose **All** to see how
   the amber branches reach M3 and its parity circuit. These lines
   show the effect of removing only that SWAP fault while holding the
   rest of the shot fixed.

   ![An affected Bell half in B2 feeds M3. Its changed ZZ bit follows R2 through the XOR gates to the return wire.](grid-trail.png)
3. Click **Follow i1b d0** and **Measure CX**. The X on the control
   propagates to the target `i2a d0`. Choose **ZZ = 1**. Follow the
   orange X into the meter on lane 35, where the quantum wire ends.

   ![At station 70 the selected qubit enters MZ and a dashed teal one exits](grid-measure.png)

4. Press **Follow bit →** repeatedly under the canvas. The measured
   word `0x61` decodes to 1. M3 drives the shared row wire R2, whose
   other writers are idle. At the east edge, R2 pairs with a zero
   padding input. The next XOR combines this 1 with the 1 from R1.
   They cancel. The north edge also returns zero, so the final XOR
   gives 0. Orange dots follow the changes from the ideal calculation.

   ![The M3 report on R2 changes the final XOR from 1 to 0](grid-feedback.png)

5. Continue through the return broadcast. At tick 515 only the primary
   cell accepts this bit for slot 3. Its F1 tap reads 0, the local
   controls distribute it, and the physical X gate on `q3 d0` stays
   off. Choosing **Fix X = 0** in the inspector jumps to the same
   correction directly.
6. Both host measurements had already happened, at ticks 484 and 503.
   This error affects the returning state. The output stays `11`.

To isolate the fault, run the same program with only this one X enabled.

```sh
python3 -m php run examples/broadcast.phpq --device grid-1d --levels 1 \
  --seed 7 --swap-p 0 --fault 511:i1b:swap.727.2.d:0:X
```

The recording samples faults throughout the [distant-pair program](../examples/broadcast.phpq).
Reproduce it with the following rates.

```sh
python3 -m php run examples/broadcast.phpq --device grid-1d --levels 1 \
  --seed 7 --physical-p 2e-5 --logic-p 2e-7 --p .012 --swap-p 7e-8
```

## Compare wiring

Switch **Classical links** at tick 239 or add `--local-relays` to the
second command. The form keeps the rate and uses the current seed when
the seed field is blank. The two bars measure the longest group at the
selected tick on the same scale. The full plot rescales to fit.

| Seed 7, one level | Fast wires | Local relays |
| --- | ---: | ---: |
| Longest group at tick 239, in stations | 1,284 | 4,176 |
| Live quantum SWAPs over 516 ticks | 170,928,072 | 364,611,604 |
| Sampled SWAP faults | 13 | 19 |
| Changed Bell reports | 3 | 1 |

Local relays add stations to route the bits during decoding and fanout.
While they travel, the remaining qubits keep moving, exposing them to
more SWAP faults. Purely quantum groups such as Bell preparation keep
their length. One shot per setting cannot establish a logical error rate.

## What the model covers

[§6.1–6.5](https://arxiv.org/pdf/2611.23919#page=59) supply the grid,
broadcasts and exchange protocol. This implementation uses [Compilation
A](fast.md), with one active slot per cell per tick. The protected
[pin circuits](../php/s6_3_controls.py) deliver three command bits and
one serial address bit. Address load times are fixed. Invalid addresses
suppress access and a scheduled fixup takes priority over a stray command.
The array's row and column broadcasts and peripheral parity trees are
ideal in both layouts. **Classical links** controls routing inside gadgets.
Each encoded exchange records the two-bit values from
[`correction`](../php/s6_fast.py) at the shared wires and every XOR layer.
The [interactive path](../php/web/grid_feedback.js) checks those values
against the decoded meters and the actual control bits at the receiving
gates. The return delay represents the entire slot rotation. The model
does not assign a separate tape tick to each parity gate.

[The physical executor](../php/s6_5_encoded.py) contracts the ideal
amplitudes of Bell pairs at consumption. It propagates each block's
physical Pauli errors through the gates and uses the noisy decoded bits
to drive the actual correction. The [routed schedules](../php/s6_1_transport.py)
use the ring's [transport sampler](../php/s5_3_transport.py) and
[Steane gadgets](../php/s4_3_gadgets.py), including unverified encoders.
The drawing covers active chain edges, gate and recovery groups. It omits
unused Bell links, global chip placement, and padding to equalize group
durations. A local station count measures circuit length within a group.
Logical ticks still count rotations of the cell tapes.
