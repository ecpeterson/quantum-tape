# How much has to move with a check?

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

[Connected hierarchy and results](walking-hierarchy.md) · [Physical shift register](../rtl/walk_slide.sv) · [Simulation and state packing](../tests/test_walk_slide.py) · [Spatial hierarchy](../php/walk_hierarchy.py) · [Previous factory timing](walking-service.md)

**Six shift clocks move the entire local state of the tested distance-nine hierarchy one step**, with four wires on each directed edge. There is also one clock to accept local updates. All cells move at once. Assuming 250 MHz, this occupies 28 ns per comparison. This is a transport budget. Computing the update, sending messages between cells, collecting a frame and checking a feedback deadline require separate resources and time.

## Physical placement

In the [walking circuit](../php/walk_circuit.py), a check at column i and row j of a patch with even offset starts at (offset + 2i, 2j). After t rounds its site on the cylinder is

~~~
x = (offset + 2i + t) mod W
y = 2j + (x mod 2)
~~~

Keep j fixed and connect each x to x+1 modulo the even circumference W. Each wire goes along a single hardware diagonal, including the wrap. It steps southeast out of an even x and northeast out of an odd x. These are independent rings for the different j. The local decoder stays in the laboratory. Its **stored word** follows the moving check. This mapping applies to the check centers. The data qubits have a different gait on these columns.

The distance-nine test uses the upper half of the double tape, ten such rings of length 140. Place one Z sector of the spatial hierarchy at the following columns and rows, with zero-based indices u and v, level width w and stride s.

~~~
x = (d - (2u + 1 - w)s + t) mod W
j = 2v + (u mod 2)             for s = 1
j = min(d, 2vs + s - 1)        otherwise
~~~

The coarsest row is clipped to the physical edge. Fine columns start even. Coarser columns start odd and zigzag in the opposite vertical phase. The stride-two columns start at 3, 7, 11 and 15. The stride-four columns start at 5 and 13. A common translation preserves these disjoint sets. Slower parents travel on **every** comparison, even when their update clock is idle.

| Grid | Fires every | State at each site | Bits per site | Bits |
|---|---:|---|---:|---:|
| 8 × 5 | 1 | Four age fields, two promotion bits, two hit and two hint bits | 22 | 880 |
| 4 × 3 | 2 | Four age fields, two promotion bits, one incoming parity | 19 | 228 |
| 2 × 2 | 4 | Four presence flags, one incoming parity | 5 | 20 |

The timed fields each hold one of eleven values, empty or ages 1 through 10. The 1,128 logical bits exclude the output parity, common clocks and transient arithmetic. A uniform implementation uses 22 payload bits at every physical site. With four lanes it pads each to 24. Each ring needs 140 × 24 register bits and a three-bit counter, or **33,630 register bits across the ten rings**, including all the unused positions. The experiment covers one memory sector. Provisioning for both sectors, moving surgery boundaries and source preparation remains separate work.

## In-place transfer

On an enabled edge with start and ready, each site either accepts its local update or keeps its previous word. During the next ⌈BITS / LANES⌉ enabled clocks, all sites shift out the low lanes and insert the west neighbor's lanes at the high end. The first chunk arrives at the low end just when the last chunk arrives at the high end. The word is scratch storage during this interval. The update logic may read it again when busy clears. This requires one padded word per physical site and no second receive bank. A common enable pauses the whole ring.

The vectors called state and next_state in the RTL are collections of local ports. Only the selected lanes cross each outgoing edge. The testbench accesses the full vectors for verification. A physical array still has to distribute clock and control. A cyclic wire at the wrap assumes a physical ring or an equivalent short connection.

| Local payload | Bits | 1 wire | 4 wires | Fully parallel |
|---|---:|---:|---:|---:|
| Hierarchy, intermediate site | 19 | 19 | 5 | 1 |
| Hierarchy, fine site including filter and promotion | 22 | 22 | 6 | 1 |
| Hypothetical 64-deep history of one detector | 64 | 64 | 16 | 1 |
| Earlier memory stack, binary fields plus filter | 56 | 56 | 14 | 1 |
| Earlier memory stack, one-hot fields plus filter | 120 | 120 | 30 | 1 |

Entries count shift clocks per step. Add one acceptance edge. For example, the [earlier upper stack](../rtl/walk_stack.sv) has four fields in each of the 4, 8, 16 and untimed layers. This takes 4 × (4 + 8 + 16 + 1) one-hot bits. Encoding the age or absence instead costs 4 × (3 + 4 + 5 + 1) bits. The [two-tick memory filter](../php/walk_bottom_local.py) adds four persistent bits in either case.

The [factory FIFO](walking-service.md) holds 64 rows of 576 detector bits and 20 control bits, 38,144 bits in total. Moving that many bits through **one** link every microsecond would require 38.144 Gbit/s. Distributed history could put 64 bits on each detector's own outgoing link, with control handled separately. That still leaves the problem of delivering old reports to a shared processor. The hierarchical memory test consumes each new row on schedule. It carries residual charges, messages and a few registers of history instead of that FIFO.

## Verification and limits

The separate [connected RTL](walking-hierarchy.md) computes the updates with parallel shifts on a one-pitch ring. The Icarus tests here compare physical words after each step, replaying the independent rings successively. The arithmetic is evaluated in Python. Only changes are written locally, so a surviving unchanged word must arrive via the neighbor links.

* A distance-nine, 140-round spatial run with timer ten and exit width one transports all three populated levels under random inputs. The earlier timer-four control includes an isolated defect, a later staggered defect and random detector inputs. The first reaches the untimed grid at t = 20. A pending parent inbox is exercised at t = 43.
* A distance-seven, 112-round run transports all eight check rows of the one-hot memory stack. A defect reaches its untimed layer at t = 30.
* A dock test places a stationary source's synthetic words into D5 after d+1 rounds, alongside an already moving D4. This tests the local handoff and wrap. It omits physical preparation, joins and retirement.
* Dense random traffic covers simultaneous adjacent words, partial writes, full-width and narrow links, padding, stalls and reset.

Changing a parent's value in these tests presumes that its operands arrived. Routing promotions, parity reductions and same-level interactions over elementary links is a further constraint. The minimal transfer time here gives no frequency guarantee and no end-to-end decoder timing bound.

Run from the project root with the walking dependencies, Icarus Verilog and vvp installed. Yosys 0.72 reported 140 twenty-four-bit registers and one three-bit register for the distance-nine ring, with no structural check errors.

~~~sh
python -m unittest -v tests.test_walk_slide
yosys -p 'read_verilog -sv rtl/walk_slide.sv; chparam -set WIDTH 140 -set BITS 22 walk_slide; hierarchy -top walk_slide; proc; opt; check -assert; stat -width'
~~~
