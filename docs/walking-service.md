# Clocking the revised walking decoder

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

[RTL measurements](walk-service-rtl.json) · [1,000 simulated jobs](walk-service-trials.json) · [Distance limits](#what-scales-with-distance)

The [moving hierarchy experiment](walking-hierarchy.md) separates the cost of computing a detector row from the number of updates a defect survives. It uses a different decoder on a closed memory.

**At distance seven I would budget 64 waiting rows and 300 decoder clocks per comparison for the next high-noise prototype.** This combination kept up in all 500 modeled jobs at gate noise 0.001. The slowest needed 276 clocks per comparison. At 250 clocks the same queue occasionally ran out of time, averaging half an extra comparison period per factory job. At gate noise 0.0001 even eight waiting rows and 150 clocks sufficed in all 500 jobs.

These are clock counts. A one-microsecond comparison period would require 300 MHz for the first budget. We have no measured maximum frequency for this circuit. Its memory and interconnect costs are substantial. A hold stretches a recorded trajectory without additional measurements. A live quantum processor keeps accumulating errors and would need a protected wait operation or enough classical headroom to keep clocking.

## The complete RTL experiment

[Processor](../rtl/walk_reconsider_processor.sv) · [Decoder](../rtl/walk_reconsider.sv.in) · [Six-hit circuit](../rtl/walk_six.sv) · [Testbench](../rtl/walk_reconsider_bench.sv) · [Recording verifier](../php/walk_reconsider_bench.py)

A single DIN pulse starts the [resident 15-to-1 program](walking-dual.md). The controller executes 124 laps with both directions of CNOT, SWAPs, injections, Y preparation, adaptive S or discard, the final checks and release or rejection. The measurement device is represented by a simulated physical tape. The selected hardware template determines which measurements to read. The SystemVerilog processor forms the detection events, decodes them, updates the X and Z frames, chooses the gates and serializes the response. It receives no reference signs, precomputed decisions or decoder answers.

All issue times, detector rows, raw and corrected packets, frames, choices, checks and output bits agreed with the independently recorded trajectory. The same recording can be reused at different service budgets as long as the physical choices stay identical. A changed branch would need a new noisy simulation.

At d = 7 the width W is 112 comparison periods. The reference job occupies 14,116 periods including startup and return. There are 13,895 decoder rows, including seven real PARK rows after release or seven empty drain rows after rejection. Occupied idles depolarize at p/10 per physical layer. The independent additional raw T seed Z probability is 0.001.

| Raw recording | Hits | Mean clocks/row | 99th percentile | Peak | Clocks/row needed with 8 waiting | With 64 waiting | Return |
|---|---:|---:|---:|---:|---:|---:|---|
| p = 0.001, seed 41271 | 48,452 | 199.27 | 979 | 2,056 | 527 | 231 | 1110 |
| p = 0.001, seed 41270 | 48,419 | 198.66 | 975 | 1,918 | 437 | 237 | 1000 |
| p = 0.0001, seed 821 | 4,950 | 9.82 | 98 | 483 | 54 | 15 | 1111 |

Return bits are completion, acceptance, X₀ and Z₀. The limits come from an exact queue calculation on measured row counts. Seven complete HDL replays checked the following operating points.

| Recording | Fast clocks/period | Waiting capacity | Peak waiting | Slow edges postponed | Extra periods |
|---|---:|---:|---:|---:|---:|
| 41271 | 250 | 8 | 8 | 363 | 596 |
| 41270 | 250 | 8 | 8 | 378 | 581 |
| 821 | 250 | 8 | 1 | 0 | 0 |
| 41271 | 250 | 64 | 43 | 0 | 0 |
| 41270 | 250 | 64 | 33 | 0 | 0 |
| 41270 | 237 | 64 | 58 | 0 | 0 |
| 41270 | 236 | 64 | 59 | 1 | 1 |

For seed 41270 at 236 clocks the missing 234 fast ticks were needed for a **packet deadline**. Five FIFO entries were still available. That is the point at which buffering alone stops helping. The 250-clock, 64-row replay of that recording ran every fast edge, including idle ones. The other runs skip idle fast edges in the simulator once all transfers have settled.

Comparing eight with 64 waiting rows keeps the measured service sequence fixed. A free-running backlog can exceed the actual queue use under holds.

## What the decoder does on each row

The [compiler](../php/walk_reconsider_rtl.py) takes the static signed detector graph of the [revised software rule](walking-failures.md) with compressed weights. It covers all 18 transitions of the one-wait resident program. Its lookup tables contain possible partners, costs, exits and Pauli masks. They are independent of the measurement tape.

* Keep d + 1 rows of unresolved occupancy. Start at the hits about to expire. For each hit, inspect up to 16 static candidates per ROM read in the decoder's priority order. Retain the first eight occupied ports. Visit their endpoints until no new ones appear. This finds every reciprocal component that can affect a retiring hit. A port truncated at one end cannot support a pair.
* Rebuild the reciprocal connections. If every vertex has at most one partner, the pairs are already determined. Otherwise run eight synchronous damped message updates using two banks, three mutual-choice passes and two simultaneous partner-exchange sweeps. The implementation processes vertices in sequence while preserving the simultaneous update semantics.
* For isolated reciprocal groups of three through six hits, a nine-clock dynamic program evaluates the 76 possible partial matchings via 21 subset states, retaining the incumbent on ties. The timing includes separate costs for finding a group and loading the matrix. Larger groups retain the message result.
* Commit only pairs touching the oldest row and boundary routes for its remaining hits. Remove younger partners consumed by that commitment. Keep every other hit available for reconsideration. A 28-bit accumulator holds two consecutive correction packets across handoffs.

The 41271 recording spent 1,132,869 fast clocks gathering the graph, 842,286 updating messages and voting, 468,010 on exchanges, 277,964 on small groups and 47,755 on committing and finishing. It called the exact solver 6,659 times. Graph gathering is the largest single cost. Improving how the hardware reads candidate lists looks more promising than shrinking the six-hit solver.

There are two separate capacities. **FIFO depth** measures waiting rows and excludes the one in service. One entry at d = 7 holds 576 detector bits plus 20 bits recording both opcodes and the row index. A 64-row queue costs 38,144 bits. **Vertex capacity** bounds the working graph for an individual row. The prototype has 64 entries. An overflow latches a fault and suppresses the reply. Waiting cannot repair an overflow. The highest observed working set across the 1,000 jobs was 56.

## Clocks and backpressure

[Pressure calculation](../php/walk_reconsider_pressure.py) · [Measured clocks and limiting intervals](walk-service-rtl.json)

Both clocks are synchronous with a defined phase relationship. The surrounding scheduler checks the internal hold line before advancing the comparison clock. Fast service continues during holds. Empty-queue bypass lets a new row start immediately. A simultaneous dequeue can release space even with a full queue. The FIFO captures the operation already issued at row arrival, so late service cannot see a future successor too early.

A lap's 14-bit correction depends on the first d rows of its successor. The frame logic commits it at offset W/2 − 7. It must be captured by offset W/2 − 8. At d = 7 the last input arrives at offset 6, leaving 42 comparison periods through capture at offset 48. The dependent instruction issues at 50. The two reasons to hold are a full queue that cannot take the next row and a missing packet at its capture edge.

For fixed cadence let B be the number of fast clocks per period, sᵢ the measured service cost and Fᵢ the completion time relative to the first arrival. Then Fᵢ = max(iB, Fᵢ₋₁) + sᵢ, starting with F₋₁ = 0. For Q waiting slots, row i must finish before or at arrival i + Q + 1 if that arrival exists. The packet-producing rows also have individual deadlines. The timing analysis finds the smallest integer B satisfying both. For elastic service it postpones only an edge that cannot advance. The bench checks the position and duration of every hold. Integer-period pauses model the tested interface. The analysis also reports single-fast-tick stretching as a separate lower cost.

## How much margin across jobs?

[Work counter](../php/walk_service.inc) · [Blind cross-check](../php/walk_reconsider_clock.py) · [Batch queue calculations](../php/walk_service_trials.py) · [Results](walk-service-trials.json)

For more samples I counted the operations of the RTL state machine using the occupied ports in the native decoder. This counter reproduced both the clock count and the number of vertices on **all 41,685 rows** of the three recordings, including empty rows, mixed-basis source handoffs and receiver or flush. The following estimates use 500 further circuit-level jobs per noise rate with the native counter. They are model results. Zero observed stalls gives no guarantee on future jobs.

| Gate p | Waiting rows | Fast clocks/period | Jobs with a hold | Mean extra periods/job | Largest delay in a job |
|---:|---:|---:|---:|---:|---:|
| 0.001 | 8 | 250 | 500 / 500 | 481.984 | 680 |
| 0.001 | 32 | 250 | 357 / 500 | 8.516 | 76 |
| 0.001 | 64 | 200 | 500 / 500 | 323.912 | 783 |
| 0.001 | 64 | 250 | 36 / 500 | 0.502 | 31 |
| 0.001 | 64 | 300 | 0 / 500 | 0 | 0 |
| 0.0001 | 8 | 100 | 30 / 500 | 0.114 | 6 |
| 0.0001 | 8 | 250 | 0 / 500 | 0 | 0 |

For the high-noise jobs, the mean row cost was 195.13 clocks. With 64 waiting rows, the minimum sustainable budgets for these finite jobs had median 230, 95th percentile 255, 99th percentile 268 and maximum 276. With an unbounded queue the same values were 230, 254, 267 and 276. At 250 clocks per period, 35 of the 36 jobs that needed a hold had a packet-limited pause. Extra FIFO space offers very little further upside. At the low noise rate the mean cost was 9.72 clocks and the largest required budget for an eight-row queue was 147.

There is another constraint beyond decoder timing. The high-noise study produced 207 unit-fidelity outputs among 222 accepted jobs, with 6.31% mean accepted infidelity. At the lower rate all 474 accepted jobs scored unit fidelity. No errors were added for stretching the clock in either case. A practical design should keep comparisons running continuously. An occasional delay in issuing a dependent instruction would require a noisy wait with its own syndrome stream. We have yet to simulate that extension to the schedule.

## What scales with distance?

[Physical fault experiment](../php/walk_reconsider_range.py) · [Positions, signatures, signs and subset checks](walk-reconsider-range.json)

There are three different numbers in play.

* **Three faults** is the target correction order for d = 7. For odd distance d the usual target is (d−1)/2. This assumes the circuit preserves the relevant distance and the decoder can make use of it.
* **Three links** is the candidate search radius on the spacetime detector graph. This is independent of the width of the factory's logical routing lanes.
* **Six hits** is a convenient size for the exact optimization because three single-sector error edges have at most six endpoints. Several endpoints can cancel. Mixed-sector circuit faults need not obey that counting rule.

A small example distinguishes them. Insert X faults at four consecutive occupied idle sites in the moving output WAIT after round 18 at d = 9. The four edges share their interior endpoints, leaving only **two** detections. The physical error has trivial X₀ sign. The indicated lengths are detector-graph distances.

~~~text
left boundary     hit A                     hit B       right boundary
     |---- 2 -------●========== 4 ============●------ 3 ------|
     |<-- exit -----'                         '---- exit ---->|
~~~

The two hits have the same age. At radius three each is an isolated singleton, so both are sent to their nearest boundaries. The correction together with the actual error spans the logical string. There is no competing pair for the exact solver to consider. This fails even with the full d rows of lookahead, no port truncation, a quiet continuation and ample classical time.

| Physical X faults | Tested distances | Radius 3 | Radius 4 | Matching |
|---:|---|---|---|---|
| 4 | 9, 11, 13 | Wrong X₀ | Correct | Correct |
| 5 | 11, 13 | Wrong X₀ | Wrong X₀ | Correct |

The tests used the actual WAIT_OUT to ACCEPT circuit in software, with an independent destructive readout check on an ordinary moving patch. All proper subsets of the four-fault example passed at radius three. All proper subsets of the five-fault example passed at radius four. These are finite witnesses of a decoder limitation. They do not determine a stochastic threshold.

**My expectation is that the short-range rule will remain useful as a filter.** As a complete decoder it has no mechanism for connecting separated hits once their distance exceeds the compiled radius. A natural extension would let unresolved hits search farther before committing to a boundary. In the simple chain above even a pair at distance four is cheaper in link count than the two exits combined. A scalable version should also pass tentative local pairings up for revision. The [earlier experiment](walking-failures.md) showed what happens when the upper layer receives only the leftovers.

## Checks and hardware costs

The [dense and sparse stress runs](walk-reconsider-stress.json) exercised all 18 transitions on 4,494 synthetic comparison rows. After each row the live occupancy, both packet registers, validity and held response agreed with the native reference. Two separate over-capacity tests correctly latched failure. The [six-hit unit tests](../tests/test_walk_six.py) cover 3,091 matrices including ties and incumbent retention.

The compiled tables contain 334 distinct row layouts, 82,879 site records and 218,195 lines of 16 routes each. The three ROMs total 190,044,940 bits, about 22.7 MiB. A route read is 848 bits wide. This is a direct prototype with large lookup tables and a shared sparse working memory. Although its candidate edges are local, it does not demonstrate nearest-neighbor physical placement of the classical circuitry.

The [Yosys check](walk-reconsider-synth.json) lowered the decoder and six-hit solver while treating these three ROMs as black boxes. With the actual ROM contents reconnected, the coarse netlist agreed with the RTL across 11,738 simulated clocks. Before physical mapping it has 11,720 standalone flip-flop bits and 75,327 memory bits with 198 logical reads and 55 writes across the inferred memories. The peer table alone has 98 logical read ports. These numbers exclude the controller and FIFO. Memory banking, multiplexers and pipelining could change the measured cycle budgets. This is the main outstanding hardware risk.

## Reproduction

After running `python -m php.walk_service_bundle` below, extract the generated `build/reconsider-rtl.zip` into a fresh directory. Run `sh verify.sh` with Icarus Verilog installed to check three recordings with eight waiting slots. Run `sh verify.sh 64` for the two noisy tapes at depth 64. The script compares all service counts, holds, issues, commits and replies after simulation.

For regeneration in the project root, use requirements-walk.txt, a C++17 compiler, Icarus Verilog and vvp. The following commands use Bash. Optional synthesis requires Yosys or YoWASP Yosys.

~~~sh
r=build/walk-rtl/reconsider7
f=build/failure
python -m php.walk_reconsider_rtl -d 7 --out "$r"
for spec in 'bounded7 41271 .001' 'reject7 41270 .001' 'quiet7 821 .0001'
do
  read -r name seed probability <<< "$spec"
  python -m php.walk_noisy --decoder reconsider --six --bounded -d 7 --shots 1 \
    --raw --raw-p .001 --p "$probability" --seed "$seed" --save "$f/$name.json"
done
python -m php.walk_reconsider_bench "$f"/{bounded7,reject7,quiet7}.json --out "$r"
python -m php.walk_reconsider_bench "$f"/{bounded7,reject7}.json --out "$r" --waiting 64 --suffix=-64-250
for b in 236 237
do
  python -m php.walk_reconsider_bench "$f/reject7.json" --out "$r" --waiting 64 --budget "$b" --suffix="-64-$b"
done
python -m php.walk_service_bundle
python -m php.walk_reconsider_clock --check "$f"/{bounded7,reject7,quiet7}.json --rtl "$r" --out "$r/clock-check.json"
python -m php.walk_reconsider_clock --out "$r/high.npz"
python -m php.walk_reconsider_clock --seed 15700 --p .0001 --out "$r/low.npz"
python -m php.walk_service_trials "$r"/{high,low}.npz
python -m php.walk_reconsider_range
python -m php.walk_reconsider_stress "$r"
python -m php.walk_reconsider_synth "$r"
python -m unittest tests.test_walk_reconsider_rtl tests.test_walk_reconsider_pressure tests.test_walk_reconsider_range tests.test_walk_reconsider_stress tests.test_walk_six tests.test_walk_service_records
~~~

Use `--full-clocks` with the benchmark to retain idle edges. Rebuild ROMs if changing the graph compiler. The distances 9, 11 and 13 are supported by the separate output-memory experiment. This resident RTL compiler targets distances 5 and 7.
