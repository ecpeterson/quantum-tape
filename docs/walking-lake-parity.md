# A shorter autocorrected T on the walking tape

The [forward-only port](forward-port.md) uses the same serial program on
eight- and nine-panel modules. Exact ticks and viewing instructions below
refer to the earlier continuous layout. See the [gallery](gallery.md) for
the current replay cues.

In **Lab**, follow the [direct injection](gallery.md#direct-injection) from the correction at 2,944 to the Y reader at 4,000. Compare the [factory retry](gallery.md#factory-retry) at 418,736. The [direct results](walk-lake-direct.json) include both branches.

The [helper traces](walk-lake-parity-traces.json) remain available as data. See `parRaw` at 2,590 for the raw-seed correction and `parRetry` at 420,040 for the three simultaneous reads. See also the [recorded runs](walk-lake-parity.json), [compiler](../php/walk_lake_program.py) and [projector tests](../tests/test_walk_lake_parity.py).

The protected controller can inject T on D2 in **27 laps after the T state arrives on D4** using a destructive Y read, or 42 laps with a Y helper. This includes preparing the relay, correcting the output and returning both scratch slots to zero. D0 and D1 can remain entangled with D2. D3 and D4 must be expendable. The program measures their old contents.

## What ran

All entries count moving rounds. The last instruction retires after the stationary diagnostic. At distance 7 each pitch takes 16 rounds and a lap takes seven pitches, or 112 rounds. Every issued block ends at a lap boundary. Its internal layers can change at other times. The final diagnostic comparison and 656 rounds of stationary drain are excluded.

| Delivery | [Two CNOTs](walking-lake-auto-t.md) | ZZ, ZZ and XX with Y helper | ZZ, ZZ and direct X/Y |
|---|---:|---:|---:|
| Raw seed | 242–245 laps | 54 laps | **39 laps** |
| Factory accepted on first attempt, sampled range | 2,148–2,154 | 1,957–1,963 | **1,942–1,948** |
| Factory accepted on second attempt, seed 1 | 3,945 | 3,757 | **3,742** |
| Work after delivery alone | 230–233 | 42 | **27** |

The direct read removes the helper launch and the XX join. Including the raw launch, this takes 4,368 moving rounds, about 4.37 ms at 1 µs per round. An accepted factory state is still the default. **A raw seed can fail silently.** Inserting Z at the raw source produces a released $Z_2T_2$ in the [negative control](../tests/test_walk_lake_raw_t.py). An interference experiment with T followed by its inverse also detects this fault in [protected RTL](../tests/test_walk_lake_parity_rtl.py). The retry example deliberately corrupts the first seed of the first batch. It sees check words 3 and 0, then issues the consumer once.

The [comparison](../php/walk_lake_parity_view.py) used four selected seeds per circuit and source at $p=2\times10^{-6}$. These span all two-bit control outcomes for each circuit. The first-attempt ranges use different seeds across programs. The retry comparison uses the same seed, fault and delivery time. The largest entry error on a parity branch was below $7.5\times10^{-17}$ after a single global phase alignment over all eight clean-scratch columns and 32 output rows. At 100 available controller clocks per round, zero stall clocks were recorded in these 24 runs. This is a functional comparison. It gives neither a failure rate nor an FPGA timing guarantee.

## The proposed two-ZZ circuit works

Use bit 1 for eigenvalue $-1$, $|T\rangle=(|0\rangle+\omega |1\rangle)/\sqrt2$, $\omega=e^{i\pi/4}$, and $|Y+\rangle=(|0\rangle+i|1\rangle)/\sqrt2$. All equations below are in the logical frame unless raw meters are specified.

1. Measure ZZ on data and T, obtaining $a$. Measure ZZ on T and Y+, obtaining $b$.
2. Apply $Y^{a\oplus b}$ to the helper.
3. In parallel, measure T in X for $c$ and the helper in **Y if $a=0$, X if $a=1$** for $d$.
4. Add $Z^{c\oplus d}$ to the data frame.

For input coordinate $x$, the resource coordinates after the joins are $x\oplus a$ and $x\oplus a\oplus b$. The conditional Y restores the helper coordinate to $x$ and leaves its relative phase $i$ in either case. The T resource contributes $\omega^{1-2a}$. The helper read cancels the $i$ when $a=0$ and retains it when $a=1$. The two remaining signs give $(-1)^{c+d}$. Thus every corrected branch is $T/4$ up to a common phase, including on an input entangled with a reference.

The Y can stay virtual. With $d$ now the physical helper result, the exponent becomes $c\oplus d\oplus [a\land(a\oplus b)]$. Only the X read anticommutes with that pending Y.

## The scheduled version with a V4 helper

Horizontal joins on D are ZZ. The available T station deposits its state on D4, two slots from D2. Keeping T there avoids routing it to D3. Load D3 in $|+\rangle$ and use the two ZZ measurements to extend the data coordinate to D4. A vertical XX join to a fresh Y+ on V4 implements the adaptive read with existing CSS hardware. The Y helper is used only after both ZZ contacts.

| Raw replay tick | Physical operation | Classical effect |
|---:|---|---|
| 0 | Read old D4 in Z, launch raw T on D4 with the D5 runway clear | Write discarded read to m2 at 1,344 |
| 1,344 | Read old D3 in Z, prepare $|+\rangle$ | Overwrite m2 at 2,352 |
| 2,352 | ZZ on D2 and D3 | Sample $e$ at 2,680 |
| 3,008 | ZZ on D3 and D4 | Sample $f$ at 3,336 |
| 3,664 | Launch Y+ on V4, reserving V5 | The ZZ guards are complete |
| 4,320 | XX on D4 and V4 | Latch $j$ locally and sample $b$ at 4,648 |
| 4,976 | MX on D3, MZ on D4, MX or MZ on V4 | Sample $r,c,d$ together at 5,304 and restart D3 then |
| 5,632 | Prepare D4 in zero after V4 clears | Retire at 6,048 with m0 and m1 written together |
| 6,048 | Select conditional Z2 frame update | Walking stops and the known frame changes on issue. |

In an ideal frame let $j=e\oplus f$ for T and complement it for $T^\dagger$. The V4 read is **X for 0 and Z for 1**. Put

$$q=b\oplus r\oplus d\oplus [j\land(1\oplus c)].$$

The effect of XX followed by Z4 and the V4 read is an effective X read on D4 with result $b\oplus d$ for $j=0$, or a Y read with result $b\oplus d\oplus1\oplus c$ for $j=1$. The X read on the relay contributes $r$. The corrected operation is $Z^q$ after the projections, giving $T/8$ or $T^\dagger/8$ up to global phase. The [branch evaluator](../php/walk_lake_parity.py) keeps both amplitudes and physical signs. Each of the 64 ideal branches has probability $1/64$.

### What the hardware knows

[Program loader](../rtl/walk_lake_program.sv) · [Layer sequencer](../rtl/walk_lake_layers.sv) · [Frame logic](../rtl/walk_lake_frames.sv) · [Controller](../rtl/walk_lake_system.sv)

The early latch takes raw $e,f$ after both guards. It XORs in the known and estimated X2 and X4, the local signs of both ZZ meters and the inverse bit. X3 occurs twice and cancels. This selects the remaining layers without a host round trip. In the [raw helper trace](walk-lake-parity-traces.json) at 4,320, the D4 exit at 2,590 gives the second meter a sign. The raw pair 0,1 becomes $j=0$. Neither m0 nor m1 has been written yet.

At retirement m0 gets $j$ and m1 gets $q$ computed on the raw suffix. The two incoming frame lanes each carry $z_3\oplus z_4\oplus jx_4$ into $z_2$ and retire the old scratch signs. Local meter signs use masks $(1024,1024,128,128,128j,128)$ in $e,f,b,r,c,d$ order. Bit 10 holds the selector correction, bit 7 the output Z correction. Applying those signs a second time to m1 would give a wrong result. The last instruction consumes m1, leaving m0 available for later use. m3 is preserved.

`compile_parity_t(raw=False, inverse=False, limit=3, direct=False)` emits four requests. The existing reset field 11 means direct T, restricted to D4. Block 46 is a new bounded instruction. F0 and F1 select the two phase directions. The loader checks the packet CRCs, outer CRC and register writes. No new serial pin is needed. The physical meter source, checked source matching and quantum evolution are simulated in software. The decoder hierarchy, frame updates, local store, branch choice and layer issue run in the protected RTL co-simulation.

```text
raw        a3  c4 70 ee  c3 30 42  f0 de  da 01 3f  de 76 5c 18
factory    a3  e2 a0     c3 30 42  f0 de  da 01 3f  6b ad 4e 89
```

## Destructive Y read without a helper

There is a shorter logical implementation of the same relay circuit. After ZZ23 and ZZ34, read D3 in X and D4 in **X for $j=0$, Y for $j=1$**. With those outcomes $r,d$, use $Z_2^{r\oplus d}$. The frame transport above is unchanged. The projector tests cover all 16 outcomes, all 64 incoming Pauli frames on the three wires and both phase directions, for 2,048 comparisons.

The [Y reader](../php/walk_lake_y_read.py) reverses the clean Gidney launch with the signed logical Y and incoming CSS stabilizer flows, then inserts gate and idle noise. The local matcher sees the internal record in original detector order. Its prediction supplies a Y sign and residual comparisons against the actual final walking expansions. Both X and Z sectors must drain into the read sign. A single ordinary CSS retirement face would lose one sector.

The [interface tests](../tests/test_walk_lake_y_read.py) join a clean final walking step to the reader without an ideal probe, recover both Y signs and compare the full detector error model to the forward launch at distances 3, 5, 7 and 9. At distance 7 the 7,584 single-fault signatures in the isolated reader model reduce to 309 distinct residuals after matching. All drain correctly in each of three decoder phases. This check uses $p=10^{-3}$ and idle noise $p/10$ for the reader model. It does not sample noisy predecessor histories or estimate a logical error rate.

**Space and timing.** The reader stays fixed for one pitch. D3 would collide with it in the third round if it kept walking. Destructively measuring D3 just before D4 stops clears this space. The footprint test covers every other memory slot over the pitch at odd distances 7–19. With $H=328$ the D4 cut is $5H$ from block entry, following the two guarded joins and the final walking interval. This is an even cut, 72 rounds into a lap. A station fixed at the lap origin would require 40 extra rounds of walking. The reader uses a stationary site at this offset. The 16-round read and a 163-round decoder drain fit in the guard. The [station budget](walking-lake-buffer-bound.md) includes computation, storage and worst-case service on both sides of the cut.

### Direct program and local control

Pass `direct=True` to `compile_parity_t`. The direct continuation uses F2 for T and F3 for its inverse. The controller selects it on block 46, route 1. It shares the two initial ZZ layers with the helper implementation. The following complete images include the CRCs.

```text
raw        a3  c4 70 ee  c3 30 42  f2 d0  da 01 3f  44 69 78 4b
factory    a3  e2 a0     c3 30 42  f2 d0  da 01 3f  f1 b2 6a da
```

The [seam times](walking-lake-rtl.md#when-a-seam-opens) come from the installed layers. In the raw replay the first two packets still end at 1,344 and 2,352. A physical X on a measurement at 2,935 produces a Z check on D4 that same tick. It promotes at 2,942. The low exit at 2,944 commits the X4 sign. Raw $e=f=1$ would have selected X. The corrected bit selects Y at 3,664. Only the corrected selector reaches the basis control.

| Tick | Event |
|---:|---|
| 3,664 | Begin the final walk with MX3 and MY4 selected. |
| 3,992 | D3 returns $r=0$. D4 stops in the lab. Both final expansion signs are pending. |
| 4,008 | D4 returns $d=1$. Start D3 and D4 in Z+ on this round. The fresh histories use V3 and V4. |
| 4,336 | The old read signs have settled. Move the new histories to the D banks. Walk 32 alignment rounds. |
| 4,368 | Store m0 and m1 together. WHEN reads m1 and toggles known Z2. Walking stops. |
| 5,024 | Last stationary diagnostic row. Fold any remaining decoder signs and release. |

On the X branch both samples are available at 3,992 and the station remains idle. The local sign columns for $e,f,r,d$ are $(1024,1024,128,128)$. The Y column consumes **both** CSS signs using the same mask. Thus m1 holds the raw XOR and the sign corrections enter Z2 separately, exactly once. The [RTL tests](../tests/test_walk_lake_direct_rtl.py) include a Y error in the last walking step and two flipped internal reader reports. They exercise a nonzero matcher prediction and cancellation of a comparison on the cut.

### What the tail costs

The [physical template](../php/walk_lake_machine.py) folds each eligible Z+ birth into the read itself. This is a reset of the quantum state. The [sample register](../rtl/walk_lake_samples.sv) holds the old raw bits. The old D banks keep the old histories and the otherwise unused neighboring V banks track the new patches through one full guard. On MX/MX both patches restart at 3,992. On MX/MY both must clear the stationary footprint until 4,008. The [reset and handover](walking-lake-emission.md) do not depend on the decoder producing a value. A deliberately different preparation (X, Y or T), disposal of a helper and terminal destructive readout retain their declared semantics.

Both paths reach the same lap boundary at **4,368**. Compared with the earlier raw schedule the fused reset saves three laps and the control-only WHEN saves three more. The Z2 update is made at issue, before the diagnostic. The original four packets still demonstrate on-device feedback, and all five outputs are live. There is no walking cost to the last packet. The 657 simulator comparisons beyond that point are an independent final-state check. The hardware gate stream ends at 4,368.

### Standalone MY and buffer limits

`Measure(0, basis="Y", reset="Z", dest=2)` reads D0, writes m2 and replaces D0 by zero. A reset of X prepares $|+\rangle$. D6 stays empty for the stationary site. An optional `when` selects X if that register was set at issue. `compile_y_read(wire, ...)` swaps any other computer wire into D0 and restores the slot order. The D4 site is available only in the paired instruction that clears D3.

This [pin-buffer experiment](walking-lake-rtl.md#stationary-y-measurement) used a 32-row FIFO for ongoing comparisons. The integrated device uses 64 rows at distance 7. At 100 clocks per round, the following extra waits after one pitch gave these results on the seed 29 circuit. Extra delays are input assumptions. No hardware matcher speed was measured.

| Extra clocks | Peak stored rows | Backpressure in clocks |
|---:|---:|---:|
| 0 | 16 | 0 |
| 800 | 24 | 0 |
| 1,600 | 32 | 0 |
| 1,601 | 32 | 1 |
| 3,200 | 32 | 1,600 |

The same results hold with additional walking faults on D1, D2 and D0 during the guard. The bench stretches the producer when the queue fills. A machine that must walk without interruption needs enough storage for the actual delay or an explicit noisy waiting schedule. A stall here is a capacity warning. For uninterrupted operation the [bounded design](walking-lake-buffer-bound.md) allocates 64 rows at this distance and includes 4,000 clocks per stationary solve. The [reader argument](walking-lake-reader-bound.md) treats the noise on both sides of the cut. The [reader witness](walking-lake-reader-witness.md) gives a reproducible failure of the bounded matcher at distance 7.

## Reproduce

Build the viewer using Python alone. In **Lab** the hardware stays fixed as the patches wrap. In **History**, events remain at the physical coordinates of their acquisition. In **Live layers** the decoder registers sit below their current positions. Use **1 lap/s** for continuous motion and **Story steps** to jump between selected ticks. After [browser setup](reproduction.md), the last command renders the direct raw example to `build/direct.mp4`.

```sh
python -m php.walk_lake_view
npm run test:browser
npm run movie
```

For simulation, install the [walking dependencies](../requirements-walk.txt) and Icarus Verilog. The Y masks are bundled. Add `--inverse` to the compiler command for the inverse operation.

```sh
python -m php.walk_lake_parity --raw --direct -o build/lake-direct/raw.lake
python -m php.walk_lake_parity --direct -o build/lake-direct/factory.lake
python -m php.walk_lake_pair --continuous build/lake-direct/raw.lake --protected --seed 29
python -m unittest tests.test_walk_lake_direct tests.test_walk_lake_direct_rtl tests.test_walk_lake_reader_fifo
python -m php.walk_lake_parity --raw -o build/lake-parity/raw.lake
python -m php.walk_lake_parity -o build/lake-parity/distilled.lake
python -m php.walk_lake_pair --continuous build/lake-parity/raw.lake --protected --seed 13
python -m php.walk_lake_pair --continuous build/lake-parity/distilled.lake --protected --seed 1 --strike-at 0
python -m unittest tests.test_walk_lake_parity tests.test_walk_lake_y_read tests.test_walk_lake_raw_t tests.test_walk_lake_parity_rtl tests.test_walk_lake_parity_view
python -m tests.check_walk_lake_proof
```

Regenerate the direct comparison with `python -m php.walk_lake_parity_view --direct --jobs 4`. Omit `--direct` for the helper and CNOT variants. Recreate the walking fault locations with `python -m php.walk_lake_physical --jobs 4` and the gate streams with `python -m php.walk_lake_gate_record`, then rebuild the viewer. The [emitter notes](walking-lake-emission.md) describe the cross-checks and timing profiles. The [conditional estimate](walking-lake-adaptive.md) charges each raw reset at first order in the seed mark probability.
