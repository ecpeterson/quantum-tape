# A four-bank streaming decoder with resident geometry

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

The [distance comparison](walking-distance.md) extends the decoder to five and six banks and adds a third box scale at distance eleven.

[Measurements](walk-resident.json) · [Filter experiments](walking-filter.md) · [Factory RTL](../rtl/walk_stream_factory.sv) · [Build and replay](../php/walk_resident.py) · [Earlier single-engine design](walking-stream.md)

The distance-seven decoder can now run the 35-lap accepted path from a fixed memory image. The controller selects geometry as it issues each command. Four tape sectors process hits concurrently, each with private memory ports for the physical fault lookup and both box sizes. The input to the live factory is still a start pulse and the measured bits.

**Decoding state stays in fixed sectors of the tape.** As the patch moves, each new comparison reaches the sector under it. A short history stays where it was observed. Nearby sectors receive copies of the hits they need to settle competing corrections. The machine never shifts an entire backlog by one column. The frame follows the logical state via packet corrections.

## What is local

The [ring](../rtl/walk_stream_ring.sv) takes 56 periodic horizontal coordinates. From left to right the four sectors own 0–13, 14–27, 28–41 and 42–55. A hit at column 0 also goes to the bank ending at 55. In each stage a home bank forwards its surviving hits exactly once. The next stage makes new copies for its own overlap.

| Stage | Owned width | Extra columns on **each** side | Columns visible to one bank | Lookup latency |
|---|---:|---:|---:|---:|
| Intact physical faults | 14 | 4 | 22 | 4 clocks |
| Radius 2 boxes | 14 | 6 | 26 | 3 clocks |
| Radius 4 boxes | 14 | 12 | 38 | 3 clocks |

