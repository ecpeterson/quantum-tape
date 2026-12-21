# Why the walking factory failed at higher noise

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

The [RTL follow-up](walking-service.md) now implements the revised rule and measures its service time. It also tests what breaks beyond distance seven.

[Original processor and noise model](walking-dual.md) · [Decoder](../php/walk_reconsider.py) · [Local arithmetic](../php/walk_offers.cpp)

**The first decoder made too many irreversible choices before nearby detections could compete for partners.** In a controlled distance-seven walking experiment, even an offline matcher given *all* the hits left over by the front end changed zero of the 463 failures. Letting the local rule reconsider recent choices until their deadline cut this to 18. Matching the original hits gave 10.

The change also helped the whole 124-lap factory. It uses the same quantum gates, occupied idles, clocks, one-bit start, wait laps and 14-bit correction packets. This study uses a software implementation. The original full decoder RTL remains available for comparison.

**[Fresh comparison](walk-reconsider-confirmation.json)** · 500 paired jobs per decoder at d = 7 and p = 0.001, seed 41821. The local design was fixed before running this batch.

| Decoder | Perfect outputs | Accepted | Mean accepted infidelity |
|---|---:|---:|---:|
| Original rolling | 12 | 28 | 39.29% |
| Reconsider with small groups and compressed weights | **204** | **224** | **8.26%** |
| Always-on matching | 242 | 253 | 3.95% |

The revised rule recovered 197 perfect outcomes missed by the original and lost five. It agreed with matching on all 15 S choices and the release decision for 347 jobs. Matching recovered 53 perfect outcomes the revised rule missed and lost 15. These high-noise results support changing the local rule, while the substantial infidelity still limits the factory.

## Two opposite boundary exits

Three X⊗I faults on distinct CNOTs at physical tick 298 in a five-slot WAIT give three adjacent links on D0. The two shared endpoints cancel. In co-moving coordinates the remaining hits are at (2,2) and (5,5), both in comparison round 50.

* At round 52 the original front sees a two-link path from each hit to its nearer boundary. It sends them to opposite boundaries, flipping X₀. Nothing reaches the upper decoder.
* At round 57 the new rule can still use the three-link path between the hits. The physical fault chain and this correction give a trivial logical action.
* Removing any one fault gives the correct answer under both rules. The [record checks](../php/walk_failure_records.py) cover all eight subsets for this triple and for two others with a discarded hint and six competing hits.

This is one way to lose a logical bit. It would be misleading to tune just for this picture. Among the 463 failures above, greedy deletion of sampled projected errors left 411 three-edge examples. Only 11 of those had two hits and 356 had four to six. A projected detector error model (DEM) edge need not identify a unique physical gate. The [physical examples and sampled distributions](walk-dual-witness.json) keep those experiments separate.

## Which part of the factory was responsible?

I replayed the [original high-noise jobs](walk-dual-trials.json) with both decoders on identical detector bits. Each maintained its own carry and logical frame. The comparison for a shot stops when the decoders first choose different physical actions. The recorded measurements after that choice belong to only one branch.

| Original sample | First S versus DUMP disagreements | Incoming X on D4 differs | Fresh T parity differs | Walking changes alone reproduce the first disagreement |
|---|---:|---:|---:|---:|
| d = 5, 1,000 jobs | 969 | 958 | 11 | 477 |
| d = 7, 500 jobs | 500 | 485 | 15 | 222 |

At a T request the controller XORs the incoming X with the measured parity. Exactly one of those two inputs differs at a disagreement. At d = 7 we compared 1,875 T requests before exhausting the common prefixes. The 485 inherited differences make it important to test long stretches of ordinary transport.

For the last column I overlaid each decoder's paths, kept disagreement components whose endpoints all fell in ordinary walking rounds 28–95 at d = 7 or 20–71 at d = 5, and checked even incidence before exchanging them. Each boundary exit terminates separately. The rolling paths are represented by their endpoints and signed masks, including effective exits inferred from hints. I propagated only the resulting X changes through the intervening Clifford gates. I counted a job only if this toggled the disputed choice and left **every earlier choice** unchanged. This test finds a sufficient change to the request. It gives no unique attribution of the lost output. At d = 7 only three of 479 such X-changing components had just two ordinary rolling exits.

