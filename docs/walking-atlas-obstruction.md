# Three reset faults split a pair across decoder charts

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

[Twelve circuit checks](walk-atlas-witness.json) · [Replay](../php/walk_atlas_witness.py) · [Tests](../tests/test_walk_atlas_witness.py) · [Consequences for the factory](walking-fault-tolerance.md)

The [moving seam experiment](walking-lake-route.md) puts both endpoints in a shared physical cell and tests the timing of a different failure at the start of a merge.

**The original two-choice atlas sends the ends of a short error chain to different automata.** At distance seven both land at column 3, row 0. One lands in chart 17 and the other in chart 16. Each automaton sees a single charge and sends it out on the left. Together they introduce an erroneous X₄ frame bit. No amount of extra time for these two independent grids lets the pair annihilate.

## A circuit example

Use the first horizontal ZZ join of [NARROW](../php/walk_route.py), between slots 0 and 1, following the vertical XX join. At d = 7, flip the reset of the same moving Z check on three successive rounds. The following labels are local to the plain NARROW circuit.

| Stim tick | Qubit | Detector changes | Logical mask |
|---:|---:|---|---:|
| 49 | 8 | D2352, D2648 | 0 |
| 55 | 64 | D2648, D2944 | 0 |
| 61 | 9 | D2944, D3240 | 0 |

The internal detectors cancel. D2352 and D3240 occur at comparison rows 8 and 11. The [filter](../php/walk_dual.py) has already promoted D2352 at row 10. There is no boundary hit or pairing hint. Promoting D3240 at row 13 leaves one arrival per chart.

The [atlas](../php/walk_parity_atlas.py) assigns a detector two possible completion masks. A completion is a path to an absorbing boundary, with all edge labels including the exit XORed together. The first mask is charged to the prediction at once. The chart is indexed by the XOR of the two masks. A right exit toggles that index into the prediction, selecting the second mask. A left exit leaves the first mask in place.

| Endpoint | Left choice | Right choice | Chart | Site |
|---|---:|---:|---:|---|
| D2352 | 16 | 1 | 17 | (3, 0) |
| D3240 | 0 | 16 | 16 | (3, 0) |

The correct combined mask is 0. The two left choices give 16. This example violates the per-chart evenness hypothesis of the [isolated cluster lemma](walking-hierarchy-eroder.md) before the higher levels get involved.

## What the circuit checks establish

For each row below we ran **NARROW**, **S+NARROW** and **DUMP+NARROW** separately. The same three physical locations work for all three templates. The [record](walk-atlas-witness.json) includes the template-specific detector IDs, in path order. Each successive pair gives the signature of the corresponding reset fault.

| d | (Stim tick, qubit) in order | Comparison rows | Actual | Predicted |
|---:|---|---|---:|---:|
| 5 | (31, 131), (37, 90), (43, 132) | 5–8 | 0 | 16 |
| 7 | (49, 8), (55, 64), (61, 9) | 8–11 | 0 | 16 |
| 9 | (67, 220), (73, 151), (79, 221) | 11–14 | 0 | 16 |
| 11 | (85, 13), (91, 97), (97, 14) | 14–17 | 0 | 16 |

The replay asks Stim to identify an intact `X_ERROR` at the specified tick and wire for each two-detector signature with zero logical terms in [the noisy lap circuit](../php/walk_faults.py). Linearity gives the combined syndrome and logical mask. This step avoids mistaking an edge from a decomposed multi-detector fault for a physical single fault. Independently the replay checks local geometry on the signed graph used by the decoder, then feeds the surviving detections through [StreamRow](../php/walk_hierarchy_factory.py), including the filter, [aligned atlas](../php/walk_atlas_align.py) and all hierarchy levels.

Each run starts empty at clock W = 14(d + 1), one lap into the comparison clock. There are exactly two filter promotions and the grids and queues are empty by the lap end in all twelve runs. This is a controlled, quiet-sheet software replay. It does not measure a failure probability or exercise an RTL implementation. The [factory analysis](walking-fault-tolerance.md) treats propagation through the job separately.

