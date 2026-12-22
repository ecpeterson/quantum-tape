# Seven injections with one terminal probe

The [fixed-bridge processor](walking-lake-strips.md) uses the same serial program with independent strip clocks. The common lap, physical layout and timing examples below describe the earlier continuous configuration.

[Recorded run](walk-lake-sequence.json) · [Replay experiment](../php/walk_lake_sequence.py) · [Instruction set](walking-lake-program.md) · [Interpreter](../php/walk_lake_pair.py) · [Conditional operator](../php/walk_lake_evolution.py)

The two rings now run a CCZ on D0, D1 and D2 while keeping all five data wires live. The seven requests share the same detector stream, decoder planes and Pauli frames. **One ideal syndrome probe closes the entire job.** The test deliberately puts a live charge and a pending detection across the first request boundary. The factory then rejects its second batch.

In this distance-7 simulation, the controlled sign was negative on exactly the four basis inputs ending in 111. The output wire map was the identity, the final residual frame was zero and conditional entanglement fidelity was one to numerical precision. This is a selected circuit-level simulation with reliable classical logic. It gives no rate estimate or fault-tolerance guarantee.

The [adaptive argument](walking-lake-adaptive.md) treats the same request
boundaries and gives a conditional failure bound. It also gives a three-seed
failure that survives increasing the code distance. The saved CCZ reproduced
byte for byte after the [T launch revision](walking-tip-audit.md).

## Follow a correction across the boundary

The first request ends at tick 280560. The computer starts its next instruction on that same tick. Two additional Pauli faults on occupied data idles, in layer 5 of the extraction circuit, test two different kinds of unfinished work.

| Tick | Event |
|---:|---|
| 280551 | X on D1 at doubled site (2, 6). The next comparison detects it. |
| 280559 | The Z-check charge on D1 promotes to L1. Independently, Z hits D2 at (6, 0). |
| **280560** | **Request 2 begins.** L1 has one charge and three messages. The pending X-check detection from D2 reaches Fine. |
| 280561 | The L1 charge on D1 reaches the low boundary and toggles the X frame. |
| 280567 | The D2 charge promotes to L1. |
| 280570 | The D2 charge reaches the low boundary and toggles the Z frame. |
| 280896 | The first computer block after the cut retires both corrections. |

The simulator's truth and decoder frames at the cut are 236 and 110. Their XOR is 130, i.e. $X_1 Z_2$ with the low five bits for X. The next packet contributes 0 to truth and 130 to the decoder. The discrepancy disappears. A separate test immediately issues SWAP D1↔D2 instead of waiting. The correction at the end of that block becomes 68, or $X_2 Z_1$.

The [negative controls](../tests/test_walk_lake_sequence.py) replay just the first two requests with the same two idles, fixed dock coins, the seed strike and no random background. All three runs pass the factory on retry and release. Only the first performs the requested operation.

| State kept at the boundary | Second dock S choice | Residual | Conditional fidelity |
|---|---:|---:|---:|
| All | 0 | 0 | 1 |
| Drop the L1 state | 1 | 66 | 0 |
| Drop the pending comparison | 0 | 128 | 0 |

A release signal alone would miss both failures. The interpreter never discards either state during normal execution.

## What actually ran

