# Compiling for two walking rings

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

[Serial protocol](walking-address-rtl.md) · [Ring geometry](walking-ring-port.md)

The host chooses every local operation, including which way to move, where to turn, which seams to open together and when to return. The device plays a timed sequence of station enables. It can receive the next sequence while the present one runs. A compiler can change a route without changing this logic as long as it stays within the station vocabulary, time budget and available workspace.

The central design choice is to **keep routing decisions off-board and measurement-dependent decisions near the qubits**. The host can supply identical CNOT packets for both branches of a T correction. Only the small local Y docking operation depends on the corrected measurement. The packet player is implemented in RTL. Cross-ring docking and that conditional overlay are separate parts of the physical schedule in software.

## One gate per lap on five occupied registers

The seven-column computer ring has registers D0–D4, a resource slot D5, a guard D6 and a work row below. The [host compiler](../php/walk_address.py) uses only the first five columns for routing. With separation \(k\), it emits the following numbers of \(d\)-comparison windows.

| Separation | SWAP | CNOT in either direction |
|---|---:|---:|
| 1 | 3 | 3 |
| 2 | 6 | 9 |
| 3 | 8 | 11 |
| 4 | 10 | 13 |

For a SWAP, take the left payload down, sweep it to the right under the intervening data and shift the other occupants one step left. Raise the payload and lower the original right operand one column back in the same window. Sweep that second operand to the left and lift. This restores every intermediate home, costing \(2k+2\) windows for \(k\ge2\). In SWAP04 the vertical operations coincide at byte 6.

For a CNOT, sweep the left operand just far enough to meet the right operand, execute the three-window adjacent CNOT in the requested direction, then invert the sweep. This costs \(2k+5\) windows for \(k\ge2\). These schedules prioritize small simultaneous measurement demand. A [program](../examples/walking-address.txt) can address any pair on every lap.

At distance 7 the longest gate uses 91 of 112 comparisons, leaving 21 for ordinary walking. There is one command byte per window, zero padding up to 13 bytes and a complemented CRC-8 byte. The first packet takes one startup lap. With a shared clock and framing, one DIN bit per comparison sustains one gate per lap thereafter. At distances 3 and 5 the tests use two classical ticks per comparison. A checksum failure inhibits new surgery and latches a fault. The [replay tests](../tests/test_walk_address_rtl.py) compared every control mask on every clock for all 30 packets at distances 3, 5, 7 and 9. All 123 malformed or corrupted examples were blocked. This protection assumes reliable timing and logic. Substitution of an entirely valid packet can still escape detection.

**What those 112 bits buy.** They select seams, preparations and retirements for one Clifford lap. The [player](../rtl/walk_address_replay.sv) has no routing algorithm, logical address table or gate-specific sequence ROM. The bits exclude decoder metadata, handoff control, adaptivity and the factory itself. The hardware must still generate or preload the decoder information, distribute enables, and obtain the corrected measurement outcomes on time. Fixed five-register addressing does not give a constant-size program for an arbitrarily wide store.

## Compiling measurements along with gates

The [signed compiler](../php/walk_address_circuit.py) takes the actual packet stream. It labels the incoming X and Z frames with ten formal variables. A ZZ transfer adds the seam sign to X and the destructive X read to Z. An XX transfer interchanges those roles. The three CNOT windows propagate the control X and the target Z, then add the surgery byproducts. The [tile builder](../php/walk_tile.py) expands these expressions into XORs of individual reports, including the walking increments. It carries comparisons through the instruction boundaries. No addressed-gate measurement table is hand-written.

Each gate passed three checks at [distance 3](walk-address-3.json), [distance 5](walk-address-5.json) and [distance 7](walk-address-7.json).

1. The map of the ten input variables equals the requested gate on all five registers, with the spectators restored.
2. Stim verifies the ten signed X/Z relations on the emitted physical gates. The 90 circuits give 900 checked relations. The controls derived from the wire bytes also reproduce every gate layer in the independently assembled tile.
3. The physical drive checks occupied sites, nearest-neighbor couplings, disjoint gates and the final live sites. Peak reports over all routes were 107, 271 and 507 respectively. The last matches the previous distance-7 meter width. This is a bandwidth comparison only.

The tests also compare the symbolic map of every ordered pair of packets, 900 cases, with an independent gate list. The noisy test uses the sequence

~~~text
CX 0 4
SWAP 1 4
CX 1 0
~~~

Here the first operand of CX is the control. This sequence sends the original labels \((a,b,c,d,e)\) to \((e,a\oplus e,c,d,b)\). The test checks both Pauli axes on open inputs.

