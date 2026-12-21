# Can the physical filter make decoding worse?

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

The [larger-distance experiments](walking-distance.md#how-much-does-the-larger-code-help) revisit the singleton guard at distances nine and eleven.

The [two-ring experiment](walking-pair-filter.md) extends the filter to two physical faults, including hidden cancellations. The [locality argument](walking-pair-proof.md) treats wrong guesses in both versions.

[Forced faults](walk-filter-witness.json) · [Paired factory runs](walk-filter-sweep.json) · [Matching control](walk-filter-control.json) · [Four-bank RTL](walking-resident.md)

**Yes, even two faults suffice at distance seven.** A local guess can separate two hits that the next stage would have repaired together. That can put a silent logical error on the output. The same filter also fixes far more failures than it introduces on the paired low-noise samples.

I would keep the intact-fault filter enabled, make design comparisons at **p = 0.00003 and 0.0001**, check rare low-weight failures at 0.00001 and with forced injections, and use 0.001 mainly for stress. The results below explain why.

## Following one mistake to the output

The [filter](../rtl/walk_stream_channels.sv) knows which one-to-four-hit patterns a single gate or measurement fault can produce, including the packet sign. It commits disjoint complete patterns present in the incoming hits. Several real faults can masquerade as a different pattern because the comparisons add modulo two.

[Force these faults](../php/walk_filter_witness.py) in the first NARROW lap, lap 2. IDs are local to that lap. Neither fault acts on a raw T seed.

| Tick | Fault | Flipped detector IDs | True packet mask |
|---:|---|---|---:|
| 87 | IZ on the pair (569, 513) | 4148, 4407 | 0 |
| 96 | Flip the X readout of 681 | 4407, 4696 | 0 |
| Together | 4407 cancels | 4148, 4696 | 0 |

* **Bypass.** The small box can connect the two remaining hits. The packet mask is zero.
* **Filter enabled.** A legitimate one-hit fault explains 4696 alone. The filter takes it for zero cost in packet signs. Left with 4148, the box uses a different boundary and emits mask 32. Every detector is now satisfied.
* **Factory consequence.** Mask 32 on lap 2 propagates to Z on wire 0. All selectors agree and the checks accept with probability one. The ideal accepted output and the erroneous output are orthogonal. Even forcing the continuation does not hide a branch change in this example.

The [injection test](../php/walk_filter_witness.py) propagates each fault separately and jointly through the circuit. All 570,813 distinct **nonempty** one-fault patterns in this isolated NARROW dictionary have unique packet labels. A single such fault wins over any proper subset. Two faults are minimal for this particular filter-induced failure on this slab. The claim excludes undetectable faults and other templates.

The first pair was also replayed as two hits in an otherwise clean joined stream in [four-bank RTL](walk-resident.json), with the final signs scored in software. The `pair` and `guard_pair` traces use an intentionally compressed two-clock source with stalls. They check correctness only. The other two forced examples produce the same output error from a two-hit and a three-hit filter claim respectively. Both box arbitration rules reproduce all three failures.

## Paired jobs at five noise levels

The [sampler](../php/walk_resident_data.py) uses the actual noisy distance-seven circuits with rate p for active operations and p/10 for occupied idles, with no extra raw-seed error channel. It joins adjacent cuts by XOR and includes a final PARK scoring probe. The 35-lap path is prescribed by the seed-42 accepted example. Each of seven decoder variants sees exactly the same detector stream and true signs for each job.

For speed the [software experiment](../php/walk_filter_sweep.cpp) reads the resident dictionaries and runs both overlapping box levels with the count rule, with unrestricted hit storage. It checks algorithmic decisions separately from hardware capacity. The [driver](../php/walk_filter_sweep.py) cross-checks all 36 packet differences and residual counts against three previously verified RTL runs. The full sample contains 7,424 distinct jobs. The table uses the larger independent replicates wherever available.

| p | Jobs | Bypass unfinished | Bypass nonzero | Filter unfinished | Filter nonzero | Filter selector mismatch | Filter positive loss |
|---|---:|---:|---:|---:|---:|---:|---:|
| 0.00001 | 2,048 | 0 | 158 | 0 | 6 | 2 | 0 |
| 0.00003 | 2,048 | 9 | 931 | 0 | 19 | 12 | 2 |
| 0.0001 | 2,048 | 504 | 1,534 | 0 | 99 | 55 | 18 |
| 0.0003 | 256 | 256 | — | 0 | 81 | 44 | 15 |
| 0.001 | 256 | 256 | — | 24 | 232 | 225 | 79 |

How to read the columns

* **Unfinished** means the radius-four stage left at least one hit. It is always reported separately. The three other statistics count jobs among completed decodes only. A dash means no completed sample.
* **Nonzero** means a discrepancy in the [reduced logical signature](../php/walk_factory_theory.py) after removing equivalent port choices and initial X redundancies. Some discrepancies are harmless or detected by the factory. **Selector mismatch** counts jobs with at least one different adaptive choice before that reduction. These columns overlap.
* **Positive loss** counts jobs with a strictly positive contribution to accepted infidelity, evaluated from the exact logical amplitudes on this fixed path. The contribution can be fractional. The JSON also gives the sum of acceptance weights, the sum of accepted loss and their ratio. Once a selector diverges the correct future circuitry may change. These statistics diagnose the fixed continuation. Adaptive production yield remains unmeasured.

The most useful comparison counts changes **within the same job**, restricting both arms to common completions.

| p | Both completed | Nonzero introduced / rescued by filter | Positive loss introduced / rescued |
|---|---:|---:|---:|
| 0.00001 | 2,048 | 1 / 153 | 0 / 23 |
| 0.00003 | 2,039 | 4 / 916 | 2 / 157 |
| 0.0001 | 1,544 | 0 / 1,457 | 7 / 482 |

The last row illustrates why keeping several metrics matters. A job can already have a nonzero signature before filtering and become damaging only afterwards. At 0.0001 the 504 jobs that only the filter completed are outside this paired comparison.

## Does the filter overwhelm the decoder at high noise?

At 0.001 every bypass job left hits. The filter completed 232 jobs, but every completed job had a nonzero signature. The fixed-distance full-job statistic has saturated. It gives very little information about *why*.

As a control, I supplied a common [offline unit-weight matcher](../php/walk_filter_control.py) with either the original syndrome or the filter residual and included all committed filter signs. Each arm finished every case. Each isolated lap has perfect cut probes and 4,096 paired samples per rate. At p = 0.001 the exact 14-bit packet counts were as follows.

| Lap | Wrong with matching alone | Wrong with filter then matching | Newly wrong | Rescued | Wrong both ways |
|---|---:|---:|---:|---:|---:|
| NARROW | 410 | 171 | 135 | 374 | 36 |
| T+Y | 435 | 183 | 106 | 358 | 77 |

Even with this common backend the filter makes genuine mistakes and gives a net improvement on both slabs. Packet disagreements on perfect cuts do not determine the 35-lap output error rate. The control is an offline diagnostic. There is no matching fallback in the RTL.

## Should we defer nearby singletons?

An optional `ISOLATE` parameter in the [physical stage](../rtl/walk_stream_channels.sv) defers a one-hit claim if another **original** hit is within two bins along each of cyclic x, y and comparison time. On arrival both slots are marked so the older one's retirement cannot change the decision. The other claims and both box rules are unchanged. This fixes the first witness in RTL. The remaining forced examples show why this alone cannot solve the ambiguity.

On the 2,048-job sample at 0.0001 both alternatives finished every job.

| Metric | Default | Defer nearby singletons | Newly affected / rescued |
|---|---:|---:|---:|
| Forwarded hits | 17,339 | 24,838 | — |
| Jobs with nonzero signature | 99 | 77 | 15 / 37 |
| Jobs with a selector mismatch | 55 | 61 | 19 / 13 |
| Jobs with positive loss | 18 | 11 | 1 / 8 |
| Total accepted loss / total acceptance | 0.00566 | 0.00214 | — |

The guarded low-noise seed-42 RTL run forwarded 15 hits in place of eight, cleared them all and met its deadlines. I left the guard **off by default**. The effect on selector errors is unsettled, and the positive-loss comparison rests on nine discordant jobs. Simply dropping every singleton gave 352 nonzero signatures at this rate. The data also include deferring ambiguous overlaps, whole groups near any outside hit, and groups near a hit without a provisional winner. The last two are batch experiments.

## What this says about scaling

The [locality argument](walking-box-decoder.md#one-pass-of-physical-fault-claims) allows a mistaken one-pass local commitment under explicit conditions. Its proposed lift remains close to an actual fault. That limits how such errors can spread in a growing hierarchy. The distance-seven hardware with two small box scales is outside the parameter range of that proof.

Reducing p at fixed distance tests sensitivity to noise. To test suppression **with distance**, hold p fixed while increasing distance and the number of scales, and count unfinished jobs, adaptive failures and accepted loss separately. Use an appropriate number of samples or targeted fault injections when measurements are sparse. At 0.001 this machine still provides useful tests for slot sizing, throughput, memory access and local failure mechanisms. Tuning its full-job decoder at that rate would reward behavior in a saturated regime.

## Reproduce

Install the [resident dependencies and build the base tables](walking-resident.md#reproduce). The sweep also needs a C++17 compiler and the checked-in [central reference](walk-stream.json). The exploratory sweep uses 256 jobs per rate with seed 9001. Independent replication uses 2,048 jobs per rate with seed 77531 at 0.00003 and 0.0001, and seed 119701 at 0.00001. The isolated control uses seed 418919. Recorded versions are Stim 1.16.0 and PyMatching 2.4.0.

```sh
python -m php.walk_filter_witness > docs/walk-filter-witness.json
python -m php.walk_filter_control > docs/walk-filter-control.json
python -m php.walk_filter_sweep
```

Use `--reuse-samples` on the last command to rerun the comparison with existing draws. For the two RTL pair regressions, run `python -m php.walk_resident_check` after building the bank images.
