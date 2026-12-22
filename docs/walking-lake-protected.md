# Physical detector delivery and protected control

These timing examples describe an earlier configuration. See the [current
recordings](gallery.md#controller-upset) for the forward-only port.

In **Live layers**, choose pass 1 and compare the [first T vote](gallery.md#controller-upset) at 12,880 with [busy detector panels](gallery.md#high-noise) at 200,806. See the [69 jobs](walk-lake-protected.json) and [injected control faults](walk-lake-upsets.json).

The same serial program still runs both rings. Three resident controllers each interpret the program, generate the layer schedule and update the logical frames. A vote at the instruction output and a vote at the decoder input must agree before either acts. A single spatial decoder receives simultaneous detector inputs from the physical lattice.

All 69 distance-seven jobs produced exactly the previous logical results, checks, frames, intermediate decoder word counts and cycle counts. The RTL and software comparison rows agreed on **578,220 hits**, including **2,833 seam hits**. At 100 clocks per comparison there was no queueing or backpressure over 21,912,688 physical comparisons. Service averaged 1.419 clocks and peaked at 37. The minimum margins were 64 clocks at interval changes and 67 at meters. The known logical failure in the high-noise Bell shot is unchanged.

These are RTL clock counts. The added comparators, interlock, readout logic and routing are combinational. Meeting a 10 ns clock requires synthesis, placement and timing analysis. The 69 long programs use physical parity changes. Single-qubit reports are exercised separately on shorter CNOT histories and in an assembled-system test.

## From measurements to a decoder bank

1. [Raw readout](../rtl/walk_lake_readout.sv) derives contraction and expansion parities from the local measured sites. It uses the current gait and the voted program layer to choose the [walking check supports](walking-surgery-locality.md). A joint changes which edges are patch boundaries. A split multiplies back the measured bridge factors. A destructive read includes the data reports on the measured basis.
2. [Comparison](../rtl/walk_lake_pins.sv) keeps the expansion sign at the actual outgoing check center until the next accepted row. The next contraction at that center XORs with it. A new patch initially compares only its known basis. A new seam has no previous sign. At retirement the terminal comparison is folded into the last row and the retired signs are cleared. A split drops the disappearing seam. A held input leaves the registers unchanged.
3. A patch can straddle two neighboring physical panels. A local shift selects its columns, the X chart transposes the axes and the two physical seam checks at each transverse index XOR into one high-edge site. The [walking array](walking-lake-spatial.md) buffers the resulting stripe at the destination bank. Acquisition uses the timestamp of the incoming row even while the previous row or pitch transfer is in progress.

For odd distance `d` set `p=d+1` and `M=28p²`. Each of the 28 fixed panels contains `p×p` bins. In doubled physical coordinates a center at comparison `t` has the parity of `t` in both axes. Divide both coordinates by two, rounding down. A patch at logical column `j`, row `r` has an old check `(x,y)` in the following bin, in units of a data spacing.

```text
X = (p*j + floor(t/2) + x) mod (7*p)
Y = p*r + y
panel = 7*floor(Y/p) + floor(X/p)
index = panel*p*p + (X mod p)*p + (Y mod p)
```

The expansion uses `t+1`. At d = 7 there are 1,792 physical center positions per plane and 1,568 folded decoder inputs. These are spatially parallel, internal connections. They add no host commands or instruction pins.

### The two test boundaries

* **Single-qubit reports.** The low half of `reports` carries the sublattice with the current gait parity, including departing centers and any destructive reports on translated data. The high half carries old data departures. Unmeasured sites are tied low. `boundary` supplies the incoming check signs at a source, initial cut or ideal probe, zero elsewhere. The raw adapter outputs both planes at fixed centers. It requires no knowledge of a physical error. [Template tests](../tests/test_walk_lake_readout.py) use 282 rows at d = 7, 9 and 17. [Stim tests](../tests/test_walk_lake_measured.py) compare the two adapters in series to independently sampled detector annotations. They cover eight walking CNOT histories with shortened eight-round slots, four clean and four with 1% active-gate noise. All 136,456 single-qubit reports and 118,080 detector annotations were processed. Random ideal signs cancel. These are detector tests only.
* **Sparse circuit-noise simulation.** The [physical stimulus](../php/walk_lake_pins.py) taps each [rectangle fault](../php/walk_lake_rect.py) before temporal selection, seam folding or slot indexing. The two planes of `pins` carry changes `Cr` and `Er + Be`, with source output signs at the incoming cut. The `Be` term expresses the effect of an error on surviving data on the next comparison. It is a simulator identity. Hardware never measures a hidden data error. This representation removes random ideal signs from the large jobs. The RTL chooses which comparisons exist, retains the outgoing contribution, performs both spatial and temporal XORs and delivers the detector bits. The independently constructed software rows are read only by the checker. The [pin tests](../tests/test_walk_lake_pins.py) cover both gaits, ring wraps, both seam orientations, simultaneous operations, preparation, split, retirement and stalls.

The [assembled bench](../tests/walk_lake_protected_tb.sv) also flips one physical MX report on D0 at tick 15. It checks the first detector in bank 0 and the second in bank 1 at tick 16 while the first is still being serviced. The second row enters the FIFO once. Both halves drain with one shift.

## Resident instruction protection

The [walking gate receiver](walking-lake-seam-control.md) gets a separate layer word from each controller, tracks the physical tape even while a station buffers input and requires an eligible pair to agree on the complete moving state. Its timing acknowledgement and fault outputs feed back to the system interlock.

The [system](../rtl/walk_lake_system.sv) gives each controller its own serial receiver, instruction and binding stores, PC, retry and predicate registers, layer ROM, time counters, packet accumulators and frame registers. Each receives the same input bits, local meter values, source signs and decoder status. Each sends a complete command on separate paths to the instruction and decoder endpoints. The [endpoint voter](../rtl/walk_lake_control_vote.sv) checks equality of complete words, including the simulator's observation fields. With the five terminal result bits, four persistent measurement bits and two destination bits, there are 458 bits per candidate. This is internal control traffic. The [mid-circuit test](walking-lake-auto-t.md#which-signals-feed-back) corrupts a stored basis selector in one replica and checks the vote through its subsequent uses.

Each endpoint reports which pairs agree. Intersect those sets and require identical selected words. With one faulty controller or one faulty link, the two healthy controllers agree on both paths. Any dissenting controller is excluded until reset, even if it later agrees. A dormant instruction upset can remain invisible until use. If no common pair remains, the interlock suppresses issue, row acceptance, geometry strobes and release immediately, then latches a fault. It does not attempt to restart a partially executed surgery.

At the [integrated device](../rtl/walk_lake_device.sv), an offered row reaches the voting logic even on a disagreement. The vote gates the physical handshake, decoder acceptance and FIFO write. If it could withdraw the offer itself, that could erase the disagreement and cause the interlock to oscillate. The [regression](../tests/walk_lake_interlock_tb.sv) first isolates C by forcing a false acceptance on an idle cycle, then holds B's acceptance low as a real offer arrives. Both the full and descriptor builds must stop before the edge and stay stopped when the forced values are released.

The [fault tests](../tests/test_walk_lake_protected.py) include program storage after CRC validation, a route binding, PC, local predicate register, schedule ROM, time counter, frame, early release, feedback and independent endpoint links. They compare a complete faulty execution to the clean one through a retry and conditional SWAP. They also check the case where each endpoint could vote successfully using a different pair. Two further tests corrupt the final H4 meter in one replica and a captured terminal data bit in one replica. In both runs the healthy pair releases the expected [X/Z result](walking-lake-hadamard.md).

In both [armed runs](walk-lake-upsets.json) the bench flipped controller B's stored first T result at tick 12,880. The clean A/C pair continued through release. In the retry job the injected seed error still caused CHECK 3 followed by CHECK 0. The controller upset did not change either decision. At 20 clocks per row the overloaded Bell run still stalled on 596 rows for 2,732 clocks, matching its [earlier timing](walk-lake-buffer.json). Stretching a deadline here adds no simulated quantum memory faults.

### Protecting raw measurements

The [raw sample unit](../rtl/walk_lake_samples.sv) keeps three independent copies of the complete acquisition record. Each has a ten-bit countdown, two bits identifying the late Y result, a four-bit data register, a full flag and an invalid flag. A vote on the whole 18-bit word determines the sample, whether a read is outstanding and when the result is valid. A mismatch excludes the dissenting copy until reset. Loss of a pair or an invalid voted state stops the device. The voter and exclusion mask are local to the capture unit.

The [device test](../tests/walk_lake_device_tb.sv) changes one MX countdown from 3 to 2 before row 325. This makes one copy capture row 326. Only row 327 has a high report. The remaining pair returns 1, and WHEN sets the Z frame on D2 exactly as in the clean run. A shared timer would have made all three data registers sample the wrong row. The [register test](../tests/walk_lake_samples_tb.sv) exercises all four paired outcomes, both positions of the late report, holds, timer and mask corruption, premature validity, damaged storage and loss of a second copy.

### What the protection assumes

The voters, interlocks and exclusion masks, clock, reset, shared inputs, decoder, FIFO and wiring beyond the votes are trusted. In particular, all three sampling paths share the arm, late-mask inputs, physical row strobe, raw pins and consume signal. A common error on those inputs can reach all three copies. The implementation cannot repair a bad magic state or a raw measurement that was already wrong. Two replicas agreeing on the same wrong command can pass the vote. There is no automatic scrubbing or rejoining after exclusion. The synthesis attributes request separate logic. A physical implementation must verify that optimization preserved the copies and that their paths have independent failure modes. Fixed triplication alone gives no asymptotic classical error bound. See [the classical budget](walking-control-bound.md).

The program issues surgery layers. The [physical emitter](../rtl/walk_lake_emitter.sv) expands these into addressed gate instructions. The gate simulation, station matching, raw logical meter production and quantum scoring remain in software. The measurement adapter consumes physical reports. Analog actuation is outside this interface.

## Replay and reproduce

In the [controller upset](gallery.md#controller-upset) at 12,880, pass 1, rewind one tick and advance again. At the first T decision A and C hold zero, B holds one, and both endpoints use zero. The replay combines the archived decoder motion with the matching protected run. The isolated-controller label follows the injected tick and sticky exclusion. The bars on the bank strip show changes on the two input planes at fixed physical panels. The [sparse stimuli](walk-lake-inputs.json) show the parity changes induced by noise. Random ideal measurement signs have been removed. The separate 20-clock overload is excluded from the 100-clock replay.

Run with [the walking dependencies](../requirements-walk.txt) and Icarus Verilog.

```sh
python -m php.walk_lake_rtl_check --protected --summary
python -m php.walk_lake_rtl_check --protected --jobs 6
python -m php.walk_lake_rtl_check --protected --upset retry
python -m php.walk_lake_rtl_check --protected --upset --period 20 busy
python -m php.walk_lake_sequence --protected
python -m php.walk_lake_gallery
python -m php.walk_lake_pair build/programs/direct-raw.lake --protected --seed 29
python -m php.walk_lake_view
python -m unittest tests.test_walk_lake_readout tests.test_walk_lake_pins \
  tests.test_walk_lake_measured tests.test_walk_lake_protected tests.test_walk_lake_delivery
python -m unittest tests.test_walk_lake_seam tests.test_walk_lake_gate_grid \
  tests.test_walk_lake_interlock tests.test_walk_lake_emission.IntegratedDevice tests.test_walk_lake_device_replay
python -m tests.check_walk_lake_proof
```

The two `--upset` commands print the two records of `walk-lake-upsets.json` in order. To replace archived data, add `--write` to the complete run without `--upset`. Then regenerate the input traces with `python -m php.walk_lake_pins` and rebuild the viewer.

For both RTL interfaces define `WALK_LAKE_SPATIAL`, `WALK_LAKE_PROTECTED` and `WALK_LAKE_PINS`.

| Top module | Additional define | Measurement interface |
|---|---|---|
| [walk_lake_device](../rtl/walk_lake_device.sv) | None | `in_pins` carries the two reduced parity planes. This integrated top includes the FIFO, raw meter storage and gate array. It always takes one row per acceptance. |
| [walk_lake_system](../rtl/walk_lake_system.sv) | `WALK_LAKE_REPORTS` | `reports` and `boundary` drive the single-qubit readout adapter. Supply `row_count=1` for live acquisition and connect the physical receiver separately. |

Defining `WALK_LAKE_REPORTS` disables the integrated top. The accelerated controller bench uses `walk_lake_system` with reduced `pins` and compresses only quiescent rows with no pending physical parities, decoder work, live messages or charges.
