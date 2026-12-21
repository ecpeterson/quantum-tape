# A finite station budget, including local matching

At $d=7$, reserve **4,000 clocks after the last instrument report** for each T or Y launch and each MY. With 100 clocks per walking round, the launch delays **40 rows** at the walking input. MY also acquires for one pitch, so delays **56 rows**. A **64-row** buffer suffices even on a dense syndrome. The protected raw and retry jobs used these delays on every shot and recorded zero late acquisitions.

This bound uses a selectable [station solver](../php/walk_lake_bounded_join.py) on the same checked graphs as the reference decoder. It solves a parity problem on a finite stationary circuit. The walking hierarchy still decodes the two rings. The [calculation](../php/walk_lake_buffer_bound.py) assumes an explicitly parallel classical circuit inside the station. We executed its algorithm in Python and timed the interface, pin storage and moving decoder in RTL. We have no placed station circuit or measured 100 MHz result. The default software experiments still use [verified matching](walking-lake-matching-review.md), whose library runtime has no part in this bound.

[Measured runs and graph sizes](walk-lake-station-budget.json) · [Regression tests](../tests/test_walk_lake_buffer_bound.py) · [Walking service](walking-lake-spatial.md)

## What has to wait

Let $E$ denote the first row at the moving/stationary interface. The stationary source has just finished its launch at $E$. A Y reader starts there and finishes after $P=2d+2$ rows. Only internal station comparisons feed the solver. At the interface the virtual probe used by the simulator cancels, as in the [open-port argument](walking-lake-source-bound.md). The actual detector includes the local face and its neighboring walking half. The physical calculation can combine their measured report parities and XOR the predicted face when ready. The simulation splits these terms in a common probe convention. No probe value is supplied to the solver.

* During either wait the tape keeps acquiring both halves of every pin row, including empty rows. The [input](../rtl/walk_lake_reader_input.sv) retains the rows on [28 local panels](../rtl/walk_lake_reader_fifo.sv). The 64 rows at $d=7$ cost $64\cdot56(d+1)^2=229{,}376$ payload bits (28 KiB), in addition to the face register, pointers and the ordinary two waiting rows of the spatial decoder.
* The local result has two signs and a face mask. Apply the face **once** to the contraction half of row $E$. Its expansion half still feeds the next comparison. Only the historical decoder waits at OPEN for a launch or at the reader cut in WALK. It processes the backlog in order, using the corresponding decoder timestamps, pitch positions and lifetimes. The physical seam track advances on acquisitions, including while delivery is held.
* The destructive X result can already be in the raw meter latch. At an MX/MX pair the new Z lifetimes start at $E$. At an MX/MY pair they start at $E+P$ after the reader releases the sites. The vacant V banks carry the new state while the old D signs settle. The station never needs to hold this result pending a decoded sign to authorize a fresh Z preparation.
* The ROM admits one stationary instrument at a time. The **next** geometry decision is after a fixed guard. There is no stall-dependent extension of a walking memory experiment.

## Deadline and storage proof

Write $C$ for clocks per round, $H$ for the patient slot (328 rounds here), $B$ for the station computation allowance and $L$ for the time before decoder service can begin. A launch has $(L,G)=(B,H)$ where $G$ counts rows from $E$ through the guard. MY has $(PC+B,H+P)$ with a fused Z birth, or $(PC+B,H)$ for the shorter unfused case. The latter is the stricter test.

With $l$ timed planes the row bound before transfer is
$$
 s=16+\min(5,\lfloor(d-1)/2\rfloor)+4l+3.
$$
This uses one [parallel fine update](../rtl/walk_lake_fine_parallel.sv), four clocks per upper plane, lane retirement and two dispatch/commit clocks. All lanes can run simultaneously, including the two lifetimes of a replacement. At most once per pitch a full transfer adds $d$ clocks. Thus an arbitrary run of $g$ backlogged comparisons costs at most
$$
 W(g)=gs+d\lceil g/P\rceil.
$$
We can ignore the two waiting places downstream and allow just one in service. The first pop is at $L$. If $s+d<C$, every subsequent pop with backlog precedes the next arrival or coincides with it. A simultaneous pop permits a write even into a full FIFO. Depth $\lceil L/C\rceil$ suffices. Once empty, the pin path bypasses storage.

Starting the clock at row $E$, the last commit is bounded by
$$
 F(G,L) = \max\{L+W(G),\ (G-1)C+s+d\}.
$$
The first term covers continuous backlog. If the server caught up earlier, even a maximum service row finishes before the next arrival, giving the second term. This reasoning permits the worst syndrome on *every* row.

