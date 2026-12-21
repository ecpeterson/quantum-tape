# Two noisy rings from factory start to parity phase

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

The [Lake experiment](walking-lake-pair.md) runs a retimed version of this program with a live automaton. This study uses the earlier guarded filter. The [follow-up comparison](walking-pair-filter.md) includes a repair on exactly the same detections and a [conditional argument for the hierarchy](walking-pair-proof.md).

[Simulation](../php/walk_pair.py) · [Streaming RTL](walking-pair-rtl.md) · [Off-board compiler](walking-pair-program.md) · [Recorded shots](walk-pair-traces.json)

The [consumer proof and audits](walking-pair-consumer.md) extend the argument through the S decision and Y launch for arbitrary entangled inputs. They explain why a fair parity draw suffices for the entanglement-fidelity score and when an arbitrary input needs a different distribution.

The computer starts with five arbitrary encoded registers and an empty dock. The adjacent factory distills a T state, checks it and tries again if necessary. When the resource arrives, the computer finishes
\(\mathrm{CX}_{0,4}\, T_4\,\mathrm{CX}_{0,4}\).
This multiplies an input basis state by \(e^{i\pi/4}\) exactly when D0 and D4 have opposite bits, and returns all five labels to their original places.

**A failed batch costs 35 more noisy laps.** The first CNOT fires on lap 35 regardless of the result. D4 then holds the parity. Repeating the CNOT on a retry would erase that parity, so a waiting computer runs ordinary walking memory on all five registers. Only a successful delivery releases the two-lap tail of the program. The packet routes are [compiled off board](walking-address.md). The machine needs to remember whether it has already executed the first packet, and select release or retirement, then S or discard.

## A real rejection

In the distance-7 replay, the first four logical X checks give **1011** in F4–F1 order. The factory retires the state on F0. The next batch gives **0000**. This is a selected noise draw with no inserted fault or forced check outcome. Each lap contains 112 comparisons, numbered from zero within that lap. The global clock also starts at zero.

| Lap | Global comparison | Event |
|---|---:|---|
| 35 | 3,808 | The failed resource is measured out while the computer starts its first CNOT. |
| 37 | 4,100 | Two memory detections at 4,100 and 4,101 reach a radius-2 box. It decides at 4,111. |
| 70 | 7,728 | The replacement passes. D4 already holds the parity. |
| 70 | 7,824 | Prepare both Bell pairs. W5–D5 crosses the ring boundary. W6–W0 crosses the horizontal wrap. |
| 70 | 7,831 | Read the intervening pairs, leaving the T state on D5 up to its frame. Two comparisons align the tapes. |
| 71 | 7,840 | Start ZZ on D4–D5. A new factory job starts concurrently. |
| 71 | 7,896 | The raw logical parity is 1. The accumulated correction changes it to 0. |
| 72 | 7,952 | Discard the Y state and execute the return CNOT. |

The data accumulate **1,374 detector hits** from the beginning of the replacement attempt up to the start of its Bell preparation. Across both rings the whole request has 5,802 detections. The physical filter commits 2,409 groups. Another 32 groups resolve at radius 2 and one at radius 4. The output has unit conditional entanglement fidelity.

## What has to cross the ring boundary

The [four-edge route](walking-ring-port.md) runs along F0, W0, W6, W5 and D5. Both rings share a clock and have local quantum gates across W5–D5. There is no remote quantum link in this model.

The seam example and matched background share the same sampled noise. The first adds YY after a single CNOT at comparison 3,904, on sites (65,31) and (66,32). One comparison later the two new detections straddle the W–D boundary. The lower corners of their two-unit bins are (66,30) and (66,32). The pair is eligible at 3,909. The RTL filter commits it at 3,919, after W5 has retired. Both transfer signs change. The pre-repair parity changes from 1 to 0, but the two runs both install S and both return the intended state.

A [separate counterexample](../tests/test_walk_pair_port.py) shows why independently decoding the two lists of hits is risky. A different YY on the same seam produces three hits and transfer mask 2, a Z. The joint decoder recovers 2. Partitioning the hits by strip, running the decoder twice and XORing the answers gives 3, an X and a Z. Both separate decoders report an empty syndrome. That extra X would invert the S decision. Local exchange of information near the seam is needed for this rule. A centralized decoder is unnecessary for this particular repair.

## How the simulation works

