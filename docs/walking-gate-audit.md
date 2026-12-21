# Both Pauli frames through the factory route

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

[Physical audit](../php/walk_gate_audit.py) · [Distances and replayable examples](walk-gate-audit.json) · [Hook controls](walking-hooks.md) · [Tests](../tests/test_walk_gate_audit.py)

**The native walking schedule preserves distance in all the tested CNOT and SWAP circuits.** The five-patch test uses the first five actions of one factory iteration, ending immediately before the T injection. Each action occupies one full lap. After the three surgery windows, the patches keep walking to the next launch. The only common-basis preparation and readout occur at the ends of the five laps.

## What moves

Let xᵢ and zᵢ denote pending X and Z on physical slot i. A Z measurement sees xᵢ as a sign change, and an X measurement sees zᵢ. For a CNOT with control c and target t, XOR `x[c]` into `x[t]` and `z[t]` into `z[c]`. For SWAP, exchange both pairs. Add the fresh surgery byproducts and the walking corrections **after** each gate. Reversing those steps can copy a fresh byproduct onto the wrong wire.

The route is CX0 → XC1 → SWAP1 → SWAP2 → SWAP3. Slot 0 controls slot 1, then slot 2 controls slot 1. The three swaps carry slot 1 to slot 4 beside the injection dock. Before adding fresh signs, its action is

    x′ = (x₀,       x₂,       x₃, x₄, x₀ ⊕ x₁ ⊕ x₂)
    z′ = (z₀ ⊕ z₁, z₂ ⊕ z₁, z₃, z₄, z₁)

For example, a Z correction on slot 1 arrives on slots 0, 1 and 4. An X correction there arrives on slot 4 only. This asymmetry matters even when the decoded physical syndrome is empty.

We checked signed propagation on open quantum inputs. Each bare tile had to pass all 15 nonidentity two-qubit Pauli flows, including products carrying a minus sign. The full route had to pass X, Y and Z on each output. We computed their input images by inverting an ideal logical Clifford tableau and their measurement signs from the factory's own packet rows. Stim checked the resulting flows against the physical gate stream. All 390 checks passed.

## How many faults can hide?

The common-basis tests close the inputs and outputs separately in X and Z. The detector rows at each lap transition XOR the departing check sign with the corresponding arriving check sign. No physical probe, fresh initialization of the full register or noiseless comparison is inserted between gates. The measured quantities are five corrected logical signs at the end.

| d | Moving rounds | Physical readings | Detectors | Fault locations | Minimum for each of five X and five Z signs |
|---:|---:|---:|---:|---:|---:|
| 3 | 280 | 16,399 | 11,776 | 136,446 | 3 |
| 5 | 420 | 64,485 | 52,992 | 526,180 | 5 |