Budget $A=16+2w$ clocks at a fence. Here $w\le16$ is the maximum run of frame-only WHEN instructions, bounded conservatively by the whole packet count. A nonterminal WHEN takes ISSUE and RETIRE. For other work, the [controller](../rtl/walk_lake_system.sv) can leave WALK, CLOSE, FOLD, select the end of a block, PAD, FINAL, RETIRE, ISSUE, SELECT and OPEN in ten edges, with room for an early meter, a terminal WHEN entering its probe, and local handshakes. MEMORY and RUNWAY start new streams of rows. This assumes resident instructions, a timely ordinary raw latch and local classical links. Program loading precedes the first row. Any other required interface delay must be charged at admission.

The [admission check](../php/walk_lake_buffer_bound.py) requires
$$
 C\ge s+d+A,\qquad (H-P)C\ge B+W(H)+A .
$$
These imply $F(G,L)+A\le GC$ for the three cases above since $W(H+P)-W(H)=Ps+d\le PC$. That restores the initial condition at each new fence, including across retries. At $d=7$ even $w=16$ leaves 11 clocks after a worst final row and all reserved control. A measurement of the bench's `boundary_slack` can be smaller since it also samples re-entry to ordinary streaming *within* a recovering guard.

| $d$ | T / Y sweeps | T / Y clock bounds | $B$ | Minimum $C$ | Chosen $C$ | Launch / MY peak rows | FIFO depth |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 7 | 3 / 4 | 2611 / 3399 | 4000 | 89 | 100 | 40 / 56 | 64 |
| 9 | 4 / 5 | 4026 / 4962 | 5000 | 92 | 100 | 50 / 70 | 128 |
| 11 | 5 / 6 | 6608 / 7867 | 8000 | 95 | 100 | 80 / 104 | 128 |
| 13 | 6 / 7 | 9098 / 10554 | 11000 | 97 | 100 | 110 / 138 | 256 |
| 15 | 7 / 8 | 10556 / 12012 | 13000 | 99 | 100 | 130 / 162 | 256 |
| 17 | 8 / 9 | 15507 / 17397 | 18000 | 103 | 110 | 164 / 200 | 256 |

These sizes use $p=2\cdot10^{-6}$ and occupied idle rate $p/10$. Recompute them if the installed graph changes. At $d=17$ the selected hardware model uses 110 clocks per round, e.g. 110 MHz for a microsecond cycle. The offline `certify` function refuses a profile that lacks time or space **before** operation. A different period with fixed physical clocks may change the quantum error model. Low-level bench options can bypass admission to test overload. Such an overrun is a diagnostic, never an assumption that freezing the quantum device is free.


## Station algorithm

