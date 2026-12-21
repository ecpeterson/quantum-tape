# One continuous decoder through a 15-to-1 factory

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

The [high-noise follow-up](walking-failures.md) investigates the rolling rule below and tests a replacement on the same machine.

[Gate and hook audit](walking-gate-audit.md) · [Circuit noise trials](walk-dual-trials.json) · [RTL results](walk-dual-rtl.json)

**A single high sample on DIN launches the job.** The controller tracks X and Z on five moving logical qubits. It spends 75 laps on adjacent Clifford gates, 15 on T injection, 15 preparing Y during a wait, and 15 consuming or discarding Y. INIT, CHECK, one output wait and EXIT bring the total to 124. At distance five there are 84 comparison rounds per lap, each with six physical layers. The program includes one T seed per iteration. It uses the [existing double-tape layout and 15-to-1 parity tour](walking-factory.md).

The noisy quantum simulation executes the branches selected by this decoder. Separately, we recorded physical measurements and ran the whole classical feedback path in SystemVerilog. The RTL computes its own comparisons, corrections, Pauli frames, S requests, acceptance and serialized output. The replay assumes the fast clock can finish each row before the next slow edge. The serial implementation is too slow for a plausible one-microsecond round at its worst-case work per row.

## Two events in seed 821

* **Lap 10**. The detector in the last round of CX0 pairs with one in the first round of XC1. A different XC1 hit in round five is still live at the CX0 decision. Clearing the decoder at either gate boundary would lose information.
* **Lap 25, correction x1**. The pending X travels through D1, D2, D3 and D4. At lap 31, the decoded controller requests S. Replaying raw signs alone from INIT would request DUMP. Seven edited bits contribute to the difference by XOR. The comparison stops at the first disagreement because the subsequent physical records belong to the selected branch.

The example is a simulated distance-five run with circuit probability 0.0001, idle probability 0.00001 and no extra seed Z flips. The second diagnostic tape uses a deliberately high seed probability of 0.1 and happens to have exactly one such flip. Neither example is a statistical estimate.

| Raw tape | Detector hits | Edited X / Z / other packet bits | S / DUMP | CHECK | DOUT |
|---|---:|---:|---:|---:|---|
| 821 | 1,800 | 56 / 58 / 1 | 9 / 6 | 0000 | 1111 |
| 822 | 1,749 | 49 / 60 / 0 | 10 / 5 | 0001 | 1000 |

The four return bits are completion, acceptance, X₀ and Z₀. A released patch accompanies its frame. A rejected patch is measured and discarded. Neither the 271-bit readout bus nor the six-bit internal instruction code adds external program pins. The physical reports in the tapes are the only data input to the classical processor beyond the start pulse, clocks and reset. The quantum device is simulated separately. The tapes cannot answer a counterfactual branch after divergence.

## What crosses the boundary

[Rolling rule](../php/walk_dual.py) · [Single-row interface](../php/walk_dual_live.py) · [Signed physical channels](../php/walk_faults.py) · [Raw reports](../php/walk_raw.py)

The lower ribbon supplies work patches. Each logical pair gate takes three d-round windows. For a CNOT, measure XX between the target and a fresh lower patch. Measure ZZ between the upper patches and read the old target in X. Prepare a fresh target in Z, measure XX vertically again and read the lower patch in Z. Reverse the roles for XC. SWAP uses a downward XX, two horizontal ZZ surgeries in parallel, and an upward XX. The two axes of the logical Pauli frame transform differently. For a control c and target t, update the old frame by

    x[t] ← x[t] ⊕ x[c]          z[c] ← z[c] ⊕ z[t]

SWAP exchanges both coordinates. Then add the inferred byproducts and walking signs. The first ten packet bits hold five X corrections and five Z corrections. The other four can hold the injection parity, the Y eigenvalue or four retiring X readouts. Pair byproducts are already folded into the first ten bits. The incoming X on D4 and the decoded T parity determine whether to use S. The measurement sign and Y eigenvalue during S also affect the Z frame. CHECK uses the four corresponding Z frame bits when interpreting X readouts. D0's final X convention converts the ideal output from T dagger to T.

The [physical audit](walking-gate-audit.md) checks the signed flows independently. All ten end signs retain distance d on the uninterrupted five-gate route for d = 3 and 5. Both CNOT directions and SWAP individually retain d through d = 9 in the tested schedules. The native CNOT order matters. Interchanging two middle layers can leave the noiseless operation unchanged while reducing the Z distance to (d+1)/2. We retained the native order.

### Two packet registers

1. The meter XORs the last stabilizer signs of one lap with the first contractions of the next. Each physical comparison enters the decoder once. Any simulator probes cancel before this point.
2. Each compiled graph edge carries a mask saying which signs change. There are two 14-bit destinations, current and successor. If a candidate path crosses a handoff, XOR the edge masks, preserving their destinations. This removes the need to find one global boundary convention for the whole adaptive circuit.
3. At the shared detector row, equivalent edges use the successor's sign convention. Keep edges present only on the departing side as well. For instance the mixed Y source contributes ten additional two-detector links at d = 5. For a late hint that still references the old frame, conjugate it through the new gate. An X entering T on D4 flips both the parity and the outgoing X. A delayed Y sign becomes a Z on D4 if S consumes the resource. A discard drops that sign.
4. After d successor rows the older packet is final. Rotate the two registers. Keep fresh detections, still-relevant hints, promoted charges and the partial successor packet. The batch implementation reindexes these by shot when S and DUMP split and rejoin. It ignores the already-consumed prefix in the simulator's overlapping arrays. The live implementation accepts just one row at a time. The successor becomes known at the master's issue edge.

