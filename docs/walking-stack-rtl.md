# Clocking the delayed layers across surgery

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

[Continuous decoder](walking-carry.md) · [RTL core](../rtl/walk_stack.sv) · [Generator and equivalence harness](../php/walk_stack_rtl.py) · [Measurements](walk-stack-rtl.json)

The moving front gives each surviving hit two ticks to find a local explanation. On expiry it sends the **original site** of each still unexplained hit to the upper automaton. These promotions are the only shot data entering the stack. The stack carries four layers of charges and attraction messages through AB → BC → AB. The switches happen at different times in each layer.

## One transfer

The generated module accepts the front's spatial promotion vector on an enabled rising edge with `in_ready && in_valid`. The first two transfers carry zeros. An empty comparison is still a transfer. Deasserting `en` freezes the interface and every internal register. A synchronous reset initializes the whole run.

1. The first clock folds the two staggered physical columns of each seam into one upper column. Hits mapped to the same site combine by XOR.
2. A single array of spatial cells performs one pass per enabled clock. Each layer uses a normal pass and two extra moves. The normal pass applies the seam switch, outward drift if scheduled, charge motion, age update and message propagation. Extra moves use the updated fields, including the expiry rule for messages. They advance neither the drift phase nor charge age.
3. The saved promotion from a normal pass enters the next layer on that same comparison. Extra moves have no promotions of their own, so scheduling all three passes of one layer before starting the next preserves the simulation's dependencies.
4. After **13 enabled clocks**, counting acceptance, `out_valid` marks the frame change `delta` and residual charge flag `occupied`. A clock stall holds these outputs. XOR the change into the external frame bank exactly once. Attraction messages alone do not set the charge flag.

The detector front and the delayed layers use the same co-moving coordinates. The stack uses a strip of width `patches × d − 1` and height `(d + 1)/2`. Charges and the three message channels have one bit plane per age. The timed layers retain 4, 8 and 16 ages, and the final layer retains age zero indefinitely. Before synthesis, the four banks therefore use 116 bits per site. At d = 5 on three patches the array contains 42 sites. All shifts and votes use local fields. The clock, schedule, state selection, output reductions and enable lines still require physical distribution.

## Switching partners

A compiled control row gives each layer its open seam and the correction mask for absorption at each inactive seam or exterior boundary. At d = 7 the join offsets are 4, 10, 18 and 34. Each join lasts seven comparisons. A layer can continue processing AB while a faster layer handles BC. A closed seam absorbs old and incoming charges with the post-split label and discards messages at the retired sites. The rest of the strip retains its state. There is no reset at partner changes.

The old seam closes before the drift. For example, simultaneous arrivals at an inactive seam from opposite sides have even charge parity and cancel. At an open seam the same pair can also meet a third, parked charge. Odd parity leaves a charge at the youngest incoming age. The two movement directions prefer the younger attraction, breaking ties toward decreasing x.

## Verification and reproduction

The test harness independently executes [TapeStack](../php/walk_carry.py) on scalar shots. At each transfer, Icarus checks all four charge and message banks, including every age, as well as the frame delta and residual charge flag. It injects invalid input cycles and clock stalls. The full terminal cleanout is exercised even when no charges remain. Artificial input streams deliberately overload the promotion bus to test states that are rare in ordinary operation. A second set uses real promotions from the software front applied to noisy Stim circuits. These are equivalence tests. A correct implementation can match a decoder that still has unresolved charges.

The [saved suite](walk-stack-rtl.json) matched the sparse reference on **6,492 transfers**. Each row uses four synthetic streams and two streams from the front at 1% gate noise. Gap counts separate walking rounds between merged blocks.

| d | Gap | Transfers compared | Synthetic promotions | Physical promotions | Physical streams still occupied at deadline |
|---:|---:|---:|---:|---:|---:|
| 5 | 7 | 1,434 | 2,350 | 0 | 0 / 2 |
| 5 | 0 | 1,350 | 1,762 | 0 | 0 / 2 |
| 7 | 9 | 1,908 | 6,197 | 10 | 0 / 2 |
| 7 | 0 | 1,800 | 4,684 | 8 | 2 / 2 |

At d = 5 the two noisy streams per schedule generated empty upper inputs. The synthetic cases exercised all four levels. Yosys 0.72 and ABC mapped the d = 5, gap = 7 upper stack, with cyclic result labels, to **20,500 generic six-input LUTs and 4,416 flip-flops**, with a longest combinational path of 35 LUTs. Two overloaded streams exercised the mapped circuit for 478 transfers containing 1,508 promotions. All observed deltas and residual charge flags matched.

With the walking dependencies, Icarus Verilog and Yosys with ABC on PATH, run

```sh
python -m php.walk_stack_rtl -d 7 --out build/walk-rtl/stack7.sv --emit-only
python -m php.walk_stack_rtl --suite --synth > docs/walk-stack-rtl.json
python -m unittest tests.test_walk_stack_rtl
```

The synthesis flow keeps the finite schedule decoder combinational with `proc -norom`. Default schedule ROM inference produced unknown bits in an initial post-synthesis simulation. The mapped replay compares only externally visible outputs, since synthesis can change internal register layout. The resource figures cover the upper layers and their static wiring alone. Timing closure requires placement, routing and device-specific timing analysis.
