# Sharing the upper decoder at distance 11

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

[RTL results and timing](walk-pool.json) · [Bank loads](walk-pool-pressure.json) · [Nine forced faults](walk-pool-combo.json) · [Distance comparison](walking-distance.md) · [Driver](../php/walk_pool_run.py)

I would use **6 / 3 / 1 / 1 engines**, with 28 / 12 / 12 / 4 hit slots per engine and 24 input rows. The six physical banks keep their 14-column sectors. Each pair of neighbors shares one radius-2 engine. A single radius-4 engine and a single radius-8 engine serve the whole ring. The resulting **11.65 MiB of geometry** saves 42% of the original payload. The busiest targeted example needed 23 rows. The busiest of the 4,096 original noisy jobs needed 14.

This is a design point for the next experiment. The inputs were detector rows and template codes on the prescribed 35-lap path, followed by PARK. Slot counts and clocks are measured separately. Finite traffic samples cannot certify fault tolerance, and the live raw-report processor still runs at distance seven.

## What changed on the tape

Each stage consumes the merged stream from the preceding stage. A detector's column selects its owner and the neighbors that need a copy. A neighbor can use the copy to veto a conflicting proposal. Only the owner contributes the associated output. All engines at a stage synchronize before emitting the next interval. A shared stage can therefore become busy while the physical banks are already working on the next rows.

[The placement](../php/walk_pool.py) changes the number of readers, the address maps and the widths of the buses. The [ring](../php/walk_stream_ring.py) instantiates one arbitration engine per reader. The [directory](../rtl/walk_resident_directory.sv) and [store](../rtl/walk_resident_store.sv) give these readers independent synchronous access. A sole reader uses the original address directly. The [packer](../php/walk_resident_shards.py) retains pages for every legal join, including both S and DUMP. Changing the placement leaves the program, physical fault list, box candidates and priority order fixed.

The physical halo is four columns on each side. At box cell width b and bank width w the halo includes six cells of reach plus up to `b − gcd(w,b)` columns for a split cell. One engine owning the full ring needs no halo. The outer engine formerly had six copies, each covering 14 + 2 × 26 = 66 of the 84 columns. Sharing this level alone cuts its memory from 5.95 MiB to 1.33 MiB.

| Engines from physical through radius 8 | Total engines | Halo on each side | Packed geometry | RTL addresses audited |
|---|---:|---|---:|---:|
| 6 / 6 / 6 / 6 | 24 | 4 / 6 / 12 / 26 | 20.09 MiB | 9,660,818 |
| 6 / 3 / 3 / 1 | 13 | 4 / 6 / 12 / 0 | 13.12 MiB | 5,155,698 |
| 6 / 3 / 1 / 1 | 11 | 4 / 6 / 0 / 0 | 11.65 MiB | 4,385,008 |
| 6 / 1 / 1 / 1 | 9 | 4 / 0 / 0 / 0 | 10.73 MiB | 4,001,013 |

These totals include the coordinate table and the logical bits of the pre-read address translations. The [RTL audit](../tests/test_walk_resident_shards.py) compared every reachable bank and pin pair against the original reader. The packer also read back every word of every reachable page. The totals exclude unused FPGA memory capacity, hit state and the input queue.

## Two ways to run out of space

A hit slot holds a live detector in one engine, including halo copies. An input FIFO row holds a comparison awaiting service. A deeper queue can absorb extra scan time. It cannot make room for another live detector inside a full engine.

For a controlled comparison I used **28 / 12 / 8 / 4 slots, a 12-row FIFO and 64 clocks per comparison** in all four layouts. Each box reader takes three clocks to return a request and the physical readers take four. The following are Icarus results. Numbers in the last four columns are total input stall clocks. The test source can pause, so a nonzero entry signals a problem for an uninterrupted producer.

| Job | Hits entering each stage | 6/6/6/6 | 6/3/3/1 | 6/3/1/1 | 6/1/1/1 |
|---|---|---:|---:|---:|---:|
| Seed 42, p = 0.0001 | 5,352 / 23 / 0 / 0 | 0 | 0 | 0 | 0 |
| Six faults near column 70 | 19 / 11 / 6 / 2 | 0 | 0 | 0 | 0 |
| Six faults across three sectors | 24 / 12 / 0 / 0 | 0 | 0 | 0 | 114 |
| Eight faults across three sectors | 32 / 16 / 0 / 0 | 0 | 0 | 0 | Radius 2 overflow |
| Nine faults near columns 42 and 70 | 31 / 19 / 9 / 2 | 400 | 400 | Radius 4 overflow | Radius 2 overflow |

