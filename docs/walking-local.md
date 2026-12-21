# Local decoding and backpressure on the double tape

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

[Factory layout](walking-factory.md) · [Noise model](walking-noise.md) · [Raw counts](walk-wide.json)

**One local decoder can drive the entire 15-to-1 program.** In this experiment
it handles both Pauli sectors, all surgery and injection signs, the Y source,
the outgoing stabilizer corrections and the receiver. It never calls a
minimum-weight matching solver at run time. The rule uses local offers
between detector events and two sweeps of pair exchanges. It still constructs
a pairing. There is no guarantee that the pairing has minimum weight.

I would use this rule for local circuit experiments and keep always-on
minimum-weight matching as the reference. The previous streaming automaton
performs poorly even on walking memory at the higher noise rate. The new
rule closes much of that gap. There is still a measurable penalty, and a
four-fault example rules out extrapolating this fixed search radius to
arbitrarily large codes. The controller and arithmetic cells have RTL.
A routed, integrated decoder remains open.

## Which decoder has a range limit?

**The radius-three cutoff belongs to the offers decoder.** It communicates
only between occupied vertices linked by the compiled candidate paths. A
sequence of intermediate hits can carry information farther, but two isolated
events four edges apart have no link. The streaming automaton instead stores
messages even at vacant sites. Its one-step neighborhood limits speed.
The distance a message can travel grows with elapsed time.

I [replayed the four-fault case](walk-range.json) on both. At step 4 the
events appear at (4, 0) and (8, 0) in the moving decoder coordinates. With
our original clock phase the unfiltered two-layer automaton promotes them
at step 6 and they annihilate at step 11. With five layers they promote a
second time and annihilate at step 15. Both get the sign right.

![Two events interact across empty cells after promotion to a longer-lived layer.](walk-waves.png)

The **prefilter** can independently spoil this recovery. It sees the
endpoint at x = 8 as a singleton next to the right boundary, removes it
and toggles the sign. The remaining event exits left. Deferring singleton
decisions lets both endpoints through. This fixes the example, but it
also lets many more ordinary boundary events into the automaton.

### What the paper's hierarchy does