The controller samples a completed packet in the following lap at offset W/2−7, with W = 7(2d+2). It can issue the dependent instruction one clock later. In the accepted example six pairs straddled physical lap boundaries. Across the bank changes 55 hits remained live and four shifts already had a nonzero next correction. Release sees d **noisy** receiver rounds. The final ideal syndrome used to score recovery never enters the controller.

### What changed in the automaton

The three-row front generalizes the [previous two-tick rule](walking-carry.md). At age two it prioritizes one-edge pairs with low endpoint degrees, then two-edge paths. An earlier match that could have been an exit leaves an alternative signed exit hint. Remaining hits can take short paths to a boundary. The signs now live on individual paths. Both Pauli sectors run together. The ordinary CSS routing graph keeps them separate, while the fixed Y station can have mixed links.

For surviving hits I used a **bounded search on the signed detector graph**. The previous rectangular Lake layers assume a particular shape of the moving seam. The new upper rule lets the oldest promotion look for another promotion through at most d−2 links, including vacant sites. It takes the first compatible path in breadth-first order or uses a precomputed shortest boundary exit. It settles a hit born at r by r+d. The RTL compiles the paths to a fixed list of tests. No matching solver participates in either implementation. The upper rule has a range cutoff at each distance and lacks Lake's unbounded final layer. It has no threshold proof.

The graph compiler uses Stim's decomposed model at nominal probabilities 0.001 and 0.0001, including for other sampling rates. It prefers the label with the highest summed component rate in an ambiguous group. Sampling retains the original correlated gate faults. A silent seed fault cannot be identified this way. An opposite-sign seed is an input to the distillation problem.

In the [distance-five routing audit](walk-dual-audit.json), 71,416 single signatures and 61,630,730 interacting pairs gave zero wrong frame bits. These are projected signatures with first detections from three rounds before each gate through three rounds after the surgery windows, partners starting up to two rounds later, and both separate readout settings. This excludes injection and the long walking tails. None needed the upper rule. Two [physical fault triples](walk-dual-wave.json) do exercise it. At d = 7 a pair across CX0 and XC1 produces mask 64, a Z on D1, on the last permissible clock. The three SWAPs transport that correction to D4. The final physical readout confirms it.

## End-to-end simulation

[Results by seed and decoder](walk-dual-trials.json) · [Experiment](../php/walk_dual_trials.py) · [Exact five-wire dynamics](../php/walk_logical.py) · [Noise assumptions](walking-noise.md)

Every reset, gate and measurement is subject to the circuit model with probability p. Occupied idle sites depolarize at p/10 per layer. Each raw T independently incurs an additional Z with probability 0.001. We assume reliable classical logic. The simulator maintains the true instrument and the decoder-driven controller separately. It continues on the chosen branch even after a wrong S request. It samples the four X readouts jointly and scores the recovered D0 state after the noisy receiver and ideal final closure.

Each cell below reports **unit fidelity / accepted**, with unit fidelity rounded within 10⁻¹⁴. The infidelity column averages 1−F over all accepted outputs for the rolling decoder, including partial overlaps. Matching uses the prior overlapping-window decoder. Both runs use the listed circuit model and the same seed parameters. After branch divergence the samples are not paired.

| p | d | Attempts per decoder | Continuous | Mean accepted infidelity | Matching |
|---:|---:|---:|---:|---:|---:|
| 0.0001 | 3 | 1,000 | 750 / 777 | 3.15% | 828 / 847 |
| 0.0001 | 5 | 1,000 | 950 / 950 | 0 observed | 960 / 960 |
| 0.0001 | 7 | 500 | 471 / 471 | 0 observed | 474 / 474 |
| 0.001 | 3 | 1,000 | 13 / 64 | 54.69% | 19 / 69 |
| 0.001 | 5 | 1,000 | 21 / 67 | 48.51% | 79 / 124 |
| 0.001 | 7 | 500 | 9 / 35 | 51.43% | 244 / 257 |

**The low-noise result supports continuing experiments.** Zero observed errors among 950 accepted shots still permits a non-unit-fidelity fraction of approximately 0.315% at a one-sided 95% binomial upper limit. This cannot resolve the small intrinsic error rate expected from good distillation. The d = 5 run included 6,216 pairings across lap boundaries and 42,408 live hits at register shifts. Only one hit reached the upper rule. Sixteen attempts had at least one wrong S request. That diagnostic compares instruments at a particular cut, so it need not imply a bad recovered state.

