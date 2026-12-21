# The walking decoder at distances 7, 9 and 11

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

[Measurements](walk-distance.json) · [Build and replay](../php/walk_distance.py) · [Six forced faults](walk-outer-witness.json) · [How the banks work](walking-resident.md) · [Filter comparison](walking-filter.md)

The decoder runs in RTL at all three distances on a prescribed 35-lap factory path. I kept each bank 14 columns wide and added a bank at each distance increase. The count rule and default physical filter stayed the same. At distance 11 I also added a third box scale and exercised it on a burst across a bank boundary.

The main cost is geometry memory. In the six-bank build with the extra scale, each bank sees 66 of the 84 columns at that scale. The [follow-up experiment](walking-pool.md) reduces geometry from 20.09 to 11.65 MiB by sharing engines and measures slot and FIFO demand across the original jobs. Two of the noisy draws exceed the original 24 physical slots.

## What changes with distance

A pitch is \(2(d+1)\) comparisons. Seven pitches make a lap. At half the horizontal resolution of the doubled lab coordinates the ring has \(7(d+1)\) columns. The path includes 35 laps, d PARK comparisons and one terminal probe for scoring. The [source](../php/walk_source.py) now uses the [local Y rule](walking-y-scaling.md) above distance seven. The logical instructions and the 14 signs per packet stay fixed.

| Quantity | d = 7 | d = 9 | d = 11 |
|---|---:|---:|---:|
| Comparisons per lap | 112 | 140 | 168 |
| Columns / banks | 56 / 4 | 70 / 5 | 84 / 6 |
| Comparison rows including scoring | 3,928 | 4,910 | 5,892 |
| Detector IDs on the recorded path | 956,088 | 1,991,800 | 3,585,180 |
| Widest detector row, bits | 400 | 660 | 984 |
| Bits for global ID / time / coordinate | 20 / 12 / 6 | 21 / 13 / 7 | 22 / 13 / 7 |
| Bits for memory index / lap size / backward offset | 18 / 15 / 10 | 19 / 16 / 11 | 20 / 17 / 11 |
| Physical fault records | 4,094,067 | 8,935,095 | 16,569,539 |
| Packed memory with radii 2 and 4 | 4.38 MiB | 8.04 MiB | 13.82 MiB |

[The compiler](../php/walk_resident_geometry.py) sizes addresses for either S or DUMP at every branch. It regenerates the physical signatures, signed paths, lane rotations and tables at all 13 joins. The [ring generator](../php/walk_stream_ring.py) and [RTL](../rtl/walk_stream_ring.sv) replicate the engines. Width matters inside a bank too. For example, the arbitration key includes the detector ID or the entire center coordinate and time. Truncating it can change which correction wins.

In all three images a single physical mechanism still has at most four hits and reaches at most two comparisons or columns across. The largest page still has 48 candidates. Thus the four-column overlap on either side of each physical bank suffices. The larger maximum backward offsets, 692, 1,156 and 1,723 detector IDs, come from having more detectors per row.

The memory figures count the actual payload in the packed banks, their index translations and the shared coordinate table. They exclude FPGA allocation overhead, hit slots, queues and the controller. The old distance-seven synthesis estimates do not give a clock frequency for the larger implementations.

## One RTL replay at each distance

I fed the decoder the same sequence of logical operations with distances changed, using independent physical circuit draws at gate rate \(10^{-4}\), idle rate \(10^{-5}\), seed 42. The bench takes detector rows and template commands. Its ROMs are resident throughout the run. [The checker](../php/walk_resident_check.py) compares the winning proposals, surviving IDs, packet words and bank read counts with an independent batch solver and cycle model. The faster multi-shot decoder also agrees on each stage's forwarded count and all 36 packet differences, including PARK.

| d | Per-bank slots, physical / small / large | Hits → after physical → after radius 2 → after radius 4 | Min. selector / packet spare clocks |
|---|---|---|---:|
| 7 | 16 / 6 / 4 | 1,418 → 8 → 0 → 0 | 3,316 / 991 |
| 9 | 20 / 6 / 4 | 2,960 → 18 → 0 → 0 | 4,685 / 978 |
| 11 | 24 / 6 / 4 | 5,352 → 23 → 0 → 0 | 6,022 / 961 |

All three RTL runs produced the right signs with **zero stalls at 64 clocks per comparison** and an eight-row FIFO. The model predicts 121 stall clocks on the distance-eleven trace at 48 clocks per comparison. These results describe the selected traces. The slots are finite and the clock counts do not establish timing closure.

The selector is sampled one pitch plus three comparisons before the next lap. The base build uses a full-packet read 49 comparisons after the lap boundary. I checked these times against decoder releases and actual sign changes. The [live raw-report controller](walking-stream.md) remains at distance seven. The larger runs test proposed deadlines offline, including a terminal scoring probe. They do not show an adaptive controller taking a different branch after a bad selector.

## How much does the larger code help?

I scored 2,048 noisy factory trajectories at each distance and each of two rates. These are 12,288 distinct jobs. The [batch decoder](../php/walk_filter_sweep.cpp) uses the resident tables and unlimited hit slots. Each filter variant at a given distance sees the same shots. Draws at different distances have different fault locations. The counts below use the default filter, with no extra raw-state error channel.

| p | d | Nonzero reduced signature | Compatible with one T input | Outside those classes | Selector differs | Positive accepted loss |
|---|---:|---:|---:|---:|---:|---:|
| 0.00003 | 7 | 19 | 15 | 4 | 12 | 2 |
| 0.00003 | 9 | 7 | 6 | 1 | 7 | 0 |
| 0.00003 | 11 | 3 | 3 | 0 | 6 | 0 |
| 0.0001 | 7 | 99 | 69 | 30 | 55 | 18 |
| 0.0001 | 9 | 38 | 34 | 4 | 37 | 2 |
| 0.0001 | 11 | 37 | 34 | 3 | 28 | 2 |