Use the [checked detector graph](walking-lake-source-bound.md#graph-hypotheses) after parallel edges have been resolved. Keep the full signed label of each selected edge, including its open check bits. The solver also works with the verified unit-cost graph. Add **one** ground vertex for optimization, retaining each separate boundary edge. We need a subset with the measured odd internal vertices, a T-join. Ground has target parity equal to the XOR of the internal targets.

1. Begin with singleton clusters. Freeze the partition at the start of each sweep. A cluster is active when it has odd internal parity and excludes ground.
2. Take **every** intercluster edge incident on an active cluster. Contract every connected component of this batch and retain a spanning forest. Prefer active-active edges, then rank by the installed weights with a fixed tie order. The rank never certifies optimality.
3. For each contraction round every current representative chooses its least eligible outgoing edge within that frozen batch. Strict ordering rules out directed cycles longer than two. Keep only one pointer in each mutual choice. Record one edge per disappearing representative, then double pointers to get new roots. Each still nontrivial batch component at least halves its representative count per round. With $V$ vertices including ground, $q=\lceil\log_2 V\rceil$ rounds of at most $q$ pointer doublings suffice. There are at most $V-1$ retained edges in total.
4. Stop when every cluster is even or contains ground. A surviving active cluster has a nested active ancestor at every preceding sweep by parity. Follow this ancestry back to a hit. Each sweep included all edges crossing that active ancestor, so after $r$ sweeps the cluster includes the radius-$r$ ball about the hit. Thus the maximum graph distance to ground bounds the number of sweeps in grounded components. For closed components use the number of ungrounded vertices as a safe bound since a feasible whole component is even. Take the larger of the two bounds as $R$. This is computed offline. Invalid odd closed inputs fail verification.
5. Solve for the unique parity subset of the retained forest. Replace each edge by opposite arcs. Order the incoming arcs cyclically at each vertex. The successor of an arriving arc is the reverse of the next arrival in that order. Each tree has a single tour, as adding a leaf just inserts a detour. Mark one arriving arc per vertex with its target parity. Use doubling to find a minimum arc per tour, cut after it, then double again to XOR inclusive suffixes. The XOR of the suffixes on opposite arcs of an edge gives the parity on one side of the tree cut. This holds across the cut in the tour because each whole tree is even. Select exactly those edges with odd side parity, verify the syndrome, and XOR the labels of **those edges**.

This is a bounded alternative to the local weighted solver. It may select a different legal correction on the same input. An optimization library can be omitted entirely. If allowed to speculate alongside it, only a wholly verified alternative ready by the same deadline could be used. A partial solve supplies no labels.

## Why the correction is locally affordable

A global constant-factor approximation would be [insufficient](walking-lake-matching-review.md). Here is a stronger per-witness bound. Let $P_0$ be the chosen parity subset and $D$ **any** comparison join with the same internal parity. For example, take the XOR of the bounded local comparison paths of the physical faults. We build a counting forest $U$ containing $P_0$. No added edge contributes to the output.

Start at $U=P_0$. Visit the frozen sweep partitions in reverse chronological order. Within each nonground cluster $X$, connect all the $X$-ends of edges of $U$ crossing $X$. Use the minimal subtree of the retained forest inside $X$. Such a tree exists since every cluster was connected by contractions. Never do this inside the ground cluster. Earlier-in-time partitions refine $X$ and can add no new crossings of its cut. The [audit code](../php/walk_lake_bounded_join.py) reconstructs these auxiliary edges given a comparison join. The hardware does not need this trace.

Split every ground edge back into its **own** stub. Let $W$ be one component of $U\cup D$ using these separate stubs. Claim
$$
 |U_W|\le 4|D_W|.
$$

* Fix one sweep and contract its clusters in the full retained forest. The crossing edges in $U_W$ are a subforest since these contracted clusters are disjoint subtrees. The single contracted ground vertex here is only for counting degrees. All $U$ crossings at a nonground cluster that has any crossing in $W$ belong to $W$, by the connectors.
* An inactive nonground cluster cannot have crossing degree one. Initially its $P_0$ degree is even. A connector joining two crossing ends inside a coarser cluster can neither create a lone crossing from zero nor remove an edge. A path through the finer cluster brings two crossings. A path ending there uses an endpoint already incident on a crossing of the coarser cluster, hence also of the finer one. Connectors in this partition or refinements add no crossings at its cut. This proves the degree claim also after restricting to $W$.
* Let $a_i$ count active vertices incident on these crossing edges at sweep $i$. Their total degree is at most $2a_i$ by the forest degree sum, since every other nonisolated vertex has degree at least two except possibly the single ground vertex. Each edge of $U_W$ was selected into the forest at a sweep when it touched an active crossing endpoint. Therefore $|U_W|\le2\sum_i a_i$.
* Each counted active cluster has odd $P_0$ crossing parity and all these crossings are in $W$. At each internal vertex the odd incidences of $P_{0,W}$ and $D_W$ coincide, so at least one edge of $D_W$ crosses this active cluster. A comparison edge can pay in just one sweep. As soon as it crosses an active cluster, its two ends merge in that batch. It pays at most twice, once at either end. Hence $\sum_i a_i\le2|D_W|$, proving the claim.

Now restore all comparison paths before cancellations, with each intact physical fault connected to its paths, including faults with several separated hit pairs or no hits. This can only merge the groups just bounded or add groups of physical faults with their own bounded comparison cost. Thus $k$ physical faults in a resulting witness pay for $O(k)$ selected edges and connectors. The detector incidence, physical lifts and comparisons have bounded local support by the same hypotheses as the [source argument](walking-lake-source-bound.md). Connectors provide counting incidence only. Only real faults and the **selected** lifted edges enter the Pauli calculation. There is no shared boundary connection in the physical witness. This supplies the componentwise step for the bounded solver, conditional on the graph and signed port hypotheses, including their reverse-reader versions.

## Parallel clock model

Each word holds a constant number of vertex and edge indices, ranks, flags and parities. Assume one masked equality, single control stage, or level of a four-input word reduction (minimum with payload, multiplexer, XOR, OR) per clock. Use parallel reductions with replicated fanout and local indexed reads by equality mask and reduction. All vertices, candidate edges and output signs can operate together. This is expensive within one stationary instrument. A straightforward implementation can use quadratic switch fabric in the local graph size, with $O(V+E_g)$ live algorithm records plus fixed incidence, report and label tables and reduction registers. No random-access read with arbitrarily many free ports is required. Neither fanout timing nor physical resource fit is established.

Let $E_g$ count graph edges and $M$ bound report count. Write $h(x)=\lceil\log_4 x\rceil$, $j=h(V)$, $a=h(E_g)$, $k=q+1$, $b=h(2V)$. These are the reservations in [`size_station`](../php/walk_lake_buffer_bound.py).

| Operation | Clocks | Allocation |
|---|---:|---|
| Active labels | $2(j+1)+2$ | Group targets by representative, exclude ground, broadcast, form the edge batch. |
| One contraction | $10+2j+(q+2)(j+1)$ | Incident minimum at vertices then masked minimum per representative. All degrees are below $V$. Indexed reads for reciprocal choice, $q$ jumps and remap. Ten further stages allow masks, comparisons, pointer setup and commit. |
| Forest | $R(\mathrm{active}+q\cdot\mathrm{contraction})$ | Run the maximum even if no hits. |
| Peel | $(2k+5)(b+3)+4$ | Two arcs per disappearing representative. All-pairs masked minimum finds cyclic successors and first arrivals. Two passes of $k$ jumps, with five such slots for setup, marks, cycle break and readout, plus final parity and staging. |
| Interface | $16+h(M)+2j+2a$ | Extract comparisons, map selected records to edge enables, XOR boundary and label buses, verify internal parity, latch and handshake. |

Round the larger T/Y total to the next thousand clocks. The reverse reader reuses the Y graph. Sizes above use the compiler's checked graph, including any fallback. No operation depends for its deadline on low weight, a short path, early termination or rejecting rare inputs.

The RTL range here is odd $7\le d\le17$. For a scaling construction, recompute $R$ and the [calendar](../php/walk_lake_patient.py), grow the plane count and choose $C$ by the same inequalities, then size the FIFO. The station depth is $O(R\log^3 V+\log M+\log E_g)$ word stages with the stated parallel resources. Even $R\le V$ yields polynomial resources for a polynomial graph. A fixed 100 MHz classical clock at every distance does not follow. A slower implementation must charge extra communication, gate depth and serialization before using the same admission test.


## Reproducing the protected runs

Use the [walking dependencies](../requirements-walk.txt) and Icarus Verilog. The Gidney Y circuit masks are included. The `--stations` option runs a four-instruction program at each listed distance, checking separate T and Y launches followed by MY with an X replacement, then MY with immediate Z replacement. The `--rtl` option also runs the two original direct-T jobs at $d=7$ with the full station reservation. Omit both options for graph sizing only.

~~~sh
python -m unittest tests.test_walk_lake_buffer_bound tests.test_walk_lake_source_certificate
python -m php.walk_lake_buffer_bound 7 9 11 13 15 17 --rtl --stations 7 17
~~~

| Protected program | $d$ | Launches | MY | Peak launched / read rows | Checked detector hits | Late acquisitions | Residual |
|---|---:|---:|---:|---:|---:|---:|---:|
| Raw direct, seed 29 | 7 | 1 | 1 | 40 / 56 | 28 | 0 | 0 |
| Factory retry, seed 1 | 7 | 60 | 1 | 40 / 56 | 6443 | 0 | 0 |
| Four stations, seed 29 | 7 | 2 | 2 | 40 / 56 | 28 | 0 | 0 |
| Four stations, seed 29 | 17 | 2 | 2 | 164 / 200 | 158 | 0 | 0 |

The direct runs reached the terminal probe after 4,368 and 419,104 physical rounds respectively (39 and 3,742 laps). The struck first factory attempt returned check 3 and the second returned 0. Both runs returned local bits 3. Comparing the full branch operator with the target gave maximum absolute entry error below $8\cdot10^{-17}$. The [archive](walk-lake-station-budget.json) records wires, seeds, controller and decoder checks. Empty intervals can be compressed by the simulator. Every queued station acquisition and its delayed delivery are clocked, including empty rows.

The tests also drive nonzero T and Y sign and face corrections, saturate all 64 slots, and force a one-clock miss by withholding a return until clock 6,401. They check the worst service recurrence at every pitch phase, dense graphs with all comparison edges present, exhaustive comparison subsets on small graphs, and a 257-edge chain. The [reader witness](walking-lake-reader-witness.md) compares the two solvers on identical selected inputs. A clean terminal syndrome can accompany a wrong logical sign. These checks give no comparative logical error rate.