**At p = 0.001 this decoder is unsuitable for the factory.** At d = 7 it promoted 8,950 hits, paired 486 promoted pairs and sent 7,978 to a boundary. Only twelve of those promoted pairs straddled lap boundaries. The matching reference recovered 244 unit-fidelity outputs in 500 attempts. The [follow-up experiment](walking-failures.md) tests the effect of irreversible short matches on common physical prefixes.

## Hardware

[Processor](../rtl/walk_dual_processor.sv) · [Decoder RTL template](../rtl/walk_dual.sv.in) · [ROM compiler](../php/walk_dual_rtl.py) · [Replay bench](../php/walk_dual_bench.py) · [Frame controller](../rtl/walk_frame_trace.sv)

The implemented processor is fixed at d = 5 with a single wait lap for each adaptive dependency. It covers all 18 transitions in the resident program, including every allowed S, DUMP, ACCEPT and REJECT continuation. Each transition uses the same detector logic regardless of the measurement record. The read-only tables are addressed by the current and previous measured operation and the comparison round. The tables describe allowed tests. The circuit stores occupancy, computes neighbor counts and resolves competitions from actual detections.

| Signal | Role |
|---|---|
| `din`, `dout` | Issue a single start pulse on slow clock 0. Read completion, accept, X₀, Z₀ on clocks 10584 through 10587. |
| `clk`, `fast`, `rst` | Phase-related comparison and decoder clocks. Apply synchronous reset on both. |
| `valid`, `active`, `step`, `bits[270:0]` | Internal readout transfer. Present the indicated physical row in circuit order before the rising comparison edge. |
| `busy`, `fault` | Allow the row to settle, then service it on fast edges before advancing the comparison clock. An overrun latches a fault and suppresses the reply. |
| `done`, `frame_done` | Internal markers for completion of the program and the last frame update. |

The [two RTL runs](walk-dual-rtl.json) checked 1,272,942 detector bits on acceptance and 1,270,962 on rejection. Every issued code, packet, frame, adaptive decision and reply matched the simulated trajectory. No decoder answer was supplied to the circuit. A separate [dense test](walk-dual-stress.json) drives arbitrary detector patterns and the d = 5 fault triple. Both packet banks, pending hits, promotion locations and validity agreed with the software after every one of 3,370 rows. This is a functional check on synthetic patterns.

The serial machine uses 164 distinct row programs and 959,796 instructions of 54 bits each. It took 9,988,724 fast clocks to process the 10,421 rows of tape 821. The peak was 21,289 clocks in a single row. The testbench waits on busy. At a one-microsecond comparison period the peak would demand over 21 GHz in this implementation. Stretching the classical benchmark clock does not simulate any extra quantum waits or their noise.

A [dependency analysis](walk-dual-parallel.json) of the same ROM places tests that touch disjoint pairs in parallel, preserving order at every shared endpoint. A hint only matters for a surviving hit. Concurrent hints combine by minimum, and packet updates combine by XOR. With parallel degree counts and reductions, this gives **at most 129 abstract steps per row** and up to 149 simultaneous pair tests. It omits reduction-tree delay, routing, table delivery and the cost of implementing each step. This is a candidate schedule for a parallel circuit.

The [mapped co-simulation](walk-frame-trace.json) covers the readout meter, seam XOR, master and frame controller. Those components mapped to 18,921 six-input LUTs, 870 flip-flops and 12 LUT levels. That experiment feeds the RTL from the [single-row software decoder](../php/walk_dual_live.py). The full decoder and ROM were tested at RTL, with no whole-processor placement, mapping or clock-rate claim.

## Reproduction

The [RTL bench](../php/walk_dual_bench.py) checks all 124 issued commands and committed packets plus the serial reply on each run.

For the experiments below use the project root, the packages in `requirements-walk.txt` and Icarus Verilog. The repository contains the fixed Y launch masks. The [gate audit](walking-gate-audit.md) has its own regeneration commands.

```sh
python -m php.walk_noisy --decoder dual -d 5 --shots 1 --seed 821 --raw --raw-p 0 --save build/dual/d5-821.json
python -m php.walk_noisy --decoder dual -d 5 --shots 1 --seed 822 --raw --raw-p 0.1 --save build/dual/d5-822.json
python -m php.walk_blind build/dual/d5-821.json build/dual/d5-822.json
python -m php.walk_dual_rtl
python -m php.walk_dual_bench build/dual/d5-821.json build/dual/d5-822.json build/walk-rtl/dual --save docs/walk-dual-rtl.json
python -m php.walk_dual_bundle
python -m php.walk_dual_stress build/walk-rtl/dual > docs/walk-dual-stress.json
python -m php.walk_dual_parallel build/walk-rtl/dual > docs/walk-dual-parallel.json
python -m php.walk_dual_trials > docs/walk-dual-trials.json
python -m unittest tests.test_walk_dual tests.test_walk_dual_audit tests.test_walk_dual_wave tests.test_walk_dual_records tests.test_walk_gate_audit tests.test_walk_frame_trace
```

The optional mapped co-simulation uses `python -m php.walk_frame_trace build/dual/d5-821.json build/dual/d5-822.json --mapped --save docs/walk-frame-trace.json` with Yosys and ABC or YoWASP Yosys.
