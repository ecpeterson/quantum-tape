# The double tape on one clock

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

This distance-seven [15-to-1 distillation experiment](walking-factory.md) follows physical gates, reports, detector events, the filter and hierarchy, sign registers, the Pauli frame, adaptive control and the reply on one comparison clock. The [50-lap factory](walking-route.md) combines the same five Clifford gates with different surgery schedules. Its shots use a different physical circuit even when the seed agrees.

## What the two CNOTs do

The computational basis labels below describe the coherent map on a superposition. Signs and the Pauli frame are tracked separately.

Starting at (a, b, c, d, e), CX0 adds D0 into D1 and XC1 adds D2 into the same target. The numeral identifies the left slot of the pair, and X marks the target. D1 now holds p = a ⊕ b ⊕ c. The next three instructions exchange three different neighbor pairs, moving p to D4. Its T phase therefore depends on p. The next iteration starts at (a, c, d, e, p), so the same two gates produce a different parity. The [15-rotation recurrence](walking-factory.md#the-loop-is-the-routing-algorithm) eventually restores the original slot labels.

Each SWAP is one native three-window surgery. In lap 4 the XX join at +0…6 transfers p from D1 to W1. The two ZZ joins at +7…13 carry c from D2 to D1 and p from W1 to W2 simultaneously. The final XX at +14…20 takes p up to D2. At +21 both work sites are free. The 91 subsequent comparisons keep the data protected and moving. As with the other routing gates, the Pauli register commits later, at +161.

## Reading a round

One pitch spans 16 columns. Seven pitches make a lap of 112 comparisons. DIN starts the clock at zero. Lap 1 begins at 112. In lap L at offset r the clock is 112L + r. The work tape supplies fresh patches for the moving surgeries. The separate Y circuit follows its own schedule until handoff.

The decoder uses a grid for each active set of possible sign changes. A survivor can be promoted twice. The three grids fire every one, two and four comparisons. A right exit contributes the grid mask. A left exit contributes zero after the initial sign choice. These grids are a [projection of the signed detector graph](walking-hierarchy-factory.md#how-the-factory-interprets-an-unfinished-correction). The packet folds the local surgery byproducts into the ten transport signs and carries the extra information for that operation.

The command word crosses a modeled tree of diagonal relays from (80, 0). Each of the six serial bits travels one hop per comparison. The maximum distance is 56 hops. The external program input is the single DIN pulse. DOUT returns done, accept, X₀ and Z₀. The [35-lap controller](walking-early-rtl.md) uses a protected local multicast. The recorded controller chooses S or DUMP and eventually ACCEPT or REJECT. The comparison against a controller using raw signs ends at the first different choice. Every later measurement belongs to the decoded branch.

## Where the classical state lives

The proposed storage layout puts the master at (80, 0) and the two-round filter near the moving check addresses. At lap 7 +12 of seed 61007 a parent updates. On the next comparison its stored word moves from (77, 3) to (78, 2). Its age stays fixed because the parent computes on even comparisons.

The layout extends the [single-sector shift experiment](walking-slide.md). Each pitch uses **68 assigned addresses** in the data half of the cylinder, 24 + 8 + 2 per axis. The fabric stays at fixed lab sites. Each comparison transfers the word at (x, y) to ((x + 1) mod 112, 2 floor(y/2) + ((x + 1) mod 2)). This includes the slow parents even when they skip arithmetic. Each cell can contain a defect, message fields and promotion or intake bits. An address count alone gives neither the required gate area nor the wire bandwidth.

For a level with width w and stride s, let i = 1…w and let j start at zero. The following is the address rule for the recorded masks. The slot is the highest numbered data bit in the mask's X or Z sector. Thus the CNOT can relabel X₂ as X₁ ⊕ X₂ in D2, and the T can extend X₄ to X₄ ⊕ a in D4.

~~~text
a = 7 − (2i − 1 − w)s
b = 2j + ((i − 1) mod 2)      on L0
b = min(7, 2js + s − 1)        on L1 and L2

X bank   use (a, b) directly
Z bank   replace (a, b) by (2(b XOR 1), floor(a/2)) on L0
                         or (2b + 1, floor(a/2)) on L1 and L2

lab x = (16 slot + a + round) mod 112
lab y = 2b + (lab x mod 2)
~~~

This puts all 48 fine-grid addresses on the corresponding opposite-basis memory checks. The two banks stay disjoint through every phase. None of the live grids in the six recordings collide in storage. This test does not establish that every possible simultaneous set of correction masks fits.

Of 121 survivors, 113 enter L0 at the transported detector address, including all 107 memory hits. Seven surgery hits and one interface hit require another transfer. Three move 16 columns, three move 16 rows and two move both. At lap 14 +12 the work-tape hit needs to get from (88, 22) to (88, 6). Six further SWAP handoffs change the assigned slot of an existing grid. Routing these transfers, same-level messages, filter edges and the reductions to the controller is still open. The model assigns no extra delay to these transfers.

## Hierarchy occupancy

The factory retained a [circuit-aware filter](walking-bottom.md) before the spatial hierarchy. The [signed filter](../php/walk_dual.py) processes a new slice and two retained slices, tries pairs one or two detector edges apart, and resolves boundary exits and saved hints. [StreamRow](../php/walk_hierarchy_factory.py) passes remaining charges directly to the spatial hierarchy. It bypasses the closed-memory filter and the older bounded search. The paper's [hierarchical decoder, section 7.2](https://arxiv.org/pdf/2609.11457v2#page=83) motivates the hierarchy. The signed filter and the projection of factory graphs are adaptations.

| 41271 filter outcome | Hits |
|---|---:|
| 21,783 pairs | 43,566 |
| Direct boundary exits | 4,412 |
| Boundary hints | 305 |
| Passed to the grids | 56 |
| Total | 48,339 |

There were 54 nonempty L0 intakes, 48 L1 intakes and 16 L2 intakes. Each intake counts one grid at one update after combining simultaneous inputs. An unresolved charge or a pending promotion was present on 1,474 of 13,888 physical comparisons. Only messages remained for another 51 comparisons. In recording 821 the filter cleared all 4,950 hits. These figures measure occupancy. They do not measure the fraction of classical hardware or compute time used by the filter.

At lap 33 +72 of seed 41271 four grids coexist. D4 carries independent X and Z grids. At +78 both X₂ and X₄ exit.

The command bus at lap 6 +111 is delivering the final 1 of the T instruction 001101 to the 16 farthest sites. The other 1,776 sites have it already. The separate detector path is holding the SWAP3 hit for one more comparison.

## A correction that changes the operation

The two-fault recording extends the [quiet timing probe](walking-hierarchy-factory.md#a-delayed-correction-in-two-experiments) through the whole adaptive factory. Two X errors on occupied idles immediately before round 110 of the first SWAP3 are the only injected errors. The controller sees ordinary measurement inputs.

| Clock | What to inspect |
|---:|---|
| 782 | The faults at (63, 1) and (65, 1) produce a single Z detector at (66, 0), vertex 28156. |
| 784 | T starts. The filter hands the endpoint to level 0 with pending mask X₄. |
| 786 | The T gate changes the outstanding mask to X₄ ⊕ a. |
| 792 | The 28 earlier inputs to a and 32 inputs at the join give raw parity 0. |
| 796 | Level 1 receives the charge. |
| 814 | A right exit applies correction 1040, toggling bits 4 and 10. The stored raw parity stays 0. |
| 903 | Seven successor comparisons have arrived. The T packet closes. |
| 945 | One edge after capture, incoming X₄ = 0 and corrected a = 1 select S. The outgoing X₄ update belongs to a different register. |
| 946 | The six-bit S command begins its trip. |
| 1008 | The Y patch meets D4 at a moving ZZ seam. |
| 1169 | The Z₄ update depends on the Y sign with its 27 source measurements. |
| 14112–14115 | DOUT is 1111. All four checks passed and the receiver needs both Pauli bits. |

A complementary noisy CNOT starts with a lap-98 detection. Its outstanding X₂ survives two promotions. At lap 99 +2 the CNOT changes it to X₁ ⊕ X₂. A right exit at +28 toggles both signs. This record eventually rejects. The change to the signs can be inspected independently of the final outcome.

## Timing and scope

**The full packet has 41 comparison periods of margin.** It closes at +119 and is captured at +160. There is a [separate decision-bit deadline](walking-hierarchy-factory.md#how-far-apart-do-the-stations-have-to-be). For example, at the first T its latest bounded change is +92. With spacing 224 and 65 periods for capture, frame update and broadcast, that leaves 67 periods for that bit alone.

The five [noisy transcripts](walking-hierarchy-factory.md#what-ran) use seeds 41271, 41270, 41272, 41273 and 821. The controlled experiment uses 61007 with background noise off. These examples illustrate particular paths. Use the separate trial data for rates. The physical reports come from circuit simulation. The existing RTL meter and controller replay them with a software decoder in the loop and noiseless classical logic. The command tree uses modeled delays. These clocks establish ordering only. They do not measure a hardware decoder frequency or prove fault tolerance.

A release includes seven noisy stationary receiver comparisons. The ideal closing comparison used for scoring stays outside the controller. A rejection has seven empty decoder steps instead.

## Build and verify

Use the [walking environment](walking-factory.md#reproduce-the-machine) and Icarus Verilog. Run from the project root. The first command regenerates the five raw recordings and controller transcripts.

~~~sh
python -m php.walk_hierarchy_demo
python -m php.walk_scope_probe
python -m php.walk_scope_chip
python -m php.walk_scope_ca
python -m php.walk_scope_wire
python -m unittest tests.test_walk_scope tests.test_walk_scope_chip tests.test_walk_scope_wire tests.test_walk_scope_ca
~~~

The [consistency checks](../php/walk_scope.py) compare raw report digests, detector order, correction registers and feedback. The commands generate the [two-fault run](../php/walk_scope_probe.py), [gate library](../php/walk_scope_chip.py), [filter and grid states](../php/walk_scope_ca.py) and [controller signals and XOR inputs](../php/walk_scope_wire.py) under `build/scope`.

The [four-patch ring](walking-ring.md), [closed memory](walking-hierarchy.md), [successive ZZ surgeries](walking-hierarchy-carry.md) and [ideal seed-fault controls](walking-factory.md) use their own circuits or input assumptions.