Each row gives counts for one choice of readout. At d = 5 the Z readout has 124,027 distinct projected fault signatures and X has 123,999. There were no projected hyperedges or interior cycles with nonzero logical mask. We counted active CNOT faults, preparation and measurement flips, and occupied-site idle faults using the [physical lower bound and Stim replay](walking-hooks.md#why-these-minima-are-sharp-for-the-tested-circuits). Every reported minimum has a witness on distinct physical locations. Other logical signs may also flip.

## A control that damages the distance

We also closed each two-patch gate individually, allowing two rounds of walking before and after the three windows. The pair straddled the wrap on a seven-pitch cylinder. We tested both gait phases. All three gates and both output slots gave the same distances in each column.

| d | Native, either basis | Exchange, Z readout | Exchange, X readout | Exchange with affected CNOTs ideal, either basis |
|---:|---:|---:|---:|---:|
| 3 | 3 | 2 | 2 | 3 |
| 5 | 5 | 3 | 4 | 5 |
| 7 | 7 | 4 | 6 | 7 |
| 9 | 9 | 5 | 8 | 9 |

The control exchanges the second and third physical CNOT layers in every round of the three windows. A tableau comparison verifies the noiseless product at each exchange. The last column removes just the active fault channels in those layers. The results support retaining the original order for both frame axes.

These are silent-fault distances for the listed physical experiments. A decoder can still fail with a visible syndrome at lower weight. The measurements do not establish a threshold or bound faults in the raw T state, the Y source or the adaptive feedback.

## Can the decoder correct pairs at the handoffs?

[Packed replay](../php/walk_dual_audit.py) · [Complete results](walk-dual-audit.json) · [Tests](../tests/test_walk_dual_audit.py)

At d = 5 we prefixed one lap of ordinary walking to the same five-lap route so the first CNOT also had a live predecessor. For every launch we included signatures whose first detector fired at offsets −3 through 17. This includes all three surgery windows and three rounds of walking on each side. We included spectator slots. The second signature started zero, one or two rounds later. Pairs include repetitions.

| Trial | Projected inputs | Live hit at register handoff | Wrong final sign | Promoted |
|---|---:|---:|---:|---:|
| Single | 71,416 | 7,094 | 0 | 0 |
| Pair | 61,630,730 | 10,302,062 | 0 | 0 |

The physical gate stream supplies the input hits and the independently propagated output signs. The decoder sees only the hits. Each trial uses the actual rolling rule, packing similar trials into parallel bits and transferring pending hits, hints and corrections when the two packet registers change roles. In 1,288,254 pair trials a nonzero correction was already present in the incoming register. The rule made 2,637,450 pairings across lap boundaries.

Every single cleared by its third clock. Signatures starting at least three clocks apart therefore reduce to independent decisions in the tested region. Counts are sums over separate X and Z projections of the circuit. A mixed Pauli can participate in both. The numbers count distinct projected inputs, with no weighting by physical fault likelihood. The test excludes the long idle stretches, injection and readout. A smaller d = 3 control with WAIT and CX0 has failures on pairs and none on singles.

## What reaches the upper layer?

[Triple replay](../php/walk_dual_wave.py) · [Physical faults, detector IDs and packets](walk-dual-wave.json) · [Regression tests](../tests/test_walk_dual_wave.py)

Two deliberate fault triples leave two endpoints each. Each example uses Stim on the full five-lap route, the production decoder on the two affected CNOT laps and exact frame transport on the remaining three quiet SWAPs. Both use X readout. In a correction mask, bits 0 through 4 denote X and 5 through 9 denote Z.

* **A hit survives the classical handoff at d = 5.** Flip the X preparation on wire 304 at tick 511, then apply Z to the targets of CNOTs 261→303 at tick 513 and 301→260 at tick 519. Only D10775 and D10885 remain, in rounds 86 and 87 of the scored circuit. At the handoff after round 88, the first hit has entered the upper decoder and the second is pending in the front. The stored state identifies them as XC1 detectors 323 and 433. The second promotes in round 89 and they pair in round 91. The predicted and physical masks both equal zero.
* **A pair spans the two quantum laps at d = 7.** Flip X preparations at ticks 667, 673 and 679 on wires 518, 463 and 519, respectively. D27742 fires in round 111, the last round of CX0. D28570 fires in round 114, the third round of XC1. The two hits promote in rounds 113 and 116 and pair in round 118, the final tick before committing the CX0 packet. CX0 gets zero and XC1 gets 64, a Z on slot 1. The three SWAPs carry this correction through masks 128, 256 and 512. The physical X readout reverses only on slot 4, as predicted by this final Z correction.

These examples check state transfer and upper-layer routing on selected inputs. At d = 5, three faults are already beyond the guaranteed correction capability even for an optimal decoder.

Regenerate the reports in the walk environment with

```
python -m php.walk_gate_audit > docs/walk-gate-audit.json
python -m php.walk_dual_audit > docs/walk-dual-audit.json
python -m php.walk_dual_wave > docs/walk-dual-wave.json
```