The compiler uses the parity identity in the [program specification](walking-lake-program.md#parity-synthesis-and-composition). The signs below are the exponents of T. CHECK shows the corrected four-bit word in decimal. A deliberate Z on the first T seed of request 2 forces the retry.

| Request | Parity | Sign | Start tick | CHECK | Known Z frame after request |
|---:|---|:---:|---:|---|---|
| 1 | D0 | + | 0 | 0 | I |
| 2 | D1 | + | 280560 | 3, 0 | I |
| 3 | D2 | + | 746256 | 0 | I |
| 4 | D0 ⊕ D1 | − | 1003408 | 0 | Z0 Z1 |
| 5 | D0 ⊕ D2 | − | 1267616 | 0 | Z1 Z2 |
| 6 | D1 ⊕ D2 | − | 1524432 | 0 | I |
| 7 | D0 ⊕ D1 ⊕ D2 | + | 1816080 | 0 | I |

The last gate ends at 2107168. The probe and drain finish at 2107825. The log contains 300 scheduled blocks, 247 source launches, 13912 walking-circuit faults including the two added idles and 31877 folded CSS detections. Source noise is accounted for separately. The background gate probability is $2\times10^{-6}$, idle probability one tenth of that and seed 1. The run without the two extra memory faults gives the same ideal operation and score.

### Loading and issuing

`pack_sequence` takes 1–16 serialized requests. One header byte has high nibble `A` and low nibble count minus one. The existing self-delimiting requests follow, then four big-endian bytes from `zlib.crc32` over the header and payload. This outer check covers order even when entire valid packets move. All packets must pass validation before the first issue. This is a bounded preload, with at most 933 bytes. CCZ needs **124 bytes**, of which five are sequence overhead. No measurement or retry asks the host for more bits.

New requests start at PC zero with clear locals and invalid measurement latches. An in-request retry keeps the four locals and follows the compiled retry PC. Both transitions preserve the live quantum data, charged sites, message ages, detector endpoints, frame accumulators and physical clock. Gates can change which physical patch carries a wire.

FIX on one ring has already run INIT and NARROW on the other. The two signed packets from that overlapping preparation are retained in post-NARROW coordinates. Each subsequent factory HOLD adds its own frame contribution. The next factory request still issues its first two computer blocks on schedule. Intervening [standalone gates](walking-lake-hadamard.md) preserve the prefetched prefix with further HOLDs. The factory holds through those blocks and then uses the combined packet as its first NARROW output, with zero additional INIT signs. A rejected factory consumes this preparation once. A retry starts a new factory. [Perturbation tests](../tests/test_walk_lake_prefetch.py) check both sign lanes and contributions from the overlapping preparation and three different HOLDs.

The final FIX also starts an unused factory prefix. This matches the single-request schedule. The implementation gives up those two opportunities for earlier issue on each warm start so that all existing programs keep the same block numbers and predicate timing.

### How the whole operation is scored

This section describes the phase-only CCZ job. The [Hadamard extension](walking-lake-hadamard.md) switches to full branch operators on the first H because the output can then have support on several labels.

A product of seven scalar fidelities loses coherent phase information. The simulator carries 32 complex amplitudes, one for each original input label, and a linear map $A$ of the five wires. It also carries the ideal exponent modulo eight for each label. These arrays are scoring instruments. The controller only uses its local decoded signs, registers and the known Z byproduct.

For a dock, remove the accepted resource's X and Z frame discrepancies to obtain $(r_0,r_1)$. The X is already in the parity selector. The Z travels explicitly through each frame lane. For input $x$, let $b=(Ax)_4$, $a$ be the ideal dock coin, $j$ the installed S bit and $v$ the inverse predicate. Divide out a common branch scalar. For $b=1$ the amplitude multiplier is

$$
(-1)^{vj} i^j\, r_{1-a}/r_a .
$$

For $b=0$ it is one. The ideal exponent increments by $(1-2v)b$. Independently, each sign lane passes the incoming data frame through the installed S, the return CX04 and the tail. Before the return CX, the added Z4 bit is the XOR of factory Z0, port Z and $j$ times the incoming data X4. The inverse's known Z4, present when $vj=1$, remains separate and follows future gates. The sequence residual includes the resource Z. The historical single-request API leaves that Z in the amplitude and cross-checks the two fidelity calculations.

The fair dock coin continues to work for this particular factory. All 15 [rotation masks](../php/walk_factory_theory.py) have odd weight. Complementing all five summation bits flips every rotation parity and exchanges the output-bit sectors. The two accepted amplitude sums are therefore complex conjugates up to a common unit factor. The released resource has equal-magnitude components, including for erroneous accepted records in this model. The scorer checks this assumption. A different factory with unequal populations would require conditional probabilities.

At the end the scorer computes $|\mathrm{Tr}(U^\dagger K)|^2/(32\,\mathrm{Tr}(K^\dagger K))$ for the whole branch. A residual X changes every output label and gives zero overlap. A residual Z contributes a sign on the corresponding output labels. [Independent tests](../tests/test_walk_lake_evolution.py) contract projections directly on all 32 inputs, check 1536 noisy branch and terminal-frame combinations, and exhibit two imperfect phases that cancel exactly.

## Reproduce

```sh
mkdir -p build
python -m php.walk_lake_sequence --output build/ccz.lake --trace build/ccz.json
python -m php.walk_lake_pair --continuous build/ccz.lake --strike-at 1
python -m unittest tests.test_walk_lake_sequence tests.test_walk_lake_prefetch tests.test_walk_lake_evolution
```

The first simulation includes the two memory faults. Add `--write` to refresh the saved report. The second runs the same program without those two faults. Simulator controls use zero-based request indices. A different Stim platform can yield different background draws.

For other programs, call `Run.execute_sequence` on a packed sequence or a list of request byte strings. Per-request entries in `requests` include the step and issue offsets, corrected CHECKs, local target, frame lanes and live decoder counts. Only the end of a completed sequence supplies overall `rows`, `powers` and `fidelity`. An exhausted factory stops the job without release. A receiver abort stops before another issue and withholds any incomplete score. Neither condition currently supports resuming the same job.

The remaining physical assumptions include ideal terminal closure, reliable classical processing and source-local matching. The [adaptive argument](walking-lake-adaptive.md) states the hypotheses for repeated changes and decisions. The [programmable RTL](walking-lake-rtl.md) includes the sequence loader and timed Lake stack. Run `python -m php.walk_lake_sequence --rtl` to reproduce the complete report in co-simulation.