[Common-prefix data](walk-failure-pair.json) · [Sparse capture](../php/walk_failure.py) · [Independent decisions](../php/walk_failure_pair.py) · [Path comparison](../php/walk_failure_paths.py)

### Why the S counter alone is unreliable

A frame convention can change the sign assigned to an intermediate measurement. Moving each of 17,679 single-site Pauli insertions across adjacent slab boundaries at d = 3, 5 and 7 left no unexplained differences after accounting for the frame conventions. There is even an ideal example where adding an X mask that stabilizes the five initial plus states flags **all fifteen** S requests and the output is perfect. Conversely a single Z on the survivor at CHECK gives zero overlap with no S flags. The [cut and Pauli checks](walk-dual-cutcheck.json) also compare the two branches on the ideal tour. From visit six on, their immediate squared overlap is at most 1/2 even after optimizing over five-qubit Paulis. Later postselection can change this. The factory score below always uses the actual chosen trajectory and recovered output.

## Controlled walking experiments

Each row in the next table uses 25,000 independent D0 X-sector samples and 25,000 Z-sector samples. All decoders receive the same events within each sector. The first and last d rounds of the WAIT are quiet, leaving 74 or 98 noisy rounds. Gate probability is 0.001 and occupied idle probability is 0.0001 per physical layer. These are single-sector memory sign errors, separate from factory acceptance.

| d | Original | Original front then match all survivors | Reconsider | Match all hits |
|---:|---:|---:|---:|---:|
| 5 | 301 | 301 | 121 | 114 |
| 7 | 463 | 463 | 18 | 10 |

At d = 7, 209 of the 463 failed samples never promoted a hit. For the other 254, matching even the complete set of promotions for that shot could not repair the front's commitments. The comparison establishes a problem with that specific division of work. A hierarchy which lets the upper level revise tentative decisions is still a possibility. The original upper rule here is the bounded signed search used by the factory. This experiment makes no claim about the asymptotic Lake decoder.

A [smaller change to the front](walk-dual-guard.json) reserves new one-link pairs, waits an extra tick, then promotes possible two-link exits. In a separate test counting any error across **all five slots and both axes**, the successive changes gave 440 → 313 → 282 → 236 bad WAITs out of 4,096, with 13 for matching. That version delivered only 15 perfect factory outputs in 500 attempts.

## What to build instead

The [rolling implementation](../php/walk_reconsider.py) adapts the [earlier local offers](walking-local.md). It reads a fresh comparison row, holds up to d + 1 rows, then retires the oldest. Every hit still present in the window can compete again. A commitment affects the retiring hits and their partners only. Dropping the other tentative choices lets a later hit displace a seemingly attractive pair. The algorithm uses no runtime call to a matching library.

1. Compile the signed detector graph at nominal p = 0.001, idle = 0.0001. For an edge choose the most probable mask after summing decomposed terms with that mask. Store the rounded cost 32 log((1−pₑ)/pₑ). The sampled factory still uses the full correlated gate channels. For each vertex store the cost and sign of the cheapest boundary exit. Find possible partners through at most three graph edges, including empty sites.
2. A pair's gain is the sum of its two exit costs minus the cost of joining it. Keep positive gains. Each occupied endpoint retains up to eight occupied neighbors in a static order, cheapest path first. Require a reciprocal port. Eight damped message updates tell a neighbor how much a match is worth after allowing for the strongest other offer. Three mutual-choice passes and two local partner-exchange sweeps choose tentative pairs. The [native kernel](../php/walk_offers.cpp) specifies the integer arithmetic and tie rules.
3. Optionally, in each connected group of at most six hits on the reciprocal candidate graph, check all partial pairings and retain a strictly higher gain. The lowest numbered hit leads. A seventh hit aborts this extra check, leaving the ordinary result in place. Six hits have at most 76 partial pairings. This bounded optimization covers the currently visible candidate links. It does not solve matching on the full spacetime graph.
4. Commit paths touching the oldest row and send each of its unmatched hits to its stored boundary. XOR each committed path's mask into the two 14-bit packet registers. After the first d rows of the next lap, rotate the registers and keep unresolved hits. A source-only link at the Y handoff is carried into the successor's convention. A discarded Y sign disappears and a consumed one contributes Z₄.