Every job finished at both rates. The two middle columns partition the nonzero signatures. A selector disagreement is measured before removing equivalent frame conventions, so that column may exceed the reduced count. A job contributes positive accepted loss when its exact logical acceptance weight times its infidelity is positive. The weight can be fractional. See the [metric definitions](walking-filter.md#paired-jobs-at-five-noise-levels).

The apparent plateau at 38 and 37 is informative. In **34 jobs at each distance** the reduced signature agrees with a wrong selector, a parity phase, or both at a single T input. I enumerated the 15 possible inputs and these three error choices using the [logical propagation and quotient](../php/walk_factory_theory.py). This is a test for membership in the union of the \(G_i\) in the [proof](walking-box-decoder.md#what-the-circuit-proof-supplies). Several faults elsewhere could produce the same signature. The classification cannot locate a physical fault. None of the compatible cases in this sample contributed accepted loss.

At \(10^{-4}\) the count outside these classes falls from 30 to 4 to 3. There is little statistical leverage in the last step. The same is true of the two positive-loss jobs at each larger distance. These numbers support investigating suppression further. They do not establish a threshold or a distance exponent. Once the decoder would change a selector, scoring the rest of this fixed path is a diagnostic. Actual adaptive yield remains unmeasured.

**Filter choice.** Deferring nearby singletons reduced 99 nonzero signatures to 77 at distance seven. It changed 38 to 45 at nine and 37 to 43 at eleven. In the latter two runs it introduced seven and six discrepancies respectively and rescued none at this rate. I kept the guard off.

## A burst that needs the third scale

Radius 8 uses four-column cells and 16-row cores with one extra row of graph padding on each side. The ring must tile in four-column units. Distance nine has 70 columns and needs a remapping to do this. Distance eleven's 84 columns work directly. A 14-column bank boundary can split a cell in half. The six-cell overlap for an entire proposal and its direct competitors costs 24 columns on either side, plus two for the split. That gives **26 columns per side** and raises the total memory payload to **20.09 MiB**. The [bank audit](../tests/test_walk_resident_shards.py) checked 9,660,818 reachable bank and table-index pairs in RTL for this image.

None of the 4,096 sampled distance-eleven jobs needed radius 8. On both filter variants all 8,192 outputs agreed word for word with the two-scale run. To test the new level I searched for a local burst, reduced it to six mechanisms and [forced them through Stim](../php/walk_outer_witness.py), individually and jointly. The [certificate](walk-outer-witness.json) identifies six two-qubit fault sites on 12 distinct wires during the first NARROW lap. Their hits straddle x = 70. The true packet mask is zero. This is a targeted test with a clean remainder, without a claim of minimum fault weight.

| Stage | Hits remaining | Winning corrections |
|---|---:|---:|
| Input | 19 | — |
| Physical mechanisms | 11 | 2 |
| Radius 2 | 6 | 1 |
| Radius 4 | 2 | 1 |
| Radius 8 | 0 | 1 |

Both RTL runs restored the correct packet. The per-bank slot capacities were 20, 12, 8 and 4. At 64 clocks per comparison the **eight-row FIFO stalled for 215 clocks**. A **twelve-row FIFO eliminated the stalls** on the same input. The first run lets the producer pause. A live quantum circuit that cannot pause would miss data with that buffer.

### When is the previous packet safe to read?

I initially waited for all 20 next-lap rows reserved for joint geometry. With the larger FIFO that rule missed the first proposed read at +80 by 191 clocks. Moving the read to +96 left 833 spare clocks. Examining the signs gives a better answer.

The [ROM check](../php/walk_resident_geometry.py) inspects the previous-packet bits at every address and offset, including all 13 joins. With the shared comparison numbered zero, the latest contributing rows are **0, 3, 7 and 15** for the four stages. A radius-eight core aligned to a four-row grid that includes row +16 can start no earlier than +4. Its padded graph reaches only to +3, already beyond the previous packet. Earlier tentative cell lifts lie within that region. A winning proposal commits by the retirement of its earliest hit.

Waiting through the cell containing +15 is therefore enough for this image. With the **original +80 read**, the buffered run left **858 clocks** before the tightest packet deadline and 4,081 before the tightest selector deadline. These comparisons use the same timestamped RTL trace. A future live receiver must check completion in each level's cell units and account for real PARK termination.

## Reproduce

Use the [walking dependencies](walking-factory.md#reproduce-the-machine), a C++17 compiler and Icarus Verilog. Run from the repository root. The [Y archive](walking-inline.md#reproduce) is useful for independently checking the local source generator. The distance runs use Stim 1.16.0. Different builds or SIMD widths can change random samples.

```sh
python -m php.walk_outer_witness > docs/walk-outer-witness.json
python -m php.walk_distance --outer --audit
```

The second command builds all three distances, adds the extra distance-eleven hierarchy and writes `docs/walk-distance.json`. The full run involves millions of ROM reads, multiple simulated jobs and several gigabytes of temporary data. The checked-in results were collected from the component runs. For a smaller run use `python -m php.walk_distance -d 9 --out build/d9.json`. The flags `--reuse-images` and `--reuse-samples` reuse files from a prior run in the same build directory. The default is `build/walk-rtl/distance`.

The [regression tests](../tests/test_walk_distance.py) include a deliberately late sign, a sign in the last offset of a dictionary page and a classification check. The [ring tests](../tests/test_walk_stream_ring.py) exercise wraparound and split cells beyond the old 12-bit time range.
