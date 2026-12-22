# How the processor changed

[Current programs and viewer](gallery.md) · [Paper companion](paper.md) · [Reproduction](reproduction.md)

The following experiments explain the choices behind the current design. Older latency, pin-count, decoder and noise results apply to the machines in their own notes. The current processor uses the [serial program](walking-lake-program.md), [timed hierarchy](walking-lake-density.md) and [forward-only two-panel port](forward-port.md). The nine recordings in the [gallery](gallery.md) share one display. Earlier stand-alone pages have been retired. Research figures, trial data, negative controls and the code for the underlying experiments remain available.

## From a tape to moving surface codes

1. **The paper machine.** The companion follows a protected instruction through [interfaces](interfaces.md), [memory and recovery](steane.md), the [physical ring](system.md) and a [teleportation grid](grid-1d.md). The [simulation guide](simulation.md) describes the arithmetic, sampling and limits.
2. **A walking ring.** Replace SWAP transport with fresh sites and moving checks. See the [first ring](walking-ring.md), [two tapes](walking-machine.md), [noise model](walking-noise.md), [hook errors](walking-hooks.md) and [locality audit](walking-surgery-locality.md).
3. **A complete logical example.** The [15-to-1 factory](walking-factory.md) led to the [fused routing schedule](walking-route.md), [conditional control](walking-early-rtl.md), [T source audit](walking-tip-audit.md) and [stationary Y schedules](walking-y-scaling.md). A raw seed is faster and carries its own error risk.

## Why the decoder changed

4. **Latency and failures.** The [local decoder](walking-local.md), [two-frame experiment](walking-dual.md), [service time measurements](walking-service.md) and [factory hierarchy](walking-hierarchy-factory.md) exposed finite-width and retirement problems. [Counterexamples](walking-failures.md) and the [timer investigation](walking-timer-origin.md) explain why a successful small shot is weak evidence about scaling.
5. **Spatial computation.** Experiments with [overlapping boxes](walking-box-decoder.md), [resident geometry](walking-resident.md), [streaming](walking-stream.md) and [earlier RTL](walking-stack-rtl.md) established useful interfaces. Several of those decoders used graph search. Their results belong to that decoder family.
6. **Multiple rings.** [Addressing](walking-address.md), [teleportation](walking-teleport.md), [paired rings](walking-pair.md), [filter trials](walking-pair-filter.md) and the [first programmable consumer](walking-pair-program.md) led to the current Bell handoff.

## Returning to a local automaton

7. **Reference and geometry.** [Reproduce the memory experiment](walking-lake.md), then compare [moving seams](walking-lake-motion.md), [overlapping geometry](walking-lake-overlap.md), [motion priorities](walking-lake-balance.md) and the [slower schedule](walking-lake-patient.md). The [full-resolution choice](walking-lake-density.md) keeps the lattice spacing fixed on upper planes.
8. **Reasoning about distance.** The [walking argument](walking-lake-threshold.md), [adaptive extension](walking-lake-adaptive.md), [reader bound](walking-lake-reader-bound.md) and [regression map](walking-lake-proof-checks.md) spell out assumptions. See the separate reviews of [erosion](walking-lake-erosion-review.md), [launches](walking-lake-launch-review.md), [matching](walking-lake-matching-review.md) and [feedback](walking-lake-feedback-review.md).
9. **Integrated programs.** The [two-ring experiment](walking-lake-pair.md) grew into a [CCZ sequence](walking-lake-sequence.md), [basis changes](walking-lake-hadamard.md), [mid-circuit feedback](walking-lake-auto-t.md) and the [direct T program](walking-lake-parity.md). The [protected controller](walking-lake-protected.md), [spatial banks](walking-lake-spatial.md) and [gate emitter](walking-lake-emission.md) now have a shared [device test](../tests/test_walk_lake_device_replay.py). The [wrong-sign records](walking-lake-reader-witness.md) preserve a known failure of the bounded station solver.
