# When should the filter give a detection to the hierarchy?

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

[Proof and assumptions](walking-pair-proof.md) · [Two-ring machine](walking-pair.md) · [Decoder code](../php/walk_pair_filter.py)

**I would stop tuning the filter here.** The hierarchy can tolerate a wrong early guess in the asymptotic argument if that guess has a local physical explanation. At small distances we can ask for something stronger. The new `pairs` rule clears the entire syndrome of any one or two physical faults. For several distance-seven circuits we can also certify that it gets the packet signs right. The existing `guard` rule remains the default for reproducing earlier runs.

## One mistake, replayed twice

At distance seven, seed 1012 gives the same 883 hits, factory decisions and consumer branch with either filter. Three nearby detections in lap 31 account for the difference in output. The table uses the measurement coordinates and the actual [streaming RTL sweep times](walking-pair-rtl.md#streaming-and-locality). A simultaneous hit at (108, 38) is outside this component.

| Hit | Comparison | Position | Old decision | Revised decision |
|---|---:|---:|---|---|
| A | 3464 | (2, 44) | AB at 3471 | A at 3487 |
| B | 3464 | (4, 42) | AB at 3471 | BC at 3487 |
| C | 3465 | (2, 40) | Box to boundary at 3535 | BC at 3487 |

AB is a perfectly legal single physical fault. Taking it first leaves C to exit at the wrong boundary. A and BC together explain all three hits with a different total sign. The old return has Z on D0 and zero entanglement fidelity. The revised return has unit fidelity. The [regressions](../tests/test_walk_pair_filter.py) test the local decision independently of the rest of the job.

There is a second trap. Force XX after the CNOTs at ticks 33 and 34 on (174, 231) and (232, 175) in a WAIT lap. Their hits are \(\{1236,1240\}\) and \(\{1240,1485\}\). Detector 1240 cancels. The two visible hits alone give the old decoder X on D0. The new rule finds a two-fault explanation with the correct zero mask. A lookup restricted to subsets of the observed hits would miss the true explanation.

## The rule

A physical signature is the set of comparisons flipped by one gate, preparation, idle or measurement fault, together with its packet signs. Keep the complete signatures, including the correlated response to a two-qubit fault. At a cut, XOR the two observations of a shared check and make the signatures from **both** pieces available at its canonical address.

1. Run the previous filter provisionally on the original hits. Each hit votes for its largest complete signature, using the existing tie order. A signature needs all its votes. A singleton also needs a clear two-bin neighborhood.
2. For each observed hit v form \(N(v)\), consisting of v and every detector that could occur in a signature with v. Link two observed hits if their neighborhoods intersect. This admits an unobserved middle detector like 1240. The physical signatures span at most two raw bins in each coordinate, so a link spans at most four. Only x wraps.
3. Explore the linked component C from each hit, stopping at the ninth hit or a diameter greater than eight. A complete provisional cover of C by at most two signatures suffices. Otherwise take one pivot in C. First try a single signature equal to C. Then for each signature A containing the pivot, look up the exact complement \(B=A\mathbin{\triangle} C\). This symmetric difference allows cancellations. No table of all pairs is needed.
4. On success replace all provisional claims in C with the complete cover and XOR its packet signs. On overflow or failure **keep the provisional claims**. Pass only unclaimed hits to the unchanged overlapping boxes. There is no second pass over an altered syndrome.

The [proof](walking-pair-proof.md) explains the cutoffs. Two real faults can produce at most eight hits. If their supports cancel, the common detector links all survivors. If they are disjoint but linked, even their furthest hits are at most \(2+4+2=8\) apart. Consequently a hit that reaches the hierarchy needs at least **three actual faulty slots nearby** on a settled record. Under local stochastic noise this gives an \(O(p^3)\) per-vertex traffic bound. A complete cover can still have a wrong sign. The next check addresses that distinction.

## Which signs are certified?

The [subsequent four-fault search](walking-pair-consumer.md#up-to-four-physical-faults-anywhere) certifies both adaptive consumer branches and their incoming joins at distance seven. It uses a different method because the Y transition mixes the two Pauli bases.

The [distance audit](../php/walk_pair_distance.py) uses undecomposed noisy circuit signatures. It projects each physical fault onto the comparisons of a single Pauli basis, keeping the corresponding output signs. Each projection has at most two endpoints. No zero-endpoint projection changes a tracked sign. Attach one-ended edges to a common ground. A silent physical sum projects to an even graph. If it flips a sign, at least one cycle is odd in that sign. The search includes interior cycles as well as paths through ground.

At a join, identify checks by physical center, verify their Pauli bases, and propagate earlier signs through the successor circuit before testing cycles. The [saved results](walk-pair-distance.json) give a shortest projected odd cycle of length **seven for every one of the 54 sign tests**.

| Circuit at distance seven | Sign tests | Lower bound in physical faults |
|---|---:|---:|
| Five-register WAIT, CX04, Bell transfer PORT, separately | 10 + 10 + 2 | 7 |
| WAIT → WAIT, WAIT → CX04, CX04 → WAIT | 10 + 10 + 10 | 7 |
| Resource WAIT_OUT → PORT | 2 | 7 |

The bound is one-sided because an odd projected cycle need not lift to a silent physical error. It is already enough. Two actual mechanisms and two proposed mechanisms with the same hits differ by at most four terms. They must agree on every tested sign. The same argument applies component by component if the two faults are separate. Silent individual faults are included in the check.

This covers arbitrary runs of WAIT laps around a single first CX04 with the audited outer cuts. Split any silent sum of at most six terms into components connected by shared detectors. Each component is itself silent. Each row spans at most one comparison here, so a connected component cannot span three 112-comparison laps. It is covered by a single or joined test and subsequent linear frame propagation preserves zero. The audit uses the ideal exposed end checks. It does **not** prove the claim across the join into the adaptive consumer, its Y operation or the distillation circuit.

## Matched two-ring requests

The [experiment](../php/walk_pair_compare.py) uses the [original circuit noise and score](walking-pair.md#what-failed). Each request includes the walking computer, the noisy 15-to-1 factory, up to three attempts, the transfer, consumption and return CNOT on success. The active error probability is p and the occupied idle rate is \(p/10\). No extra independent raw seed flip is added. The two policies use common seeds and choose their own CHECK, retry and S actions from available prefixes. Once branches differ their subsequent histories can differ. Every completed request checks its early decisions against the full record.

An imperfect return has five-register conditional entanglement fidelity below \(1-10^{-9}\). Exhausted requests are counted separately and have no fidelity. No completed request in these tables had unresolved cells.

### Fresh comparison

On 256 additional requests at distance seven and \(p=10^{-4}\), seeds 2000–2255, **five changed from imperfect to ideal, none from ideal to imperfect and four remained imperfect**. One of the four has fidelity 1/2 in both runs. All requests returned. With only five discordant pairs the exact two-sided sign test gives \(2/32=0.0625\). This is encouraging evidence with substantial sampling uncertainty.

| Measure | [Guard](walk-pair-validation-guard.json) | [Pairs](walk-pair-validation-pairs.json) |
|---|---:|---:|
| Imperfect returns | 9 / 256 | 4 / 256 |
| Mean entanglement infidelity | 3.32% | 1.37% |
| Rejected attempts | 9 / 265 | 1 / 257 |
| Requests needing a retry | 8 | 1 |
| Hits reaching the boxes | 6,704 / 771,521 | 634 / 749,885 |
| Fraction reaching the boxes | 0.869% | 0.0845% |

The hit totals differ because a retry costs 35 noisy laps. Fewer hits reaching boxes does not by itself establish either lower hardware cost or higher fidelity.

### Original comparison

Each row uses seeds 1000–1127. Entries are imperfect returns / scored returns. Only the distance-five high-rate guard run exhausted requests, twice.

| d | p | Guard | Pairs |
|---:|---:|---:|---:|
| 3 | 0.00003 | [7 / 128](walk-pair-3.json) | [2 / 128](walk-pair-pairs-3.json) |
| 3 | 0.0001 | 28 / 128 | 14 / 128 |
| 5 | 0.00003 | [5 / 128](walk-pair-5.json) | [0 / 128](walk-pair-pairs-5.json) |
| 5 | 0.0001 | 44 / 126 | 5 / 128 |
| 7 | 0.00003 | [1 / 128](walk-pair-7.json) | [0 / 128](walk-pair-pairs-7.json) |
| 7 | 0.0001 | 4 / 128 | 1 / 128 |

At distance three and the higher rate the revision repaired 18 requests and spoiled four. At distance seven both policies followed the same branches for all 256 original requests. Seed 1063 still returned X on D3. These finite samples cannot establish a threshold.

## Can we simplify further?

These controls use distance seven and the original seeds. Each entry gives imperfect / scored, followed by exhausted requests.

| Policy | \(3\times10^{-5}\) | \(10^{-4}\) |
|---|---:|---:|
| [Bare boxes](walk-pair-bare-7.json) | 72 / 117, 11 exhausted | 22 / 23, 105 exhausted |
| [Replace only isolated box winners](walk-pair-isolated-7.json) | 75 / 120, 8 exhausted | 20 / 21, 107 exhausted |
| [Defer every unexplained component](walk-pair-defer-7.json) | 0 / 128, 0 exhausted | 43 / 127, 1 exhausted |
| [Keep provisional claims on fallback](walk-pair-pairs-7.json) | 0 / 128, 0 exhausted | 1 / 128, 0 exhausted |

The isolated rule is designed to make the interaction with the upper levels especially simple. It accepts a complete physical signature only when every member sees precisely that group within three padded bins, and some radius-two core can absorb the whole group through elementary edges. A first-level core spans at most three bins in each direction. Every core touching this group is therefore disjoint in hits from the rest of the workload. A full proposal beats every proper subset, with ties broken consistently. Replacing this winner changes only the group's sign. On the same settled graph and syndrome the unfiltered and isolated policies have exactly the same surviving cells and summaries after radius two. A changed sign can still change the subsequent machine branch.

The [core audit](walk-pair-cover.json) checks 10,644,907 nonempty physical dictionary rows across 15 templates at each of three distances. All 477,360 rows at distance three and 7,561,138 at distance seven admit a complete elementary repair in some first-level core of the open template. At distance five, with the x period padded from 42 to 44, 176 of 2,606,409 do not. All 176 include an entry check. The shortcut excludes them. A neighboring template might supply additional paths.

Thus preserving the upper decoder's input exactly buys little on these jobs. Even the more permissive `defer` policy, which solves every covered one- or two-fault component, does poorly when it passes larger groups to the boxes untouched. At these distances the provisional votes in those groups are valuable. The [locality argument](walking-pair-proof.md#the-filter-lemma-used-for-asymptotics) allows retaining them.

## Cost and reproduction

The new filter waits 12 comparisons instead of four. At distance seven the cumulative delays for the physical stage and radii 2, 4 and 8 are 12, 19, 33 and 63. The last selector-sensitive comparison is at offset 1. The S request uses the record through offset 64 of a 112-comparison lap. That leaves 48 comparison intervals for computation and communication. This is a data-dependence budget only. The software experiment assumes reliable classical processing and has no measured FPGA service rate.

The reverse index from detector to signatures has 24,456,663 entries across the 15 distance-seven templates. At four bytes each, the indices alone would cost about 98 MB, before offsets, anchors and geometry. The software solver builds these on demand. The [integrated RTL](walking-pair-rtl.md#the-device-boundary) reads a fixed image shared across runs. Its inverse index stores complete 16-byte signature rows for direct lookup, about 391 MB of the 688 MB image. Two shared detectors cancel in the selected explanation.

Use the [two-ring prerequisites](walking-pair.md#checks-and-reproduction) and a C++17 compiler. The [optional native solver](../php/walk_pair_fast.py) accelerates the same box rule in the comparison runs. [Differential tests](../tests/test_walk_pair_fast.py) compare it with the Python reference. The software recordings provide fixtures for [RTL equivalence checks](walking-pair-rtl.md#equivalence-checks).

~~~sh
python -m php.walk_pair_cover
python -m php.walk_pair_distance
for d in 3 5 7
do
    python -m php.walk_pair_compare pairs -d "$d"
done
for mode in bare isolated defer
do
    python -m php.walk_pair_compare "$mode"
done
for mode in guard pairs
do
    python -m php.walk_pair_compare "$mode" --start 2000 --jobs 256 --rates 0.0001 \
        -o "docs/walk-pair-validation-$mode.json"
done
python -m php.walk_pair_record
python -m php.walk_pair_rtl
python -m unittest discover -s tests -p 'test_walk_pair*.py'
~~~

In the results, `forwarded` counts individual hits entering radius two. `replacements` counts components where the extra lookup installed a cover, even if that lookup found just one signature. The box counts are winning groups. The older control records omit the identically zero replacement count.

