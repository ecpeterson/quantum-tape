# Shorter programs on the forward-only tape

The [gallery](gallery.md) plays the original `standard` schedule.
New forward-only runs default to `fast`. It keeps at least one full
slot between ordinary physical changes on a connected patch. The
experimental `short` schedule also allows a new operation half a slot
after a local split. Neither schedule changes the serial instruction
set, the ring lengths, or the [two-panel port](forward-port.md).

For the cultivated source, see [the two-strip pipeline study](walking-lake-pipeline.md).
It compares reset phases, disjoint operations, direct D4 delivery and
a one-state buffer using the fast calendar.

## Program time

These are surface-code rounds through the last physical operation at
distance seven. At one microsecond per round, 183,792 rounds take
183.792 ms. The numbers exclude one ideal terminal comparison and 656
diagnostic drain rounds. They measure the quantum schedule. Station
service, classical logic between instructions and real clock closure
would need separate budgets.

| Job | Standard | Fast | Short |
|---|---:|---:|---:|
| Raw direct T | 4,368 | 4,032 | 3,696 |
| Handoff, ordinary or two injected resets | 248,080 | 183,792 | 174,720 |
| Direct T, first batch rejected | 420,224 | 288,288 | 278,320 |
| Two-CNOT conditional T, first batch rejected | 442,960 | 310,688 | 298,592 |
| Reuse, inverse phase and readout | 543,872 | 375,536 | 355,936 |
| Handoff with retry | 449,904 | 324,576 | 310,576 |

The [21 results](walk-lake-program-timing.json) come from the live
Python circuit and decoder. All released the expected answer in these
shots. The four injection and reuse cases use circuit noise at
`p = 2e-6`. The three handoff cases use `p = 3e-5`. The two reset faults
follow the actual XX opening at offsets 0 and 7. For each retry case a
Z on the first T seed gives factory checks 3 then 0. The `retry` case
also flips one controller replica when run in RTL. The software model
has no replicas. The burst and high-noise recordings have time-specific
fault windows and are outside this comparison.

The [timing runner](../php/walk_lake_program_timing.py) reports aborted jobs
without a completion time. Changing the duration changes the sampled
physical gates even at the same seed. These are examples of latency on
the indicated branches, with no estimate of the success probability or
mean time to a good answer.

## Where the savings come from

A clean seed-4 handoff with the same 18-byte program gives the following
breakdown in the simulator. Each row includes the changes above it.
The intermediate rows are development measurements. Only the three
named schedules have installed RTL builds.

| Change | Rounds left | Rounds saved at this step |
|---|---:|---:|
| Standard | 248,080 | |
| Reserve one pitch before T and Y launches | 238,560 | 9,520 |
| Prepare the output of the first factory route directly | 225,232 | 13,328 |
| Run independent preparations and measurements together | 211,456 | 13,776 |
| Share the split wait with the following read (`fast`) | 183,792 | 27,664 |
| Shorten other local split waits (`short`) | 174,720 | 9,072 |

The port opens at rounds 201,376, 140,320 and 135,712 respectively.
After the local operations are ready, the corresponding waits to meet
are just 136, 120 and 380 rounds. Moving CX04 to the second factory
issue reduced the standard time to 242,592 but increased the fast time
to 185,136. The first route it used to overlap has disappeared. The
compiler leaves this CX04 at the port.

### Compiler choices

The [direct T compiler](../php/walk_lake_program.py) can route any
target D0 through D4 to D2, perform the two ZZ measurements and the
conditional X/Y read, and restore the spectators. As with the two-CNOT
version the two highest numbered other wires are disposable. The
meaning of the intermediate records in m0 through m2 changes, so the
caller must opt in. The conditional example retains the two-CNOT path.

Only [reuse](../php/walk_lake_gallery.py) changes bytes, from 56 to 44.
After CX23 and CX34 into fresh zeros, D2 and D4 have the same value
on every computational basis component. The inverse phase can act
on D4 before undoing the two CNOTs. This avoids two routing SWAPs
even on superpositions. On `fast`, direct injection and this placement
together reduce the original job from 416,192 to 375,536 rounds. The
[operator tests](../tests/test_walk_lake_compiler_timing.py) compare
coherent columns with a single global phase and check scratch outputs.

### Installed schedules

* At distance seven a pitch is 16 rounds and a slot is 328. A stationary
  T preparation uses 8 rounds and Y uses 16. Reserve one pitch ending at
  birth, then keep all 328 rounds of walking before use. The Y reader
  retains its existing timing.