Why so much overlap? The [count rule](walking-stream.md#what-overlaps) requires a proposal to win every hit it uses. If a proposal touches a home hit, the bank must also see every direct competitor anywhere on that proposal, including competitors that themselves lose. A chain of more distant wins and losses cannot change those votes.

* Every pair of endpoints in each of the 4,094,067 physical records is at cyclic horizontal distance at most two. A candidate can reach two columns from a home hit and a competitor two more.
* A box spans four aligned cells. From a home cell a proposal reaches at most three cells out, and a competitor another three. Cell widths one and two give six and twelve columns. The geometry table already includes the graph needed to solve each proposal.
* Every bank uses the same global tie order. Only the bank owning the largest detector ID of a physical proposal or the least absolute x coordinate of a box's hits emits its sign. The other banks erase the appropriate copies without emitting a second correction.

This is a spatially distributed **decoder core**. The ingress FIFO, coordinate reader, row distributor, end-of-row synchronization, interstage serialization and packet accumulator are shared. The widest overlap already covers 38 of 56 columns. The current wiring does not demonstrate a nearest-neighbor layout, fixed cost per site as distance grows, or a protected decoder. Its answer feeds the three controller lanes in common.

## How the hardware knows where it is

1. The [compiler](../php/walk_resident_geometry.py) builds tables from the 11 lap geometries and all 13 legal joins in the [accepted program](../php/walk_port_rank.py), plus the initial installation of INIT. It needs no syndrome, seed, or list of expected hits. Both S and DUMP continuations are present.
2. The [directory](../rtl/walk_resident_directory.sv) holds three rolling lap descriptors. The live controller installs the next descriptor at phase 6 on dispatch, using the choice at step 50 or 95. The terminal PARK is implicit. Each descriptor maps job-wide 20-bit detector IDs to 18-bit table indices and a rotating packet lane. Shared comparisons belong to the newer lap. Illegal transitions, use of an expired descriptor or a box reaching a tail before its successor is known raise a sticky fault.
3. For box lookups, the first and last eight comparison rows of a normal 112-row lap use the corresponding joint geometry. The largest box is eight rows across. These small scales have no extra integer graph padding. The two sides of a join can share one table. The signs still go to the appropriate packet.
4. The [store](../rtl/walk_resident_store.sv) has one coordinate read at ingress and 12 independent decoder ports. The [physical table](../php/walk_resident_channels.py) reads a page number, directory entry, slot and word. A word carries up to three 10-bit backward detector offsets, a 14-bit correction and its owner lap. There are 9,442 distinct pages at 220,752 indices, with at most 48 candidates per anchor. The reader stops on padding, allowing for in-flight reads. The [box tables](../php/walk_resident_boxes.py) look up the page and then a group of four answers, selecting the requested one in three clocks total.

## What it cost

One set of physical tables takes 7,716,733 bits. The two box tables together take 8,767,547. [Packing the banks](../php/walk_resident_shards.py) keeps only addresses reachable from a bank's owned region and overlap. A translation table remaps blocks of 64 indices. Blocks can share storage if their live offsets are disjoint. Each bank also deduplicates the pages and words it actually uses.

| Memory payload | Bits |
|---|---:|
| Four complete copies, excluding coordinates | 65,937,120 |
| Four packed banks, including translation | 34,336,776 |
| Shared coordinates | 2,428,272 |
| **Total packed** | **36,765,048** |

That is **4.38 MiB** before FPGA block sizing and port constraints. Of the total, 36,278,552 bits are synchronous table payload and 486,496 bits are combinational address translations. The translation logic is substantial.

| Separately mapped unit, Yosys 0.72 and ABC | LUT6 | Flip-flops | Longest LUT path |
|---|---:|---:|---:|
| Four banks with 16 / 6 / 4 slots per bank | 38,122 | 19,623 | 22 |
| Four banks with 40 / 12 / 6 slots per bank | 91,531 | 41,383 | 22 |
| Shared directory, all 13 ports | 4,280 | 423 | 21 |
| All address translations | 16,735 | 0 | 5 |

Choose one engine size. The last two rows are separate costs for either size. The translations implement the 486,496 bits already included above. These mappings exclude the synchronous memory implementation, remaining memory interface logic, factory controller, meter, receiver and placement. Paths may cross unit boundaries. A clock target needs an integrated timing run.

## What ran

**Live feedback.** [Two RTL replays](../php/walk_resident_live.py) used the smaller engine, 64 clocks per comparison, 3,927 packed report rows and no terminal scoring probe. Six injected faults produced eight hits in one run. Independent readout noise flipped 127 reports and produced 217 hits in the other. Both checked all 35 commits, 15 early decisions, 3,360 seam requests, both frame components and the serial reply **1101** (valid, accept, X=0, Z=1). The testbench checks the expected branch. A divergence fails the replay because it has no recording for the alternative branch. The controller supplies the actual geometry commands.

**Circuit noise.** The [standalone bench](../php/walk_resident_check.py) uses the same prescribed seed-42 continuation as the [central decoder](walking-stream.md), with the extra scoring comparison. The RTL results agree with the batch solver on winning proposals, survivors and packet words, and with the [scheduler](../php/walk_stream_ring.py) on timing and bank reads.

| p | Clocks per row | Hits → after physical → after small → after large | Stall clocks | Minimum selector / packet spare clocks |
|---|---:|---|---:|---:|
| 0.0001 | 64 | 1,418 → 8 → 0 → 0 | 0 | 3,316 / 991 |
| 0.001 | 128 | 13,596 → 774 → 19 → 0 | 0 | 6,420 / 1,631 |

The low trace has the right signs. The high trace still disagrees on selectors 9, 10, 12 and 13. After the first discrepancy the remainder describes only the prescribed continuation. A cleared syndrome and an on-time answer can still give the wrong gate.

**Pressure.** On that high trace the scheduler predicts 93,613 stall clocks at 64 clocks per row and 5,582 at 96. The low trace has zero at 48 and 106 at 32. These runs assume that an input producer can pause. The live quantum circuit continues measuring and invalidates a job on a missed row or overflow. The slot budgets were chosen from these workloads. They carry no general guarantee. The terminating REJECT path still needs a separate flush and cutoff.

## Memory checks

* The [physical audit](../tests/test_walk_resident_channels.py) compared all 10,596,096 RTL words including padding, covering every record.
* The [box audit](../tests/test_walk_resident_boxes.py) checked 29,801,856 offsets in software and 124,800 RTL answers, sampling interiors, joins and lane rotations against the full geometry.
* The [bank audit](../tests/test_walk_resident_shards.py) read back every reachable page in software and issued one RTL lookup with a varying offset at each of 1,411,422 reachable bank and table index pairs. It also checked the physical overlap bound. The [directory test](../tests/test_walk_resident_directory.py) exercises installation and invalid requests.

## Reproduce

Use the [factory dependencies](walking-factory.md#reproduce-the-machine), set [GIDNEY_Y_ZIP](walking-inline.md#reproduce), and install Icarus Verilog. The optional synthesis uses Yosys with ABC. Run from the repository root. Images and simulator logs go under `build/walk-rtl/resident`. Stim samples can vary with version and machine.

```sh
python -m php.walk_resident --synth > docs/walk-resident.json
```

Omit `--synth` to skip logic mapping. To rebuild images and run individual checks separately, use the following commands.

```sh
python -m php.walk_resident_geometry
python -m php.walk_resident_shards
python -m tests.test_walk_resident_directory
python -m php.walk_resident_check
python -m php.walk_resident_live
```

See the [paired experiments](walking-filter.md) for the filter guard, its two-fault regression and the multi-shot accuracy measurements.