Each row uses the same input in all four placements. Stage counts come from the complete runs. All completed runs cleared all hits and recovered every sign on these five jobs. Each negative test required the expected stage's overflow flag alone with the directory still healthy. The bench stops at overflow.

* The [original cluster](walk-outer-witness.json) needs the largest scale. Two nearby banks do nearly identical work on the same hits. Sharing cuts box reads from 2,880 to 1,216 with the 6/3/1/1 layout and leaves the timing unchanged.
* The [three-sector bursts](../php/walk_pool_burst.py) put pairs of mechanisms in different 28-column sectors on NARROW rows 23 and 24. With six faults, the three engines each handle four residual hits in parallel. A sole engine serializes the work on all twelve. Adding one more pair in the first sector raises the load to 8 / 4 / 4 or 16 in a sole reader.
* The [two-cluster test](../php/walk_pool_combo.py) adds three mechanisms to the original six. Now the radius-4 work collides as well. Three radius-4 engines peak at 3 / 3 / 6 live slots including copies. One engine needs nine slots. All targeted faults were injected separately and together in Stim on disjoint two-qubit gate locations. Each joint physical mask was zero. These examples test contention, without a minimum-weight claim.

### Sizing the two smallest designs for the two-cluster test

| Engines | Slots per engine | Required FIFO rows in model | Installed rows | RTL stalls | Minimum packet spare |
|---|---|---:|---:|---:|---:|
| 6 / 3 / 1 / 1 | 28 / 12 / 12 / 4 | 23 | 24 | 0 | 624 clocks |
| 6 / 1 / 1 / 1 | 28 / 20 / 12 / 4 | 33 | 34 | 0 | 624 clocks |

Both designs cleared all 31 hits, matched all 36 packet words and left 4,081 clocks before the tightest selector read. The burst arrived early enough for the backlog to drain. Measuring only that packet margin would hide the extra ten rows of buffering. Each extra FIFO slot holds 984 hit bits, a 22-bit starting ID and one end flag.

I also replayed the other four jobs above and holdout jobs 869 and 1908 using the same 24-row, 6/3/1/1 design. All seven runs completed with no backpressure or slot overflow. Every packet matched the batch solver. Job 1908 still had a wrong physical sign, discussed below. Across the experiment there were 31 RTL runs, including three deliberate overflow checks.

## Ordinary noise and the limits of the sample

I reused the [distance experiment](walking-distance.md) with 2,048 jobs at each rate, random seed 77531 and idle noise p/10. The [capacity scan](../php/walk_pool_pressure.cpp) reruns arbitration in each bank, including its own halo. Slot occupancy counts the row in which a winner releases its members. Home survivors agree with the unpartitioned solver in every bank. The intact solver agrees with the original holdout on all 36 packet differences and the counts after each level.

| Gate noise p | Peak slots by stage | Worst FIFO depth | Jobs stalling at depth 12 | Minimum spare clocks, selector / packet |
|---|---|---:|---:|---:|
| 0.00003 | 18 / 8 / 1 / 0 | 10 | 0 | 3,846 / 948 |
| 0.0001 | 25 / 8 / 2 / 0 | 14 | 3 | 3,527 / 416 |

These extrema agree across layouts. Individual traces can differ. At the higher rate the 6/3/1/1 layout changed FIFO demand on seven jobs relative to 6/6/6/6. It reduced upper ROM requests from 8,770,624 to 6,723,136. The physical readers still needed 449,634,706 requests. The overall traffic saving is only 0.45%. The main benefit is the smaller amount of resident memory and replicated logic.