* The first binary permutation fixes the uniform superposition on the
  five fresh factory wires. Prepare those outputs directly. Account for
  discrepancies in the output coordinates before the first T. The two
  computer issue opportunities remain, on cold starts, retries and
  prefetched starts.
* The [factory layers](../php/walk_lake_machine.py) read F5 with F1 and
  prepare W2 with F1 when their wire histories permit. Regenerate signed
  measurement columns in the new order.
* On selected local factory joins, the next read is already known and
  the data lane is idle. Let S be the physical split. Keep the paired
  decoder chart until S + 164, sample the joint sign, then walk separately
  for 164 rounds up to the read at S + 328. Previously the read was
  at S + 656. Keep the full 328 rounds after the read. The two issues
  still deliver separate signs.
* Only `short` also reduces the ordinary post-split wait to 164 where
  there is no paired read. Local joints still last 328 rounds. The
  **Bell contact stays at 16 rounds with 328 after it** in all builds.

The [ROM](../php/walk_lake_rom.py) still has 1,024 rows of 136 bits.
Bit 135 marks both halves of a shared wait. The [layer issuer](../rtl/walk_lake_layers.sv)
passes it in bit 95 of an internal operation bus only on eligible short
rows. The [timing logic](../rtl/walk_lake_timing.sv) is shared by the
controller, motion, pins, readout and decoder. The RTL build selects
the matching ROM in its own directory. There are no new host signals.

## Evidence and limits

The local decoder timers are 7, 12, 36 and 108. Delayed links expire
by S + 163, before the earliest joint sign is sampled. A surviving
patch can still have an unresolved history at that point. The schedule
keeps at least 328 rounds from a split to the block's surviving frame
snapshot, and gives retired measurements their full guard. The
[timing checks](../tests/test_walk_lake_fast_timing.py) walk all 544
block combinations at distances 7 and 17 on both schedules with clean
source stand-ins. They check physical spacing, sign times and packet
boundaries. This supports the timing assumptions for the installed
blocks. The [conditional argument](walking-lake-adaptive.md) uses a
longer calendar. In particular an earlier decoder chart change needs
a separate justification for arbitrary unresolved clusters. The short
schedule also changes the spacing of physical switches.

The protected RTL simulations of the five programs, the noisy handoff,
two reset faults and the retry had zero decoder stall clocks with 100
clocks per round. Both retries isolated the upset at tick 2,352 and
delivered fidelity one. The [device tests](../tests/test_walk_lake_timing_rtl.py)
exercise held plans and station replies. The timing runner checks the
compressed gate descriptors throughout each successful RTL job and
samples individual gate grids, including every Bell contact round.

I also repeated the ordinary handoff at seeds 1 through 7 and 15 on
each schedule. All 23 releases had conditional fidelity one. On the
standard run at seed 6, the frame discrepancy 544 (Z on D0 and D4)
cancels a phase in the delivered operation. Its corrected 32 × 32
matrix matches the ideal to within 2 × 10⁻¹⁶ per entry. For this
reason the benchmark scores the complete operation and records the
frame separately.

The remaining `short` handoff at seed 15 stopped before the first factory
check. Three faults on idle D0 reproduced the decoder rejection at
29,094 even with D0 alone and under all three calendars. Two earlier
scheduling trials produced three-fault examples during local ZZ joins.
They reject with either split wait. The [fault replays](../tests/test_walk_lake_timing_witness.py)
check all proper subsets and three drift phases. Translations of the
triples to odd distances 9 through 17 cleared correctly in those tests.
This evidence distinguishes these rejections from a newly shortened
wait. It does not rule out other failures.

## Reproduce

Use the [walking dependencies and Icarus setup](reproduction.md#simulate-a-program).
The first command writes separate binaries under `build/programs-optimized/`.
The second command runs the protected controller with the fast schedule.

~~~sh
python -m php.walk_lake_gallery --optimized
python -m php.walk_lake_pair build/programs-optimized/direct-raw.lake --flyby --timing fast --seed 29 --trace build/fast-raw.json
python -m php.walk_lake_program_timing
python -m php.walk_lake_program_timing --rtl --timing fast short --cases dirRaw carry
python -m tests.check_walk_lake_proof
python -m tests.check_walk_lake_rtl
~~~

To replay the additional handoffs run
`python -m php.walk_lake_program_timing --handoff-seeds 1 2 3 4 5 6 7 15`.
This prints all rows and exits with status 1 on the observed rejection.
The seeds include a known failure and give no unbiased rate estimate.

For a different combination, compile either set of programs and choose
`--timing standard`, `--timing fast` or `--timing short` independently
with `--flyby`. Other layouts retain the standard schedule. The gallery recorder explicitly requests `standard`.