The [second replay](walk-atlas-phases.json) sets the absolute comparison clocks to the two route laps in the [bad accepted pair](walking-fault-tolerance.md#what-the-route-counterexample-does-to-the-output). At d = 7 both S+NARROW and DUMP+NARROW clear at row 76 on lap 10 and row 60 on lap 18. The two promoted charges leave the same erroneous correction 16 on both routes. All intervening detector rows are quiet in this noise example. Thus no carry survives to the next T and the initial empty-chart assumption for the second burst follows from the first result. The same operation can be run with `--lap 10` or `--lap 18`.

## A distance-independent construction under local stencil hypotheses

Let d = 2k + 1 with k ≥ 2. Choose a temporal length h with 3 ≤ h ≤ k + 1. The cases above use h = 3. Set

    x₀ = k + 1,   y₀ = x₀ mod 2
    B = d + k + 1,   A = B − h
    u = (A, x₀, y₀),   v = (B, x₀, y₀).

Coordinates are comparison time and two comoving coordinates in [sheet](../php/walk_dual.py). For each A ≤ t < B, use Stim tick 6t + 1 and lab coordinates (2x₀ + t, 2y₀ + t mod 2), where only t is reduced mod 2. The wire number is ⌊(2x₀ + t)/2⌋ + 7(d + 1)(2y₀ + (t mod 2)).

**Hypotheses.** Each of these h resets gives a zero-mask edge from (t, x₀, y₀) to (t + 1, x₀, y₀). In the signed graph, take the component of u restricted to the box

    1 ≤ x ≤ d + 1,   d + 1 − h ≤ t ≤ 2d,   all y.

Every internal edge incident on this component, including those leaving the box, changes t and x by at most one each. Inside, the edge masks admit a potential g, with g(u) = 0 and edge mask g(a) XOR g(b) on every edge ab. In particular g(v) = 0. At a boundary site w, the completion mask from either endpoint is g(w) XOR the final exit mask. Assume these are the only possibilities in the component, with the indicated necessary conditions.

| Name | Completion mask | Location constraint |
|---|---:|---|
| L | 1 | x = 1 |
| P | 16 | x ≥ d − 1 and t ≤ d + 1 |
| Q | 0 | x ≥ d − 1 and t ≥ 2d − 1 |

Finally assume that the five routes below exist, with their indicated final exits. The replay verifies these hypotheses directly for the twelve cases. Extending this circuit-to-graph verification to every odd d remains open.

**Distances.** All edges have unit cost in the atlas, including the final exit. Any completion costing at most k + 1 uses at most k internal edges, so it stays inside the box. Both endpoints need k moves to get to x = 1, or at least k − 1 to reach x ≥ d − 1. From v to P takes at least k time steps. From u to Q takes at least k − 1 + h > k. Thus the lower bounds are

| From | L | P | Q |
|---|---:|---:|---:|
| u | k + 1 | k | ≥ k + 2 |
| v | k + 1 | k + 1 | k |

The following paths attain the five entries without an inequality sign. Finish each with one exit step. Except in the last path, toggle y between 0 and 1 on each horizontal move.

* **u or v to L.** Move left k times at fixed t.
* **u to P.** Move right h − 2 times at fixed t, then right k + 1 − h times, decreasing t by one each time. Finish at (d, d − 1, 0).
* **v to Q.** Move right k − 1 times, increasing t by one each time. Finish at (2d − 1, d − 1, 0).
* **v to P.** Decrease t by one at fixed x and set y to 2 − y. Then move right k − 1 times, decreasing t and toggling y between 1 and 2 each time. Finish at (d + 1, d − 1, 2).

The internal moves follow the [walking stencil](../php/walk_bottom_local.py). Same-time diagonals allow either transverse sign. When t changes by one in either direction, the transverse step on a diagonal is +1 for odd source t and −1 for even source t. At fixed x one may keep y or move by twice that signed step. In the u-to-P route the time-changing steps, if any, begin at t = 3k + 2 − h with y = (k + h − 1) mod 2. The v routes start at t = 3k + 2 with y = (k + 1) mod 2. These parities give the required signs throughout.

**Chart separation.** At u the closest two choices are P and L, giving chart 17. At v the nearest is Q and second place is tied between P and L. Either tie break gives a different chart from u, respectively 16 or 1. At both endpoints the two selected distances sum to d. The atlas column is d times the left distance divided by this sum, hence exactly k or k + 1. Even if the atlas reverses a chart, the endpoint stays in the half associated to the nearer completion.

On quiet, independent charts each [singleton exits on its starting side](walking-hierarchy-eroder.md). On the left the charge cannot move right. On the right the only messages that could attract it across the middle grow eastward, so they cannot reach the left half from this source. Promotions preserve halves. A final two-column push expels any survivor. Thus the prediction is P XOR Q = 16 regardless of orientation, tie break or clock phase, provided the charts remain isolated until absorption.

With the current two-comparison lookahead this already works at h = 3. With a fixed lookahead R ≥ 2, choose h = R + 1 and k ≥ R. The same separation occurs **if** the modified filter still passes isolated interior endpoints unchanged and the stencil hypotheses hold at that span. A longer finite pairing window alone would move the example to a longer chain.

## Does a lap boundary interrupt the argument?

For the current filter, the last possible chart input is B + 2. Let S be the top stride, the smallest power of two at least k. The [closed-input deadline](../php/walk_hierarchy.py) gives a phase-independent upper bound on the last charge exit, in comparison ticks from the start of the sheet,

    B + 2 + 13(S − 1) + 10S.

Each timed level of stride s spends at most 10s on residence, 2s on transit and s on alignment. Sum over s = 1, 2, …, S/2 doubling each time. The final grid waits at most 10S for an outward push strictly after intake. For k a power of two the bound is 26k − 9 < W = 28k + 28. On this unbounded subsequence the conditional argument needs no assumption about successor chart transfers.

For other k the bound can exceed W. A different launch phase may leave work in flight at handoff. There is a useful further check when the next lap is a **quiet T+Y**. The [transfer rule](../php/walk_dual.py) sends 17 to 1041, 16 to 1040 and 1 to 1. They remain distinct. In [StreamRow](../php/walk_hierarchy_factory.py) this changes the label on a surviving grid and preserves its motion. Each possible delayed right exit has exactly its transported mask. Since S < 2k the bound is less than 49k − 9, more than 7k + 65 comparisons before the end of that second lap. Thus the two isolated charges can finish even in this case. A live application would also have to respect the capture time of any decision bit, account for other inputs and budget communication. The [current early T capture](walking-early-rtl.md) is specific to d = 7.

## Reproduction

Run from the repository root with the [walking dependencies](../requirements-walk.txt). Each invocation prints the fault signatures, distance certificate, two atlas entries and event trace.

```sh
python -m unittest tests.test_walk_atlas_witness
for d in 5 7 9 11
do
    for template in NARROW S+NARROW DUMP+NARROW
    do
        python -m php.walk_atlas_witness "$d" --template "$template"
    done
done
```

The unit tests also exercise d = 7 with h = 4 and check routes against the abstract neighbor rule at selected distances through 257. Those larger stencil checks do not construct the corresponding physical circuits.