The [event model](../php/walk_pool_timing.cpp) simulates 5,892 offers per job with a ready sink. It accounts for the slowest reader, halo copies, scan conflicts, pipeline drain, serial transfers and simultaneous FIFO pushes and pops. The required depth is the peak row demand with uninterrupted offers. Deadline margins in the table use that uninterrupted schedule and [the +15 packet cutoff](walking-distance.md#when-is-the-previous-packet-safe-to-read). They measure completed intervals. The RTL checker additionally verifies actual changes to the signs and compares every winner, survivor, commit clock, read count and packet with the independent references.

**Physical capacity.** Jobs 869 and 1264 exceed the previous 24-slot physical design. Job 869 reached 25 slots in physical bank zero in RTL. I allowed 28 slots in all four builds. This is empirical headroom.

**Timing and accuracy.** At depth 12, jobs 546, 1780 and 1908 stalled by 58, 38 and 91 clocks in the model. The RTL replay of job 1908 stalled for 91 clocks on lap 14. Changing to depth 14 eliminated the stall with 545 clocks to spare before the tightest packet read. Both versions and the archived batch result disagree with the physical sign by bit 10 on lap 31, the fifteenth T selector. On the prescribed continuation that gives acceptance weight 1/2 and zero accepted infidelity mass. Buffering cannot repair this decoding discrepancy. Once a selector changes, an adaptive processor may execute a different continuation.

**Stress outside this regime.** I also XORed disjoint groups of ten higher-rate jobs. All 204 groups exceeded 28 physical slots, with a peak of 78. With unlimited slots 257 hits entered the outer stage and all resolved. This is a synthetic stress workload. It does not estimate a physical failure probability.

## Logic cost

| Engines | FIFO rows | Ring LUTs | Directory LUTs | Translation LUTs | Sum of LUTs | Flip-flops |
|---|---:|---:|---:|---:|---:|---:|
| 6 / 6 / 6 / 6 | 12 | 126,510 | 8,649 | 85,622 | 220,781 | 64,434 |
| 6 / 3 / 3 / 1 | 12 | 96,933 | 4,854 | 41,540 | 143,327 | 50,057 |
| 6 / 3 / 1 / 1 | 12 | 91,103 | 4,214 | 29,742 | 125,059 | 47,249 |
| 6 / 1 / 1 / 1 | 12 | 82,140 | 3,530 | 18,455 | 104,125 | 43,117 |
| 6 / 3 / 1 / 1 | 24 | 96,519 | 4,214 | 29,742 | 130,475 | 59,973 |
| 6 / 1 / 1 / 1 | 34 | 94,251 | 3,530 | 18,455 | 116,236 | 67,319 |

The first four rows hold slot capacities fixed. The last two use the larger slot counts from the two-cluster test. The fully shared design saves a further 0.91 MiB of geometry and 14,239 LUTs compared with the 24-row design. It uses 7,346 more flip-flops and concentrates all radius-2 traffic at one reader. I favor keeping the three regional readers for their parallel service during bursts and their shorter reach.

These are separate generic LUT6 mappings in Yosys 0.72 and ABC. The ring includes the row FIFO, hit slots, engines, barriers and serializers. The directory and pre-read translations are additional costs. The synchronous geometry arrays and their reader datapaths, live control, communications and routing are outside these maps. The translation bits in the memory totals describe the same address functions mapped here to LUTs.

The translation estimate is sensitive to mapping. A joint default ABC run for the 6/3/3/1 address tables timed out at 600 seconds. For the table I mapped each independent reader with the same ABC script (`strash` then `if -K 6`) and charged every instance. For comparison, the default joint script on the six physical translations alone produced 30,238 LUTs versus 18,455 in the separate maps. The sums are useful for comparing placements under one recipe. They are preliminary FPGA area estimates.

The ring's longest combinational path was 32 LUTs in all these maps. A clock rate cannot be inferred from this count. The design still has a shared distributor and a barrier at each stage. For larger rings I would grow the number of regional engines at the lower scales. The data here gives no basis for feeding an arbitrarily long tape into a fixed number of readers or assuming constant wire delay.

## Reproduce

Start from the [distance build prerequisites](walking-distance.md#reproduce). These commands use a C++17 compiler, Stim, Icarus Verilog and optionally Yosys with ABC. The outputs here were assembled from the component runs. The driver uses the compiled radius-eight image and holdout, with separate directories for the new banks.

```sh
python -m php.walk_distance -d 11 --outer --audit --out build/d11.json
python -m php.walk_pool_pressure
python -m php.walk_pool_burst
python -m php.walk_pool_combo > docs/walk-pool-combo.json
python -m php.walk_pool_run --workers 3 --audit --synth
python -m unittest tests.test_walk_pool tests.test_walk_pool_pressure tests.test_walk_stream_ring tests.test_walk_resident_shards
```

Skip the first step if the full source image already exists. Set `--source` for a different source directory in both pool drivers. The default build location is `build/walk-rtl/pool`. Omit `--synth` for just the functional checks and `--audit` to skip the exhaustive hardware memory comparison. The holdout indices refer to the archived samples, with zero-based indexing. Other Stim builds can produce different samples.
