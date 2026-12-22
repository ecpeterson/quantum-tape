# Mid-circuit measurement and an autocorrected T

The [forward-only port](forward-port.md) uses the same serial program on
eight- and nine-panel modules. Exact ticks and viewing instructions below
refer to the earlier continuous layout. See the [gallery](gallery.md) for
the current replay cues.

The [direct schedule](walking-lake-parity.md) keeps T in D4 and uses a relay, two ZZ joins and an adaptive X/Y read. This page describes the original two-CNOT implementation, still available as a comparison.

[Compiler](../php/walk_lake_program.py) · [Experiment](../php/walk_lake_auto_t.py) · [Protected runs](walk-lake-auto-t.json) · [RTL program store](../rtl/walk_lake_program.sv) · [Frame updates](../rtl/walk_lake_frames.sv)

The program has four persistent measurement bits, `m0` through `m3`. A corrected bit can select the physical basis of a later read or enable a logical X or Z. Each mid-circuit measurement frees its old patch and prepares a new one in the same slot. A separate request transfers a distilled T state into the computation. These three operations let the host compile the following gate without a dedicated autocorrection instruction.

## Following a bit through the machine

Choose [Conditional basis](gallery.md#conditional-basis), enter tick 424161 and select D4. In **History** on pass 1, the charge is on L1. Use 40 ticks for the exit or 1,312 ticks with **Log time** for a longer history. **Play** at **Story steps** jumps between selected events every two seconds. Switch to **1 pass/s** to see individual moves. **Start** in the story menu returns to the serial program’s first request.

The top strip groups the actual loaded bytes by request. Click a packet to seek, then open **Serial input** to see the envelope, bit fields and issued RTL state. The two CNOTs share a packet, so each circuit symbol has its own jump target. The strip and circuit use equal space for operations of very different durations. The two tracks beneath the strip show physical timing inside one block. The circuit waits until issue to show the selected basis, and a register stays blank until the store.

On branch `01`, the two raw readings both change, for different reasons.

| Event | What to follow |
|---|---|
| 405,504 · ZZ latch | TAKE gets ZZ = 1. That gives a known X on D4. SWAP moves it to D3. |
| 424,154 · detector input | During CX23 the D4 helper is idle. An X-check charge lives through seven fine ticks, promotes and exits on L1 at 424,162. Its Z4 contribution enters the decoder frame at 426,384. CX24 then carries it into Z2 and Z4. |
| 441,168 · store m0 | The known X3 turns the D3 Z sample from 1 to 0. The following packet reads m0 and selects X on D4. |
| 441,496 · D4 read face | The old D4 lifetime ends with sample 0. The fresh D4 begins immediately on a separate decoder bank. The old sign settles by 441,824. |
| 441,840 · store m1 | The estimated Z4 reverses the X sample. The stored 1 enables Z2, applied to the known frame on this same walking boundary. |

**Trace** selects one actual detector path per recording. **Hit**, **↑ L1** and **⊕ Exit** revisit its three stages. Its exit is one contribution to a parity. Several contributions can cancel. For example, on [archived branch 00](walk-lake-auto-traces.json) at tick 240,240 the known and estimated X3 bits are both one. **Known** denotes the controller’s byproduct, **Frame** the incoming decoder estimate and **Local** the read sign in the current packet. The **Store** column uses all three. In the 56-byte [reuse run](gallery.md#reuse), D3 takes part in CX23 at 468,160. The inverse dock starts at 677,152. The terminal readout returns 5 at 741,776. At 742,112 that result is still visible during the diagnostic drain.

## The circuit

The autocorrection principle is the one in [Litinski, *A Game of Surface Codes*, Fig. 17b](https://arxiv.org/pdf/1808.02892#page=13). This implementation uses a Y+ helper and two ordinary routed CNOTs. Both entangling operations finish before the first adaptive decision. The only remaining quantum choice is a single-patch X or Z measurement. No conditional S surgery follows.

```text
D2    |ψ⟩ ─────●────●────────────────────────── Z if b ── T|ψ⟩
               │    │                              ↑
D3    |T⟩ ─────⊕────┼──── MZ → a ────┐             │      |0⟩
                    │                ↓             │
D4    |Y+⟩ ─────────⊕──────────── MX or MZ → b ────┘      |0⟩
                                 a=0   a=1
```

D0 and D1 are spectators. D3 and D4 are **scratch** and can be overwritten. They leave in logical $|00\rangle$. For another target, `compile_auto_t(i)` reserves the highest two other wire numbers as scratch. If needed, it swaps the target into D2 and restores its position. The caller must allocate these two wires. Their old contents are measured and discarded, which would disturb any entangled data using them.

Let $\omega=e^{i\pi/4}$ and take $|T\rangle=(|0\rangle+\omega|1\rangle)/\sqrt2$. For an input data bit $x$, the first CNOT gives the T read amplitude $\omega^{x\oplus a}/\sqrt2$. Its relative phase is $\omega$ for $a=0$ or $\omega^{-1}$ for $a=1$. The second CNOT acts by $X^x$ on $|Y+\rangle$.

* For $a=0$, measuring the helper in X gives relative phase $(-1)^b$.
* For $a=1$, measuring the helper in Z gives relative phase $i(-1)^b$.

The combined operation in either case is $e^{i\phi_{ab}}Z^b T/2$. Every pair occurs with probability $1/4$, independently of the input. This is an operator identity and therefore includes entangled data. For $T^\dagger$, interchange the helper bases and add a second Z when $a=0$.

## The actual program

```python
from php.walk_lake_program import Clifford, Measure, TakeT, When, pack_sequence

images = (
    TakeT(),                               # accepted state onto D4
    Clifford((("SWAP", 3, 4),)),            # move it to D3
    Measure(4, reset="Y", dest=2),          # discard scratch, launch Y+
    Clifford((("CX", 2, 3), ("CX", 2, 4))),
    Measure(3, dest=0),                     # Z → m0, replace by |0>
    Measure(4, "X", dest=1, when=0),        # X if m0=0, Z if m0=1
    When(2, "Z", 1),                        # virtual Z2 if m1
)
wire = pack_sequence(i.to_bytes() for i in images)
```

This is the 26-byte output of `compile_auto_t(2)` including all checks. The measurement that prepares the helper writes m2, which is ignored. The program preserves m3. The original factory feedback bits and the request-local r0–r3 registers have separate lifetimes.

```text
a6  e2 a0  61 1e ba  c4 50 0e  62 0b 0c a0  c3 00 d2  cc 0c 35  da 01 3f  4a de 38 6f
```

The entire sequence is checked before issue. The [serial envelope](walking-lake-sequence.md#loading-and-issuing) and its 16-request limit are unchanged. All new packets end in the ordinary CRC8. Bit positions below count from zero.

| Request | First byte | Second byte before CRC | Retirement |
|---|---|---|---|
| `TakeT(limit)` | `0xe0` plus limit minus one, limit 1–3 | None | Use the ordinary retry loop through PORT. On acceptance use block 43. |
| `TakeT(limit, "cultivated")` | `0xe4` plus limit minus one, limit 1–3 | None | First request on the [fast d=7 forward device](walking-lake-cultivation.md). Block 47 retries locally. Success issues PORT then block 43 with the factory empty. |
| `Measure(i, basis, reset, dest, when)` | `0xc0` plus 8 for X plus i | Reset in bits 6–5 (Z, X, Y, raw T = 0, 1, 2, 3), destination in 4–3, low three bits 0 or 4 plus source index | Block 44 writes the corrected bit after reading the old register values. |
| `Measure(0, "Y", reset, dest, when)` | `0xc0` | Bit 7 set, reset Z or X, destination and predicate as above | Block 44 reads Y, or X if the old predicate is set. D6 stays clear. |
| `Parity(inverse, direct)` | `0xf0` plus the inverse bit plus twice the direct bit | None | Block 46 writes m0 and m1 together. The direct branch can read Y on D4 when D3 retires. |
| `When(i, axis, source, invert)` | `0xd0` plus 8 for Z plus i | Invert in bit 2, source in bits 1–0 | Block 45 toggles a known Pauli at issue and uses no walking rounds. |

Both loaders reject reserved encodings and reads of unwritten registers. A measurement may read and overwrite the same register. The source bit toggles the programmed X/Z read basis. For a [Y read](walking-lake-parity.md#standalone-my-and-buffer-limits), a set source bit selects X. Resets Z and X prepare $|0\rangle$ and $|+\rangle$ anywhere. Y prepares $|Y+\rangle$ and T launches an unchecked seed, both at D4 only. This requires a **D4 launch position** with D5 clear for the runway. It is an additional geometric requirement beyond the [H schedules](walking-lake-hadamard.md). The D3 scratch state from the initial load has moved to D4 by this point.

### Getting the resource without already executing a T

A successful factory delivers its accepted state to D5 through the Bell port. The fixed TAKE continuation measures old D4 in Z, prepares a fresh $|+\rangle$ there, joins D4–D5 in ZZ and reads D5 in X. The last two meters $u,v$ contribute $X^u Z^v$ on D4. This teleports an arbitrary resource state, including a faulty one. The simulator uses the actual accepted amplitudes. No logical T is applied to $|+\rangle$ to supply the test input. For the 15-to-1 source, TAKE overlaps the next factory preparation. The cultivated variant leaves the factory empty. A failed batch retries before any of these data operations. Exhaustion returns no result.

### Which signals feed back

The [sequencer](../rtl/walk_lake_system.sv) folds the old sign at the end of the measurement guard. For a fused MX or MY with a Z+ replacement, a [local register](../rtl/walk_lake_samples.sv) captures the raw result as soon as acquired. The [fresh lifetime](walking-lake-emission.md) begins immediately after the physical read, even when the old sign is pending. The existing meter pins also carry the teleportation results. A delayed valid signal holds the layer. Block 44 signs are separated by lifetime.

* The low ten packet bits describe survivors and the replacement patch.
* Bit 10 describes the retiring meter. XOR it with the raw bit and the incoming combined X frame for a Z read, or Z frame for an X read. Commit this result to the selected m register.
* Clear both old Pauli bits for that slot in both frames and add the new packet. Subsequent measurements use the new lifetime.

The control replicas vote on the effective operations, measurement bits and destination. A [directed upset](../tests/walk_lake_protected_tb.sv) flips m0 in one replica immediately before it selects the physical basis and later enables an X. The agreeing pair still performs the Z read and returns the expected word. No host response, new host pin or external measurement history enters the loop.

## Recorded checks

Four seeds were selected to cover the four outcomes under the distance-seven circuit-noise model with $p=2\times10^{-6}$. Seed 1 also gets a deliberate Z on the first T seed, producing CHECK 3 then 0. Pairs below show raw → corrected.

| Seed | D3 Z | D4 basis | D4 result | Final Z2 | Physical rounds | Hits |
|---:|---|---|---|---|---:|---:|
| 1 | 1 → 0 | X | 0 → 1 | Yes | 441,840 | 6,773 |
| 3 | 1 → 1 | Z | 1 → 0 | No | 240,576 | 3,844 |
| 4 | 1 → 1 | Z | 0 → 1 | Yes | 241,248 | 3,776 |
| 6 | 0 → 0 | X | 0 → 0 | No | 240,912 | 3,661 |

In the retry run, the two CNOTs finish at round 440,160. The corrected m0 is ready at 441,168, m1 at 441,840, and the known Z update shares that last boundary. An X read takes three fewer laps than the Z read because its Z+ reset overlaps the old read guard. Round counts exclude the final 657 diagnostic comparisons.

The scorer compares all eight input columns with clean scratch against $T_2/2$ in a single phase convention per outcome. It checks all 32 output rows so an unreset scratch qubit would be visible. The largest absolute entry error was below $1.2\times10^{-16}$. The [negative controls](../tests/test_walk_lake_auto_t.py) force a wrong basis or suppress the frame update, and both fail the operator test.

A separate **56-byte interference test** starts with `00101` in D4…D0 order. It applies H2 and the autocorrected T, entangles D3 and D4 with D2 via CX23 and CX34, applies the original dock's $T_2^\dagger$, then undoes the two CNOTs. The final read is X on D2 and Z elsewhere. The raw result `11111` XOR correction `11010` gives `00101`. This run crossed a factory rejection, took 741,776 rounds and saw 11,105 hits. The five runs all peaked at 29 service clocks per detector row and had zero stalls at 100 clocks per round. These are selected functional checks. They cannot establish a physical clock rate or logical failure probability.

I also repeated the seed 3 branch in software at distances 9 and 17, and in the shared RTL decoder at distance 9. These runs saw 6,398 hits at distance 9 and 24,010 at distance 17. Each passed the same branch test. The saved five-run report covers distance 7 only.

## Reproduction

The viewer includes branch 01 and the reuse run. The [saved replays](walk-lake-auto-traces.json) also preserve the other three branches as data. The [recorder](../php/walk_lake_auto_view.py) runs both RTL engines and checks the protected results against the five saved shots. Physical layers, controller state, decoder snapshots, meter signs and bank timings come from co-simulation. Event labels and causal explanations use the checked reference trajectories. The register timeline uses physical comparison boundaries, so it does not resolve individual classical clock edges within a boundary.

* Build with `python -m php.walk_lake_view`.
* Test with `python -m unittest tests.test_walk_lake_auto_view tests.test_walk_lake_auto_labels` and, after [browser setup](reproduction.md), `npm run test:browser`.
* To regenerate the archive, use `python -m php.walk_lake_auto_view --jobs 4` and rebuild. The builder verifies the selected promotions and exits on every rebuild.

To run the circuit and check its logical action independently of the viewer, use the following commands.

```sh
python -m php.walk_lake_auto_t --protected --output build/lake-auto-t
python -m php.walk_lake_pair --continuous build/lake-auto-t/auto-t.lake --protected --strike-at 0
python -m php.walk_lake_pair --continuous build/lake-auto-t/reuse.lake --protected --input-label 5 --strike-at 1
python -m unittest tests.test_walk_lake_auto_t tests.test_walk_lake_mid_evolution
python -m tests.check_walk_lake_proof
```

The optional `--write` flag on the first command refreshes the [recordings](walk-lake-auto-t.json). Raw logical outcomes, local source matching and quantum projection remain simulated in software. The gate-drive interface is unchanged. The [conditional fault-tolerance argument](walking-lake-adaptive.md) still depends on the local decoder and source assumptions. The present feedback language supports Pauli actions and adaptive X/Z reads, plus [Y/X reads at dedicated sites](walking-lake-parity.md#standalone-my-and-buffer-limits). It has no arbitrary jump on an m bit.