Selub, Bhardwaj and Lake explicitly [credit Harrington as a precursor](https://arxiv.org/pdf/2609.11457#page=15).
Two constructions matter here.

* [Section 6](https://arxiv.org/pdf/2609.11457#page=54) stacks full-resolution
  copies of the lattice. Surviving defects move up at the same coordinate
  after geometrically increasing times tₖ = t₀ nᵏ. Fresh reports enter at
  the bottom. Small clusters can disappear there without continuously
  disturbing the older activity above. The final memory layer is untimed.
  Our original stack uses (2, ∞) during memory. Its second timer of 4 is
  enabled temporarily for surgery. The [paper's numerical study](https://arxiv.org/pdf/2609.11457#page=76)
  uses (2, 4, 8, 16, ∞) through L = 25 and six layers at L = 31.
* [Section 7](https://arxiv.org/pdf/2609.11457#page=77) also coarsens space.
  A parent covers an n by n group of children. Its slower clock permits
  bounded-speed communication across a larger physical block. Crucially,
  [promotions update the correction frame](https://arxiv.org/pdf/2609.11457#page=84)
  along prescribed paths, even if the promoted charges cancel at the
  parent. This is how the authors fit the hierarchy at constant resource
  density. Our software depth test still uses full resolution at every
  level. The §7 hardware hierarchy is absent.

The [memory analysis](https://arxiv.org/pdf/2609.11457#page=59) gives a
stretched-exponential lifetime at sufficiently low noise with appropriately
chosen parameters. [Theorem 6.3](https://arxiv.org/pdf/2609.11457#page=61)
allows O(log log L) layers for memory. [Section 8.2](https://arxiv.org/pdf/2609.11457#page=95)
uses Θ(log L) and sufficiently separated surgeries. The authors speculate
that one could wait for order L consecutive steps without an absorption
at the temporary top boundary. They leave the smaller-depth surgery
argument open. That stopping condition concerns a specific boundary in
an active decoder. Our existing queue only measures pending work.

The proof is for a family of decoders under stated noise assumptions. It
does not certify a small fixed stack or guarantee correction of every
weight-⌊(d−1)/2⌋ error. The [authors discuss extensions](https://arxiv.org/pdf/2609.11457#page=6)
to rotated codes and circuit noise. Our co-moving geometry, compressed
row coordinate, prefilter and timing all require their own checks.

### Varying the depth on identical records

In [this replay](../php/walk_slices.py) the clock period is one with two
extra movement passes, and messages are copied at the central cut. The
earlier experimental clearing rule is disabled. Both depths receive
30 + 30d empty updates for cleanout, the five-layer budget from the
[authors' memory code](https://github.com/a7b/local-decoders/blob/main/phenomenological/surface_ca.py#L55-L71).
Count a wrong completed trial **or** an unresolved trial as one failure.
The following are total failures over 10,000 of the five-patch WAIT laps
described below, at p = 0.001.

| Input to the automaton | d = 5, two layers | d = 5, five layers | d = 7, two layers | d = 7, five layers |
|---|---:|---:|---:|---:|
| All events | 7,831 | 6,734 | 8,154 | 5,158 |
| Original filter | 1,118 | 1,047 | 2,055 | 1,827 |
| Filter deferring singletons | 3,858 | 2,249 | 4,381 | 1,074 |

The [depth comparison](walk-slices.json) holds our original drift phase
and Algorithm 5 left priority fixed. Of the 1,074 failures, 634 had a
wrong sign and 440 remained unresolved. A [second run](walk-slices-numerical.json)
adopted two additional details of the authors' numerical implementation,
[younger-message priority in timed layers](https://github.com/a7b/local-decoders/blob/main/phenomenological/surface_ca.py#L141-L158)
and [loading the first input before the first drift](https://github.com/a7b/local-decoders/blob/main/phenomenological/surface_ca.py#L279-L316).
With five layers, d = 7 and deferred singletons it gave 1,103 failures.
Matching and refined offers had 34 and 59 respectively on these same
records. The paper's Figure 16 uses a different experiment with L rounds
of phenomenological noise on an unrotated patch. The table does not
estimate that threshold. The five-layer run is a memory diagnostic only.

The [Figure 16 replication](walking-lake.md) tests the authors' exact
memory conventions, then changes the detector geometry, physical noise
and run length separately. It ends by reproducing the ten-sign WAIT
counts above.

## The silent seed error

A missed injection sign and a faulty **released** T state are different
events. A fault confined to one input is exactly what the outer code can
handle. Here is the result of [replaying the specific seed fault](../php/walk_seed_effect.py)
from the [earlier test](walking-noise.md#a-physical-limit-near-the-seed).

* At d = 5 put X on qubit 75 at (67, 1) after four ticks in the first T
  round. The full physical slab has no detection events and only observable
  10 changes. The decoder has no way to know this from that slab.
* In the actual tour, reversing that injection sign shifts the phase on the
  affected odd parity by ±π/2. Up to a global phase the residual operator is
  (I ± iP)/√2, where P is the product of Zs on that rotation's mask.
* Every one of the 15 masks touches at least one of D1 through D4. The I
  term passes the four final X checks. P takes the state to an orthogonal
  check sector. Thus the ideal rest of the factory **rejects with probability
  1/2 and releases a perfect state with probability 1/2**. The five-qubit
  phase calculation and X projection give this result for
  [all 15 positions and both choices of S](walk-seed-effect.json).

A single raw Z flips precisely the nonzero check pattern and is always
rejected. For independent raw Z errors of probability q, [enumerating the
input patterns](../php/walk_distill.py) gives conditional output error
35q³ + O(q⁴) with ideal operations. This formula does not cover faults
that also damage the data, several inputs, the final checks or the output
frame. In the noisy experiment below the injection region is still noisy.

## Can we use the original walking rule throughout?

I tested it on the part that repeats every time the computer waits.
[The memory experiment](../php/walk_memory_ca.py) takes the original
[two-level implementation](../php/walk_ca.py), a finite adaptation of
[Selub, Bhardwaj and Lake, §§6 and 8](https://arxiv.org/pdf/2609.11457#page=100),
and supplies **both** check orientations of each of five moving patches.
Subtract the walking displacement (t, t mod 2), including wraparound,
transpose one sector and reflect the measured direction so absorption on
the right toggles the corresponding sign. Each sector occupies an unjoined
half-strip. The upper level stays untimed during memory. The optional
[filter](../php/walk_inline.py) sees four future slices.

There is a reproducible problem in our finite adaptation. At d = 5, a
single charge at (3, 1) at t = 1 can follow its own copied message back
after an outward drift. It is still present after 80 clocks with no further
inputs. [The regression](../tests/test_walk_offers.py) also tests a variant
that clears directional messages just before each ten-clock drift and
preserves charges and ages. It eliminates all unfinished trials here.
It can also erase useful information. This is a test of our rules and
boundary conditions, with no inference about the paper's threshold.

### Same physical records, 10,000 trials per column

A trial is one complete WAIT lap on five patches with perfect syndrome at
both ends. Any error in the ten logical frame bits counts once. Each row
uses the same Stim record stream, seed 502 in batches of 128. There are no
raw T states, branch decisions or postselection. Give the streaming rule
10(d + 3) extra empty updates after flushing the filter. A trial with a
remaining charge is counted as unresolved and excluded from the wrong count.

| At gate error 0.001 | d = 5 wrong | d = 5 unresolved | d = 7 wrong | d = 7 unresolved |
|---|---:|---:|---:|---:|
| Streaming automaton | 4,204 | 3,627 | 6,671 | 1,483 |
| Filter then automaton | 729 | 389 | 730 | 1,325 |
| Filter, automaton, clear on drift | 882 | 0 | 1,284 | 0 |
| Local offers | 478 | 0 | 116 | 0 |
| Local offers and two exchanges | 329 | 0 | 59 | 0 |
| Always match | 310 | 0 | 34 | 0 |

At d = 7 the refined local rule alone was wrong 34 times, matching alone
9 times and both 25 times. At 0.0001, filtered with clearing made one and
three errors at d = 5 and 7 respectively. Matching and refined offers made
zero observed errors at either distance. No streaming variant was assumed
to handle splits, mixed Y checks or outgoing carries on the strength of
this memory test. [Automaton counts](walk-memory-ca.json) ·
[Paired comparisons](walk-memory-compare.json)

## How the wider local rule works

The [window compiler](../php/walk_faults.py) supplies the same detector
graph and edge priors to each method. A window is one physical lap followed
by the first d reported rounds of the next operation, when present. The
first comparisons incorporate the preceding window's **predicted**
stabilizer corrections. Only the current lap commits. Each path carries
the XOR of its edge labels, giving a 14-bit packet correction and a separate
outgoing stabilizer mask. Apply the packet correction to the measured
byproducts and signs, then update the frame. There is no private syndrome
probe at this interface.

1. **Compile the graph once per geometry and noise model.** Stim decomposes
   a detector error model and PyMatching exposes its graph. Round each
   log-odds cost after multiplying by 32. For each vertex i store the cost
   bᵢ and label of its cheapest path to a boundary. For each nearby pair
   store the cheapest path of at most three graph edges, of cost cᵢⱼ.
   Retain pairs with positive savings gᵢⱼ = bᵢ + bⱼ − cᵢⱼ. These shortest
   paths use no shot data.
2. **Select neighbors.** At an occupied vertex take up to eight occupied
   peers in decreasing savings order. Break ties by smaller cost then lower
   peer ID. Use a link only if both endpoints selected it. Excess neighbors
   lose links. Every event keeps its boundary path.
3. **Exchange offers.** Initialize each directed offer to gᵢⱼ. In eight
   simultaneous steps, take A to be the largest incoming offer at i from
   a peer other than j, or zero if absent. Update i → j with
   floor((old + max(0, gᵢⱼ − A))/2). This discounts a pairing when the
   other end has a good alternative. The hardware uses 12-bit messages.
4. **Vote.** Each free vertex chooses its highest incoming offer from a
   free peer, with ties resolved by the fixed neighbor order. Mutual votes
   form pairs. Remove those endpoints and repeat for three voting passes
   in total, holding the offer values fixed.
5. **Improve.** Across a retained edge i–j joining two different groups,
   propose pairing i with j. Their old partners, if both exist and share
   a retained edge, pair together. Otherwise leftover endpoints return to
   their boundaries. Require a strict increase in total savings. Each group
   chooses its best proposal by increase, new edge savings, then lower
   ordered endpoint IDs. Commit only when both groups agree. Do two
   simultaneous sweeps.
6. **Reduce.** Each pair contributes its path label once, each remaining
   singleton contributes its boundary label. XOR them. The implied chain
   always has the supplied detector syndrome. That property alone gives
   no guarantee about the logical class of the correction.

The [sparse simulator](../php/walk_offers.cpp) skips idle vertices.
[Python integration](../php/walk_offers.py) uses the result for every
operation. Tests disable both PyMatching decode entry points, run an
adaptive job including the optional T controller and replay it from
physical reports. On a separate 12-vertex graph the tests enumerate
all 4,096 syndromes, check incidence and reciprocal mates, and verify
that the exchanges never decrease total savings.

### Where fixed reach fails

For the offers decoder at d = 9, after the fourth step of a walking WAIT, put X on four adjacent
idle data qubits in D0's top row, at x = 7, 9, 11, 13 and y = 1.
The only events are 1640 and 1660. At radius three the two sites cannot
communicate through the empty gap. They choose opposite boundaries and
the correction flips logical bit 0. Another thousand rounds of the same
offer update would have no link to use. At radius four they pair, giving
the correct sign, as does matching. This [circuit regression](../php/walk_range.py)
uses distance 9 only for memory. The full factory uses d = 3, 5, 7.

![Distance 9 example. Radius three joins the hits to opposite boundaries.](walk-range.png)

At d = 7 and p = 0.001, expanding the radius from three to four to five
gave 59, 57 and 58 wrong laps respectively on the same 10,000 trials.
Sixteen live ports gave 57. Doubling both the updates and repair sweeps
gave 91. Shrinking to radius two gave 155. To extend offers, an isolated
charge could send a search through **empty** sites before committing it
to a distant boundary. The streaming decoder already has this capability.
Combining the two would need bounded buffers and a measured service
distribution. [Reach tests](walk-range.json)

## The complete factory

The [sampled programs](../php/walk_wide.py) use the same
[circuit noise model](walking-noise.md#physical-fault-model-and-decoder-interface)
as the [matching runs](walking-noise.json). Each active Clifford, reset
and readout has error probability p. Each occupied idle gets p/10 per
layer, and each raw T independently gets Z with probability 0.001.
Classical logic is reliable. Each trajectory chooses S or DUMP and accepts
or rejects from its own decoded results. An early disagreement can change
the rest of that trajectory. These are comparisons of rates, unlike the
paired memory experiment.

The table uses the same 124 laps and d stationary receiver rounds for all
three methods, with seed 420. The ideal final syndrome is for scoring only.
Each entry gives **accepted states / attempts** and the **mean infidelity
among accepted states** after recovery. These columns isolate decoder
quality from timing. They do not assume a routed processor can meet the
first decision deadline.

| d | p | Always match | Offers | Offers + two exchanges |
|---:|---:|---:|---:|---:|
| 3 | 0.0001 | 828 / 1,000 · 2.72% | 802 / 1,000 · 3.24% | 811 / 1,000 · 2.47% |
| 5 | 0.0001 | 952 / 1,000 · 0 observed | 950 / 1,000 · 0 observed | 952 / 1,000 · 0 observed |
| 7 | 0.0001 | 477 / 500 · 0 observed | 477 / 500 · 0 observed | 477 / 500 · 0 observed |
| 3 | 0.001 | 55 / 1,000 · 43.64% | 56 / 1,000 · 52.68% | 59 / 1,000 · 51.69% |
| 5 | 0.001 | 140 / 1,000 · 43.93% | 79 / 1,000 · 50.00% | 131 / 1,000 · 40.46% |
| 7 | 0.001 | 264 / 500 · 3.79% | 154 / 500 · 16.23% | 217 / 500 · 9.22% |

At d = 7 and higher p, 22 of the 217 local releases were impaired, compared
with 10 of 264 for matching. Some impaired states retain partial overlap
with the target. At this operating point even the matching result has far
more infidelity than the raw phase channel alone. At lower p the zero
counts cannot establish useful distillation gain either. With 952 releases
and zero impairments the one-sided 95% binomial upper limit on impairment
probability is 1 − 0.05^(1/952) ≈ 0.00314, above the raw error rate.

### Why keep two decoders?

If a matcher fits and keeps up, use it on every window. A cheap certified
front end could reduce the average traffic into a **shared** matcher.
The [previous component experiment](walking-noise.md#the-remaining-windows)
sent 3.03% of d = 5 hits at low p and 65.00% at high p. The code masked
full-size vectors, so these are counts of hits, with no demonstrated
speedup. Two stages still need a way to handle a sustained difficult stream.

I also ran the earlier T head with the local rule as its only backup
(`--decoder local-walk`). On the 140-lap d = 5 schedule at p = 0.001,
52 of 15,000 T decisions deferred. Of 24 overrides, 22 changed a correct
wider sign to a wrong one and two fixed a sign. At lower p there was one
deferral and no overrides. The head has fewer observations and its early
answer saves no laps in this schedule. The software experiment allows the
prefix to wait for its incoming carry. The old fixed-offset T-head RTL
would need retiming to do this. Use `--decoder offers` for the single
local rule including exchanges.

## Backpressure while quantum memory keeps walking

Each bar below is a physical lap. The queue length on arrival includes the window in service. The instruction issue decision can see a different occupancy a lap earlier.

![The queue absorbs a burst with 31 feedback waits and 30 queue waits.](walk-queue.png)

The [controller and buffer](../rtl/walk_pressure.sv) take one start bit on
DIN with clock and reset separate. Physical reports and decoder replies are
internal. DOUT sends 1, acceptance, X₀, Z₀ after final commit. A sticky fault
invalidates an overflow or timeout. The default limit is 512 laps.

* A lap takes W = 7(2d + 2) rounds. A window arrives d rounds into the next
  lap. It starts at the later of arrival and the edge after the previous
  commit, so the incoming carry is ready. Eight slots hold pending windows.
  Two more banks handle acquisition. At d = 5 the banks hold 249,620 bits
  including counts and packets.
* At offset W/2 − 6, the master issues the next six-bit internal command.
  Three or more pending jobs stall the ordinary program counter. T and
  CHECK always reserve one wait. The master issues another WAIT or WAIT_OUT
  if the corresponding result is unavailable. After CHECK only D0 remains.
* Only the **last** T wait enables the Y source. When an S or DUMP command
  is issued, it also enables that station in the current wait's final
  pitch. At d = 5, WAIT and WAIT+Y have identical gates and meter taps for
  72 rounds. Issue at offset 36 reaches the farthest station site by 52.
  This leaves 20 rounds of margin. The [timing checks](../php/walk_pressure.py)
  verify these prefixes and delivery times at all three factory distances.

| Assumed service after lookahead, d = 5 | Physical laps | Extra feedback waits | Queue waits | Peak occupancy | Time through handoff at 1 µs/round |
|---|---:|---:|---:|---:|---:|
| 30 rounds | 124 | 0 | 0 | 1 | 10.500 ms |
| 65 rounds | 140 | 16 | 0 | 1 | 11.844 ms |
| 42 normally, 252 on CX0, 126 on T | 185 | 31 | 30 | 3 | 15.624 ms |
| 168 rounds | stopped | 0 | 11 | 8 | Overflow at round 1,349 |

The durations include one startup lap. An accepted patch needs continuing
protection after transfer. At 65 rounds the receiver needs 75 rounds
through the return bits. With those noisy receiver rounds and all 16
additional waits, both methods released 952/1,000 at low p with no observed
impairment. At high p the local rule released 118/1,000 with 34.32% mean
infidelity, matching 140/1,000 with 40.00%. These small, differently
selected sets do not establish a ranking. The burst run with five receiver
rounds released 948/1,000 at low p and 97/1,000 at high p.

**Waiting buys latency. Every WAIT produces another decoding job.** With
one serial worker the sustainable mean service plus turnaround must fit in
84 rounds at d = 5. A slow gate can be followed by cheaper memory laps.
A uniformly slow worker eventually fills the queue. More parallelism
would have to respect the dependence on the preceding carry.

## What the hardware results establish

The [placement model](../php/walk_locality.py) stores detector slices at
their physical check centers, using the last readout for a mixed Y parity.
A link advances one diagonal hop on the cylinder per clock.
[Elementary graph edges](walk-locality.json) span at most four spatial
hops and two rounds in the surveyed d = 3, 5, 7 geometries. Packet XORs
go to the master. Outgoing correction bits can stay near the cut.

For d = 5, [the wider routing audit](walk-routes.json) covers 38 window
templates at both rates, including extra waits. The largest radius-three
links span 11 spatial hops and five time slices. There are up to 11,400
vertices, 379,506 directed candidate links and **120 possible peers**
per vertex even though just eight can be active. Carry XOR trees require
up to eight hops and five bit lanes. The packet tree has depth 42.

Here is one illustrative budget behind the 65-round setting. Launch
directed link j at clock j mod 128. Reserve lanes even for empty sites.
A complete exchange then takes up to 137 transport clocks and **28
parallel 12-bit lanes per direction**, or 336 wires. Budget eight local
clocks per exchange. Use 16 exchanges for occupancy, initial offers, eight
updates and three vote/done pairs. Send live neighbor lists once in 17
words, then budget five exchanges per repair sweep for partner information,
proposals, votes and commit. With parallel cells, candidate scanning and
the final XORs, the estimate is 43 × (137 + 8) + 120 + 42 + 8 = 6,405
clocks. At an assumed 100 internal clocks per surface-code round this
rounds up to 65. It assumes sufficient local memory ports, parallel
lookups and crossbars. This is a demanding wire and area budget. It has
no measured clock frequency.

* [Offer](../rtl/walk_offer.sv) and [exchange](../rtl/walk_exchange.sv)
  cells together map to [1,802 LUT6 and 218 flip-flops](walk-minsum-synth.json)
  per simultaneous hit. This excludes gathering, tables, storage, routing
  and reductions. The alternative min-sum cell in the report is unused.
  [Window tests](../tests/test_walk_minsum_rtl.py) supply those connections
  in a fixture. Both source and mapped cells passed 12,960 clocks each
  over 18 base templates at d = 3 and 5, including 288 sampled and 72
  synthetic windows. They check mates and the packet and carry labels.
* The [d = 5 queue controller](walk-pressure.json) alone maps to 442 LUT6
  and 337 flip-flops. [Pressure tests](../tests/test_walk_pressure.py)
  drive the RTL meter, banks, controller and frames from raw measurements,
  with software decoder replies at the prescribed edges. The 140-lap
  replay checked 1,522,410 detector bits across 11,922 clocks. The 185-lap
  replay checked 2,002,866 bits across 15,679 clocks.

The two tests cover separate interfaces. The full routed datapath,
continuous operation across jobs, a threshold and a fault-tolerance proof
remain open.

## Reproduce

Use Python 3.11+, the [walk packages](../requirements-walk.txt) and a C++17
compiler. Run from the project root. A short recording and blind replay
need no HDL tools.

```sh
python -m php.walk_noisy --decoder offers --raw -d 5 --shots 100 --save build/wide/sample.json
python -m php.walk_blind build/wide/sample.json
python -m php.walk_seed_effect
python -m unittest tests.test_walk_offers
```

The full factory sweep saves the first raw trajectory for each batch.
Omit `--resume` to recompute saved cases. Exact samples may depend on
the platform and Stim build. Compare with the earlier
[matching counts](walking-noise.json).

```sh
python -m php.walk_wide --all --resume
python -m php.walk_memory_ca --save docs/walk-memory-ca.json
python -m php.walk_memory_compare --save docs/walk-memory-compare.json
python -m php.walk_slices --save docs/walk-slices.json
python -m php.walk_slices --numerical --save docs/walk-slices-numerical.json
python -m php.walk_range > docs/walk-range.json
python -m php.walk_blind build/wide/head5-.0001.json build/wide/burst5-.001.json
```

For RTL use Icarus Verilog and vvp, plus Yosys with ABC for mapping.

```sh
python -m php.walk_locality --save docs/walk-locality.json
python -m php.walk_locality -d 5 --shortcuts 2 3 --p .0001 --p .001 --save docs/walk-routes.json
python -m php.walk_pressure --synth --save docs/walk-pressure.json
python -m tests.test_walk_pressure --record build/wide/pace5-.0001.json
python -m tests.test_walk_pressure --record build/wide/burst5-.001.json
python -m php.walk_minsum_synth > docs/walk-minsum-synth.json
python -m tests.test_walk_minsum_rtl --window 3 5 --all-windows --shots 8
python -m tests.test_walk_minsum_rtl --window 3 5 --all-windows --shots 8 --mapped
```
