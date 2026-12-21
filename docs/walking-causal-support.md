# How early can the factory choose its next operation?

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

[Audit](../php/walk_causal_support.py) · [Physical counts](walk-causal-support.json) · [Tests](../tests/test_walk_causal_support.py) · [Resident controller](../rtl/walk_early_control.sv)

At distance seven, the T decision has **84 future comparisons** available after its last contributing physical fault. The four CHECK signs have **154**. These are information budgets for a decoder operating on physical fault columns. They leave the decoder's actual computation time and the subsequent distribution of the decision to be budgeted separately.

## Which signs matter?

The [open lap model](../php/walk_faults.py) gives each packet bit a Pauli at the input, a product of measurement results and a Pauli at the output. The input can include an internal resource seed. A fault can affect a bit by flipping its measurement product or by changing its surviving output representative.

* The installed decision is \(J=a_{\rm corrected}\oplus X_4^{\rm in}\). T+Y bit 10 carries \(a\), with input operators Z on D4 and on the T seed and **no output operator**. The [parked approach](../php/walk_inject.py) transports the two Z signs for d+1 rounds. The [head](../php/walk_head.py) takes the seam product and the left-patch Z checks in the first joint round, indexed d+1. Later rounds check the merge. They do not extend this product. The incoming X frame uses only earlier laps. Outgoing frame bits 4 and 9 and the Y sign in bit 13 reach the last row. The Y sign enters a later Z byproduct if S runs.
* CHECK bits 10 through 13 compare each retiring wire's X readout with its Z transport sign. Their inputs are X on D1 through D4 respectively, with **no output operators**. The [lap compiler](../php/walk_lap.py) stops each transport at d rounds and takes the transversal readouts at d−1. XOR the corrected bits with the four incoming Z frame bits, including the byproducts of earlier installed branches. Accept exactly when all four results vanish. D0's continuing frame signs run to the last row and play no role in acceptance.

Because these projected rows have no output Pauli, later faults cannot change them, even though Stim emits the observable annotations at the end. This argument applies to each physical column and hence to XORs on a fixed branch. A decoder's alternative sign convention can extend its support. For example, replacing a label row \(l\) by \(l+uH\) also requires adjusting its raw product by \(u\) times the detector data. The early representatives above already suffice.

## Physical audit

Comparisons start at zero. Each line counts the union of the decision bits in that template. Tap counts are per bit. Detector rows refer to all detectors flipped together with any selected bit by the same physical fault.

| Lap | d | Taps per bit | Last tap | Last fault | Last incident detector | Signatures | Physical alternatives |
|---|---:|---:|---:|---:|---:|---:|---:|
| T+Y | 3 | 14 | 4 | 4 | 5 | 246 | 996 |
| T+Y | 5 | 33 | 6 | 6 | 7 | 702 | 2,538 |
| T+Y | 7 | 60 | 8 | 8 | 9 | 1,382 | 4,764 |
| CHECK | 3 | 7 | 2 | 2 | 2 | 188 | 1,092 |
| CHECK | 5 | 17 | 4 | 4 | 4 | 636 | 3,088 |
| CHECK | 7 | 31 | 6 | 6 | 6 | 1,340 | 6,108 |

The script evaluates the [meter wiring](../php/walk_meter_rtl.py) after XOR cancellation. It then builds the original noisy slab with the bundled Y masks where applicable, gate rate 0.001 and idle rate 0.0001. It retains complete Stim error signatures with decomposition disabled, including silent signatures. It requests all physical explanations of each selected signature, counting gate Pauli alternatives and measurement errors. A fault at Stim tick k is in comparison ⌊(k−1)/6⌋. The raw T seed is an open input. No separate noise channel on the input state is included. These counts concern the existing reset pattern and are independent of any decoder atlas.

## Using a bounded future window

In the [35-lap schedule](walking-early-rtl.md), T+Y runs on odd laps 3 through 31. The controller captures the correction at +93 using data through +92. This gives 92−8 = 84 comparisons from the last fault, or 92−9 = 83 from its last incident detector. J is registered at +94 and dispatched at +95. CHECK runs on lap 33. Capture at WAIT_OUT +49 gives data through CHECK +160, leaving 160−6 = 154 comparisons. These edges describe the distance-seven controller only.

For a reference decoder, require the estimate at a fault location to use only detector rows and circuit geometry through that comparison plus R. Include any extra rows needed to construct the local columns in R. Choose lifts deterministically from H and the syndrome, without using future sign labels to break ties. At each capture, every possible continuation has the same available prefix. The projected estimates therefore agree across continuations if their required windows fit. This fixes the next template. Induction gives the same decisions as decoding the whole realized path. At lap boundaries the actual detector XORs predecessor and successor signs, eliminating the auxiliary probe. The controller has those rows by the stated deadlines.

A full packet can depend on a fault at the preceding lap's last row. A +49 commit then allows at most 49 future rows. Keeping the existing seven-row packet close reduces that budget to seven. A uniform R ≤ 7 from fault locations fits all three information constraints, provided the estimates are computed in time. The final noiseless PARK closure is a scoring device and supplies no decision data. The audit establishes neither a bounded-radius decoder nor its reliability, hardware timing or terminal recovery.

## Reproduce

From the project root with the packages in [requirements-walk.txt](../requirements-walk.txt) installed, run

```sh
python -m php.walk_causal_support > docs/walk-causal-support.json
python -m unittest tests.test_walk_causal_support
```