**Timing mattered more than widening the port list.** In the [same d = 7 memory sample](walk-reconsider-memory.json), committing groups of 1 through 8 rows with the same horizon for the oldest gave respectively 18, 19, 22, 42, 343, 917, 1,609 and 6,642 errors. Grouping gives the younger hits less future context. Uniform weights gave 40, radius two gave 56, removing the two exchanges gave 53 and also removing the message updates gave 814. The [original-seed factory runs](walk-reconsider-trials.json) gave 193 perfect outputs for eight ports, 195 for sixteen and 13 for retiring five rows at once. These adaptive runs share seed parameters and draw different samples after their branch populations change.

## A finite test for three-fault weaknesses

[Reduced failures and challenge results](walk-reconsider-residual.json) · [Enumeration](../php/walk_reconsider_residual.py)

Of the 18 remaining wrong signs in the distance-seven memory sample, five were also wrong for matching. Greedy deletion followed by a check of all proper subsets left four triples, eight groups of four, four groups of five and two groups of six. These sizes count projected faults. All four triples had six hits. Sixteen message updates fixed every reduced triple, yet introduced 24 other failures while recovering nine on the original sample.

For a systematic check I enumerated shortest D0 logical strings starting at the sign-changing boundary in comparison round 50. In each projection there are six internal detection vertices, with five edges advancing one spatial coordinate and two end links. Include allowed time offsets. Try each choice of three of those seven links, deduplicate identical syndromes and verify a unique expected sign. This yielded 26,247 X-sector and 23,084 Z-sector syndromes. Each gets a quiet continuation. **This is a stress test, with no probability weighting.**

| Rule | Wrong signs among 49,331 triples | Wrong signs in the 50,000 random sector samples |
|---|---:|---:|
| Original rolling | 9,103 | 463 |
| Reconsider, eight updates | 1,867 | 18 |
| Sixteen updates | 3,487 | 33 |
| Eight updates, solve small groups | 116 | 11 |
| Same, compressed weights | 0 | 15 |

The compressed weight for a link of integer cost w is 160 + min(⌊w/6⌋, 52). Three links then cost at most 636, below the minimum 640 for four. This keeps some preference among equal-length alternatives while protecting that ordering. Even exact optimization of a tiny group can prefer a longer path with the original likelihood weights. The compression applies throughout the graph, which costs some performance on random faults. I would retain the compressed version for further fault-count studies. Nothing here certifies arbitrary triples, surgery, mixed Y links, high-weight configurations, larger distances or a threshold.

## Adaptive factory trials

The [paired sampler](../php/walk_failure_holdout.py) fixes a circuit-noise sample for each shot, lap and possible physical template. It also fixes the independent extra Z draws on each T seed (probability 0.001) and the uniforms for joint Born readout. The controller picks the actual template, and the simulation follows that branch. Both branches are sampled ahead of selection to keep an earlier choice from shifting the random stream for another job. The decoder sees only the physical comparison bits. This tests the existing signed instrument model with full circuit fault channels, noiseless classical logic, p = 0.001, idle = 0.0001, d = 7 and one wait lap per dependency.

Each row covers 500 complete jobs. Perfect means accepted with unit output fidelity to the simulator's tolerance. Mean infidelity is conditional on acceptance, including partial overlaps. A factory yielding a higher fraction of perfect states can still be far from suitable for producing high-quality T states.

| Decoder, seed 30717 | Perfect | Accepted | Mean accepted infidelity |
|---|---:|---:|---:|
| [Original rolling](walk-failure-holdout.json) | 6 | 32 | 54.69% |
| [Reconsider](walk-failure-holdout.json) | 194 | 213 | 8.22% |
| [Sixteen updates](walk-reconsider-16.json) | 153 | 188 | 15.96% |
| [Solve small groups](walk-reconsider-six.json) | 210 | 223 | 5.38% |
| [Solve small groups and compress weights](walk-reconsider-bounded.json) | 203 | 216 | 5.32% |
| [Always-on matching](walk-failure-holdout.json) | 244 | 251 | 2.39% |