* [Physical circuits](../php/walk_pair_parts.py) use independent gate, reset and readout faults at rate \(p\), and occupied idle faults at \(p/10\). The factory includes noisy preparation around each exposed T seed, with no additional independent fault on the seed reset. The machine uses the stationary Y source. It keeps walking under noise during checks, retirement, retries, alignment, and the subsequent S decision.
* The simulator samples Clifford faults with Stim. The [15-to-1 instrument](../php/walk_factory_theory.py) computes the conditional non-Clifford amplitudes. As in the earlier factory, the fifteen installed branches are sampled as fair bits. The signed discrepancies give the true rotation errors on that realized branch. A Z on a retiring wire swaps its two X outcomes, so evaluating the acceptance mass for all four-bit sign choices gives the distribution of the corrected checks. A uniform draw selects one outcome. Only zero releases F0.
* The [joined graph](../php/walk_pair_graph.py) indexes each shared stabilizer by time and physical center. Incoming and outgoing comparisons are XORed before filtering. Both adjoining pieces can propose repairs at that vertex. Five data patches arrive from walking memory or the first CNOT. The [Bell circuit](../php/walk_pair_port.py) supplies the sixth patch from the other strip. The [consumer](../php/walk_pair_consumer.py) takes all six together. There is no decoder reset at the handoff, during retries or between the two consumer laps.
* The filter proposes intact physical mechanisms. Unclaimed detections enter overlapping boxes in space and time at radii 2, 4 and, where the circumference permits, 8. The replay uses actual groups and labels. Cumulative lookahead is 4, 11, 25 and 55 comparisons for the guarded filter, or 12, 19, 33 and 63 in the revised replay. Lab time never wraps. The statistics below assume reliable classical processing. The [integrated replay](walking-pair-rtl.md#the-device-boundary) implements the geometry, decoder and controls in RTL and assumes an ideal memory interface. These bounds omit processing time, wire delay and queueing. The final probes close the experiment for scoring. The final sweep drains the stream at the scoring boundary. The replay records the classical clock count for each sweep.
* Each acceptance decision uses the record available before lap 35 of its attempt. In the consumer, the last selector-sensitive comparison is at offset 1. At distance 7 the guarded filter uses the prefix through offset \(1+55=56\) for the S request. The revised filter uses offset \(1+63=64\). The Y operation starts at offset 112. The two branches share their prefix even in the sampled noise. Every completed request checks its early decisions against the full record. The four original runs and the matched repair also independently replay all 96 upstream decision cuts with later detections and edges removed. The indicator for flips attributes each repair to the eventual selector using the realized branches. Rejected factory batches contribute zero to that indicator.
* The score compares the returned five-wire channel to the parity phase on half of a maximally entangled state. This catches errors on idle registers as well as on D0 and D4. It uses the accepted amplitudes even when the resource is imperfect. The raw parity includes the known noiseless byproducts before decoder repairs. Frame masks at individual cuts and differences from the reference parity coin depend on sign conventions and can cancel. The complete output fidelity is the success criterion.

## What failed

Each entry uses 128 requests with seeds 1000–1127, with no forced faults or conditioning on acceptance. The experiment stops a request after three unsuccessful attempts. An exhausted request has no returned state. All completed requests had zero pending decoder cells. An imperfect return has conditional entanglement fidelity below \(1-10^{-9}\).

| Distance | Active rate | Rejections / attempts | Exhausted | Imperfect returns / scored | Mean infidelity |
|---:|---:|---:|---:|---:|---:|
| [3](walk-pair-3.json) | 0.00003 | 2 / 130 | 0 | 7 / 128 | 5.47% |
| 3 | 0.0001 | 20 / 148 | 0 | 28 / 128 | 21.48% |
| [5](walk-pair-5.json) | 0.00003 | 5 / 133 | 0 | 5 / 128 | 3.91% |
| 5 | 0.0001 | 33 / 159 | 2 | 44 / 126 | 34.92% |
| [7](walk-pair-7.json) | 0.00003 | 0 / 128 | 0 | 1 / 128 | 0.78% |
| 7 | 0.0001 | 1 / 129 | 0 | 4 / 128 | 3.13% |

At distance 7 and \(10^{-4}\), 127 requests took 37 laps and one took 72. Decoder repairs changed the raw S request 68 times. The filter handled 156,967 groups, the radius-2 stage handled 2,132, the radius-4 stage handled five, and the radius-8 stage had no wins. Three imperfect returns had a data discrepancy during walking memory before injection. The two X errors on D3 arose on laps 20 and 6, and the Z on D2 arose on lap 17. One accepted resource was orthogonal to the target before transfer. All four had zero residual transfer and consumer masks in this convention. The poor distance-5 results and the small number of events at distance 7 preclude a threshold or scaling conclusion.

The lower-rate failure is especially instructive. In lap 31, the first two hits are a plausible isolated pair. They also overlap a competing proposal using the third hit. The filter commits the first pair and a radius-2 box carries the leftover hit to the wrong boundary. The return has a logical Z on D0 and fidelity zero. The [physical regression](../tests/test_walk_pair.py) reproduces this three-hit pattern with two faults in a WAIT lap, a ZZ after a CNOT and one bad X readout. This is one possible explanation of the sampled hits. Removing just these three detections from the full record changes only the D0 correction and recovers the target. On the isolated pattern the hierarchy alone succeeds. That comparison gives a concrete reason to study contested filter claims, without establishing the effect of disabling the filter on the full workload.

## Checks and reproduction

The [direct Stim audit](../php/walk_pair_audit.py) physically connects the six live outputs to the consumer at distance 3. It checks the 48 shared Pauli supports and removes both sets of internal probes. It compares the resulting three-lap detector and eleven-sign error model with the composed model for each fixed branch. [Both agree](walk-pair-audit.json) across 121,982 discard and 122,208 S signatures to a maximum probability difference below \(10^{-18}\). This audit begins with an accepted F0. The [tests](../tests/test_walk_pair.py) also contract the five-register score independently on all 32 basis inputs for varied complex resources and Pauli frames.

The [saved RTL records](walk-pair-rtl.json) contain the responses. For new physical runs, install the [walking dependencies](../requirements-walk.txt) and set [GIDNEY_Y_ZIP](walking-inline.md#reproduce) as for the factory. For RTL simulation also install Icarus Verilog and a C++17 compiler. The first run builds numerical circuit and geometry caches in `build/teleport-factory` and `build/pair`. Stim 1.16.0 samples can depend on machine vector width. The selected recording generator checks the demonstrated outcomes before replacing the [software fixtures](walk-pair-traces.json).

~~~sh
python -m unittest discover -s tests -p 'test_walk_pair*.py'
python -m php.walk_pair_audit
for d in 3 5 7
do
    python -m php.walk_pair_trials -d "$d"
done
python -m php.walk_pair_record
python -m php.walk_pair_rtl
~~~