The [noise experiment](../php/walk_address_noise.py) builds **one circuit over three laps**. It uses ideal stabilizer probes only at entry and exit. At distance 7 there are 94,704 detectors. Physical gate and readout errors use rate \(p\), with occupied idle rate \(p/10\). The physical filter sees intact single-fault patterns. The remaining hits go to the hierarchy of overlapping boxes. This is the software decoder on the complete record. It has no interim adaptive deadline.

| Distance | Wrong frames at \(3\times10^{-5}\) | Wrong frames at \(10^{-4}\) | Unresolved |
|---|---:|---:|---:|
| [3](walk-address-noise-3.json) | 0 / 128 | 1 / 128 | 0 |
| [5](walk-address-noise-5.json) | 0 / 128 | 1 / 128 | 0 |
| [7](walk-address-noise-7.json) | 0 / 128 | 0 / 128 | 0 |

A wrong frame means any residual error on the ten output signs. At distance 7 and \(10^{-4}\), all 128 shots required a nonzero frame repair. There were 17,224 hits, 7,171 physical filter decisions and 109 radius-2 decisions. No larger box won in this sample. These small batches use a common seed across settings and cannot establish a threshold.

## What a second ring changes

The [separate-ring test](walking-ring-port.md) places two synchronized double tapes side by side with a local seam between the factory work row and D5. The dock receives an encoded resource while all five computational registers stay live. There are two ways to do this. On a four-edge route at distance 7, ordinary successive transfers take 28 comparisons. Preparing Bell links and reading alternate pairs takes 14, plus two alignment comparisons. When the separation increases to eight edges, the times become 56 and 16. All 216 signed transfer and spectator relations passed in [18 circuits](walk-ring-port.json).

The short path gives a useful comparison with the rest of the processor. The [combined schedule](../php/walk_address_parity.py) tests

\[
\operatorname{CX}_{0,4}\;T_4\;\operatorname{CX}_{0,4},
\]

which applies \(e^{i\pi/4}\) exactly when D0 and D4 have odd parity. The first CNOT puts their parity on D4. The second restores the original computational labels. In between, an X discrepancy can change the S decision, while a Z discrepancy on D4 can spread to D0 through the return CNOT.

| Lap | Factory | Computer at distance 7 |
|---|---|---|
| 35 | ACCEPT and deliver F0 | Run CX(0,4) on comparisons 0–90. Bell delivery uses 96–111. The sequential version starts at 84 alongside the last lift and also finishes at 111. |
| 36 | INIT for the next attempt | Consume D5 with D4 at 0–6. Prepare a fresh Y state at the stationary source during 96–111. |
| 37 | Run the first NARROW route | Start CX(0,4) again. Its first operation at D0 is disjoint from S or discard at D4–D5. |

The first and last CNOT packets are identical. There is no round trip to the host for the choice between S and discard in this design. The selector still needs a causal decoder and a local actuator. At distance 7 the physical schedule stays within 507 raw reports per strip per comparison. The Bell schedule leaves 12 more comparisons available before the handoff, with greater simultaneous activity. Both have the same lap count.

[Schedule results](walk-address-parity.json) cover both methods and both S branches at distances 3, 5, 7 and 13. At 13 the Bell preparation overlaps the last CNOT lift to avoid overrunning the lap. The four-row check runs all six layers of each comparison and checks the stationary Y source against moving patches. A separate matrix calculation checks 2,048 frame and measurement assignments using the [two-head equations](walking-processor-audit.md#t-on-unknown-data), including branch amplitudes. It takes the accepted resource to be ideal up to its known frame.

**Noisy execution.** The [two-ring experiment](walking-pair.md) runs this Bell schedule with five live registers from the beginning of the first factory attempt. The [retry record](walk-pair-traces.json) shows the first CNOT firing just once, continued syndrome extraction during a second attempt and the S decision from the joint detector history.

## Reproduce

Use the walking [Python dependencies](../requirements-walk.txt) and Icarus Verilog with `vvp`. The first command prints packets as hex. The optional output file contains raw bytes.

~~~sh
python -m php.walk_address examples/walking-address.txt
python -m php.walk_address examples/walking-address.txt -o build/address.bin
python -m unittest tests.test_walk_address tests.test_walk_address_rtl tests.test_walk_ring_port
python -m php.walk_address_audit
for d in 3 5 7
do
    python -m php.walk_address_noise -d "$d"
done
python -m php.walk_ring_port
python -m php.walk_address_parity
~~~