The original, eight-update and matching rows were the first comparison. The next variants reused the same draws during development. Relative to the original, the eight-update decoder gained 190 perfect outcomes and lost two. Relative to that version, matching gained 61 and lost 11. The eight-update decoder and matching chose the same entire sequence of S versus DUMP and release decisions in 333 jobs. The two local variants with small-group optimization are too close to rank reliably from a sample of this size.

The [other rate and distance checks](walk-reconsider-trials.json) use the earlier independent adaptive sampling convention. The eight-update version produced 69 perfect among 127 accepted from 1,000 attempts at d = 5 and p = 0.001. At p = 0.0001 it produced 959 perfect of 959 accepted from 1,000 attempts at d = 5 and 474 of 474 from 500 at d = 7. That sample cannot resolve rare output errors.

## Hardware boundary

In the [live co-simulations](walk-reconsider-live.json), Icarus Verilog ran the master, readout meter, seam XOR, frame controller and return wire. A fresh software decoder received one detector row at a time. The next template became available only at the RTL issue edge. Every comparison, correction packet, frame, instruction, branch and final reply agreed with the corresponding raw trajectory. The last two rows use the same physical reports. On release, the controller saw seven noisy receiver comparisons. The ideal final closure used to score fidelity stayed outside the controller.

| d, raw seed | Rule | Rows | Hits | Pairs across laps | Return bits |
|---|---|---:|---:|---:|---|
| 5, 41270 | Eight updates | 10,416 | 17,214 | 69 | 1000 |
| 7, 41270 | Eight updates | 13,888 | 48,393 | 128 | 1000 |
| 7, 41271 | Eight updates | 13,895 | 48,452 | 152 | 1110 |
| 7, 41271 | Small groups, compressed | 13,895 | 48,452 | 154 | 1110 |

The return bits are completion, accept, X₀ and Z₀. Selection of these traces illustrates both outcomes. The [stream](../php/walk_reconsider.py) has no service-time model. The eight active ports require a selector over as many as 224 static candidate links in the compressed design. In the 500-job study on seed 30717, 117,858 of 154,573,796 visits to occupied vertices encountered more than eight candidates, which truncates the candidate list. These counts include repeat visits. The simulator expanded about 31 million directed links across its template tables, with substantial repetition. Routing, table sharing, a clocked implementation of the six-hit check and service latency still need engineering. No extra waits or noise for classical stalls have been included.

## Reproduce

Use the project root with requirements-walk.txt, a C++17 compiler and Icarus Verilog for co-simulation. The sampler used Stim 1.16.0 and PyMatching 2.4.0. Exact random samples can depend on the platform and batch sizes.

~~~sh
python -m php.walk_dual_witness
python -m php.walk_dual_guard
python -m php.walk_dual_cutcheck
python -m php.walk_reconsider_trials memory
python -m php.walk_reconsider_residual
python -m php.walk_reconsider_trials factory
python -m php.walk_failure_holdout
python -m php.walk_failure_holdout --steps 16
python -m php.walk_failure_holdout --six
python -m php.walk_failure_holdout --six --bounded
python -m php.walk_failure_holdout --six --bounded --compare --seed 41821
~~~

To repeat the common-prefix study, run the three commands in order for each distance. They exchange per-lap sparse arrays inside the supplied directory. The paired replay writes reference.npz before the path audit begins.

~~~sh
for d in 5 7
do
  python -m php.walk_failure "build/failure/d$d" -d "$d"
  python -m php.walk_failure_pair "build/failure/d$d"
  python -m php.walk_failure_paths "build/failure/d$d"
done
~~~

To drive the existing meter and frame processor from a raw recording, use the commands below. Omit both optional switches after the decoder name for plain Reconsider.

~~~sh
python -m php.walk_noisy --decoder reconsider --six --bounded -d 7 --shots 1 --raw --seed 41271 --p .001 --raw-p .001 --save build/failure/bounded7.json
python -m php.walk_blind build/failure/bounded7.json
python -m php.walk_frame_trace build/failure/bounded7.json --out build/failure/live
python -m unittest tests.test_walk_reconsider tests.test_walk_failure_records tests.test_walk_failure_pair tests.test_walk_dual_witness tests.test_walk_dual_guard tests.test_walk_dual_cutcheck
~~~
