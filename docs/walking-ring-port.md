# Passing a T state between two rings

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

[Off-board schedule and circuit](../php/walk_ring_port.py) · [Signed transfer results](walk-ring-port.json) · [Tests](../tests/test_walk_ring_port.py) · [Earlier Bell round trip](walking-teleport.md)

**The transfer can fit inside the existing acceptance lap.** The factory keeps its own upper tape F and lower work tape W. The computer has a separate upper tape D and lower work tape V. Put the two pairs side by side on one cylinder and keep their seven columns, direction, gait and clock in phase. Only a vertical join between W5 and D5 must cross from one machine to the other. This requires local physical gates along the moving seam. Two disconnected pieces of hardware would need an additional quantum link.

~~~text
co-moving column     0    1    2    3    4    5    6       0 again
factory F            T
                     │
work W               ●                        ●────●───────●
                                              │
computer D           a    b    c    d    e    ●
work V
~~~

The two drawings of W0 represent the same bay. The path in order is F0, W0, W6, W5, D5. Its horizontal portion runs west across the wrap. All five computer inputs a through e remain live in their own bays. W0, W6, W5 and D5 must be empty on entry. The launch does not require an empty data register.

## Which operations run

The existing [35-lap program](../php/walk_program.py) has a full walking memory lap on the accepted branch after CHECK and its wait. Reserve the last pitch of that lap for the handoff. With distance 7 this gives the following times, counted from zero in lap 35.

| Comparisons | Factory and interface | Computer |
|---|---|---|
| 0–95 | Preserve the accepted state on F0. | Keep D5 available. |
| 96–102 | Prepare W6–W0 from two plus states by measuring ZZ. Simultaneously prepare W5–D5 from two zero states by measuring XX. | D5 is the far end of the second Bell link. D0–D4 keep walking. |
| 103–109 | Measure XX on F0–W0 and then both in Z. Simultaneously measure ZZ on W5–W6 and then both in X. All four patches retire. | D5 carries the output up to two Pauli signs. |
| 110–111 | The factory is clear. | Walk through the two alignment comparisons. |
| Next lap 0–6 | A new INIT can physically start on F0–F4. | The first ZZ surgery on D4–D5 can start at the same time and consume D5 in X. |

The final row is an explicit placement check. Every reset, measurement and CNOT layer of the joint operation agrees with the union of two independent drives. The ordinary raw-state launch delay is unnecessary because D5 already holds an encoded patch. A station must support the new start phase. The consumer still needs its own Y source and subsequent correction decision.

The route is fixed before the experiment. Only a valid accepted output and a reserved, empty destination may enable delivery. On rejection keep the existing factory discard and leave the computer waiting. A program with a busy destination must hold the resource in protected storage or delay the attempt. The experiment assumes readiness on the accepted path. There is no queue, retry state machine or noisy inter-ring valid bit in this check.

## What the circuit checks establish

The circuit starts with **an arbitrary open F0 input** at the beginning of the transfer. This captures a T state as well as a resource entangled with something else. Its actual purity, acceptance history and incoming Pauli frame belong to the factory. The simulation does not replay all prior factory laps or the concurrent storage history of D0–D4.

For each logical axis Q, follow the product of Q on all live slots along the path. Bell preparation adds two factors and Bell readout removes two. A joint QQ measurement contributes its seam sign. In the complementary basis a through-line traverses the joint rectangle, including its final bridge readout. The compiler explicitly forms both XORs from these signs, the destructive reads and ordinary walking increments. Stim checks them on the emitted gates. For each spectator it independently checks both signed memory flows.

In the four-row distance-7 case each transferred sign contains 283 physical report terms. An X-line sign changes the Z frame and conversely. The controller must combine these contributions with the incoming corrected frame, including the factory's known final X, before using the result for a dependent decision. The first T surgery is unconditional. The later S choice needs corrected data. There is no demonstrated decoder deadline for this new joint circuit yet.

## Length and simultaneous readout load

To vary the distance between the strips, add zero, two or four empty rows between W and D. Use column 5 of each added row. The path then has four, six or eight edges. Every additional pair of rows admits one more Bell link in the same two windows. The control comparison instead moves the resource to the next bay by one surgery per edge. Both schedules finish at the following lap origin. The Bell times include two alignment comparisons. The sequential schedule uses the exact number of surgery comparisons and begins earlier in the same ACCEPT lap.

| Edges at distance 7 | Sequential comparisons | Bell comparisons | Sequential peak reports | Bell peak reports |
|---|---:|---:|---:|---:|
| 4 | 28 | 16 | 446 | 770 |
| 6 | 42 | 16 | 446 | 990 |
| 8 | 56 | 16 | 446 | 1,210 |

Peak reports count all occupied rows in one comparison. In the four-row Bell case the factory strip peaks at 440 and the computer strip at 337, at different times. These separate counts fit the [old 507-report width](walking-route.md#how-much-parallelism-to-use). This says nothing about the required joint detector wiring, peak detector count or decoder service rate.

The experiments check physical occupancy, six-layer locality and all twelve signed X and Z relations per route. They test the gate geometry of the next simultaneous INIT and injection window as well. All timings exclude classical flight and decoder work. Both approaches already fit within the same 35-lap cadence. Teleportation shortens the reserved interval and keeps its duration independent of path length. The main cost is more live qubits and readouts at the same time.

The [two-ring noise experiment](walking-pair.md) replaces the final ACCEPT memory comparisons by the seam, preparation and retirement comparisons for the four-edge Bell path. The [recorded seam trajectory](walk-pair-traces.json) follows a single physical error across the W–D boundary without a decoder reset.

## Reproduce

~~~sh
python -m php.walk_ring_port
python -m unittest tests.test_walk_ring_port tests.test_walk_drive
~~~

The [saved results](walk-ring-port.json) use exclusive stop indices for each window. The field `signal_terms` counts physical measurement indices in the outgoing F0-to-D5 X and Z relations.
