# What a program can ask the two rings to do

The [forward-only port](forward-port.md) runs this serial program on
eight- and nine-panel modules. The common-lap examples below describe
the earlier continuous layout. The physical schedule now includes a
local wait before the one-pitch XX measurement.

[Compiler and checker](../php/walk_lake_program.py) · [Live interpreter](../php/walk_lake_pair.py) · [Surgery and frame tables](../php/walk_lake_machine.py) · [Recorded experiment](walking-lake-pair.md)

The computer has five data wires, D0 through D4. **One request consumes at most one accepted T state.** A factory request can route the data, choose gates from local feedback, apply a signed phase to a parity and return a specified linear transformation of the five bits. [Standalone requests](walking-lake-hadamard.md) supply H, CX and SWAP without a T batch. [Mid-circuit requests](walking-lake-auto-t.md) can take a T state, measure and replace a wire, or apply a conditional Pauli. Four persistent bits supply the local decisions. The [direct X/Y instructions](walking-lake-parity.md#direct-program-and-local-control) add a standalone Y measurement via D0 and a two-join T injection on D2, with no extra serial lines. The [installed timing rule](walking-lake-rtl.md#when-a-seam-opens) determines when each merge and split occurs within a lap. The optional last request measures each wire in X or Z. The 15-to-1 protocol, the Bell port at D5, the physical dock at D4 and the timed Lake decoder stay installed. The host supplies the entire request before the first block. It can also group up to sixteen requests in a [single continuous program](walking-lake-sequence.md).

The [programmable RTL](walking-lake-rtl.md) executes this specification in co-simulation with Python and Stim. It accepts the same packets inside a sequence envelope. The [earlier RTL](walking-pair-program.md) remains a separate implementation of the inner 16-bit language with a single CX04 route and a different decoder.

## Compile a gallery program

The [gallery](gallery.md) uses six serial programs. The following
commands write `direct-cultivated.lake`, `direct-raw.lake`, `direct-factory.lake`, `conditional.lake`,
`reuse.lake` and `handoff.lake` into `build/programs/`, print their listings
and run a short protected co-simulation.

```sh
python -m php.walk_lake_gallery
python -m php.walk_lake_pair build/programs/direct-raw.lake --flyby --seed 29
```

The original examples still use the 15-to-1 factory for checked T states. New forward simulations use [fast timing](walking-lake-program-timing.md). Select `--timing standard` for those original recordings. The same fast distance-seven device supports [a cultivated resource](walking-lake-cultivation.md#run-the-program). Compile the direct T with `python -m php.walk_lake_program --supply cultivated -o build/cultivated.lake`. The programmer can select `raw` or `distilled` with the same flag. Their byte streams are identical to the respective gallery examples.

The viewer build writes the same files. The five [handoff experiments](gallery.md#handoff)
vary the faults while loading identical bytes.

## Run a different program

Try $T^\dagger$ on $D1\oplus D2\oplus D3$. D4 can hold arbitrary data, including half of an entangled pair. D0 and D4 must both come back unchanged.

```sh
mkdir -p build
python -m php.walk_lake_program 0b01110 --inverse -o build/d123.lake --rom build/lake-routes.bin
python -m php.walk_lake_pair --continuous build/d123.lake --strike --coin 0 --trace build/d123.json
```

The compiler checks all logical branches, emits the request and optionally exports the shared route table. The simulator uses only the request and installed tables to select operations. The seed fault and dock coin are simulator controls. The same commands with mask `0b10001` and without `--inverse` compile the original experiment.

| PC | Factory block | Computer action |
|---:|---|---|
| 0 | 0–31 | Continue walking while the factory works. |
| 1 | 32, CHECK | If r0 is clear, SWAP D3 and D4. D3 now saves the original D4. |
| 2 | 33, WAIT_OUT | If r0 is clear, CX D2→D4. |
| 3 | 34, PORT or REJECT | If r0 is clear, CX D1→D4 and set r0. On rejection jump to PC 0 if budget remains. |
| 4 | 35, FIX on success | Consume the resource on D4, complement the corrected S decision, then perform the installed CX D0→D4. |
| Tail | Four further blocks | CX D0→D4 to undo the installed return, CX D1→D4, CX D2→D4, SWAP D3 and D4. |

The first batch fails with corrected syndrome 0011. At tick 236432, r0 is set and D4 holds the requested parity. The second verdict is 0000. The outward gates stay disabled throughout the second attempt. FIX starts at tick 439040 and the last SWAP finishes at 520912. There is **one** terminal probe and drain, ending at 521569. During the tail, the next factory's F0–F4 walk as spectators after the overlapping INIT and NARROW.

With $d=7$, $p=2\times10^{-6}$ and seed 1, both dock choices gave unit conditional entanglement fidelity to numerical precision. With coin 0 the programmed inverse installs S and leaves a known $Z_1Z_2Z_3$ frame (448). With coin 1 the known frame is zero. Both residual errors are zero. The known byproduct belongs in the output frame. Discarding that bit of bookkeeping would give the wrong gate. These are selected functional checks. Stim samples can vary by platform.

## Interface and resource bounds

`unpack_sequence` validates the entire load. The table below describes a factory packet validated by `Image.from_bytes`. The [Clifford and terminal packets](walking-lake-hadamard.md#what-the-host-sends) and [three mid-circuit packets](walking-lake-auto-t.md#the-actual-program) share the same sequence envelope. A malformed request fails before the first tick. A valid image is immutable for the duration of the experiment. The bytes admit a synchronous serial load in the order below, most significant bit first. Length is self-delimiting. One input data line plus shared clock and reset would suffice for a contiguous transfer with an agreed start. The current RTL uses an additional load enable to mark the contiguous sequence. There are no host round trips between measurements and branches.

| In order | Bytes | Encoding |
|---|---:|---|
| Header | 1 | High three bits `010` identify this format. Next two encode attempt limit minus one, 0–2. Low three give tail count $K$, 0–6. |
| Inner program | $2N+2$ | High nibble $N-1$ followed by its nibble complement, 1–16 big-endian words and CRC8. |
| PC bindings | $N$ | One route selector per PC. RUN and PORT require 1–30. STORE and FIX require 0. |
| Tail | $K$ | Each selector is 1–30. Execute in listed order only after FIX. |
| Envelope CRC | 1 | CRC8 of every preceding byte, including the inner checksum. Both CRCs use polynomial 0x07, zero initial state and zero final XOR. |

Total $8(4+3N+K)$ bits, at most **464 bits**. The original is 104 bits. The example is 184 bits. The attempt count never expands the packet. The original's wire bytes are `50 2d 00 22 4c c0 80 00 09 04 04 00 11`.

Selectors 1–20 enumerate CX(control,target) in lexicographic order with unequal endpoints in 0–4. Selectors 21–30 enumerate SWAP(a,b) with $a<b$ in lexicographic order. [Host routing](../php/walk_address.py) produces 30 × 14 = **420 bytes** of shared local commands including route CRCs. This excludes the signed meter columns, factory, decoder, timing and distribution circuitry. The executable model builds the command table at import and caches the signed columns by operation. A selector requires no search on the device. The gates touch only D0–D4 and V0–V4, leaving the Bell port free even during PORT. The [flow tests](../tests/test_walk_lake_machine.py) check signed action and footprint for all 30.

## Issue and retirement

The inner instruction has opcode bits 15–14 (RUN, PORT, FIX, STORE in order), source 13–11, complement 10, destination 9–7, assigned bit 6 and payload 5–0. Sources 0–6 mean zero, r0–r3, `head` and `check_ok`. A complemented zero is true. Destination 0 suppresses the write, and 1–4 select r0–r3. The [inner validator](../php/walk_pair_program.py) checks reserved fields, positive counts, entry points, signal availability and reachability.

At power-on the PC and four local bits are zero. Each issue reads **old** locals, samples the predicate and commits the enabled constant write. It freezes the selected operation for all the ensuing surgery and sign processing. Feedback produced during that operation can first affect a later issue. The block clock advances only after all scheduled layers, guards and padding to a turn boundary. A block can span many physical revolutions.

| Operation | Transition |
|---|---|
| RUN(n) | Re-evaluate on each of n blocks. True issues the bound route and optional write. False walks. |
| STORE(n) | Walk for n blocks. Re-evaluate and conditionally write on each. |
| PORT(retry PC) | Issue the selected route and write under the same rule as RUN, even on rejection. CHECK alone controls delivery. A pass falls through to FIX. A failure consumes an attempt and selects the retry PC. |
| FIX | Latch the predicate as the inverse bit. After measuring the dock, install S iff raw ZZ XOR decoder correction XOR inverse is one. Execute the fixed return CX04. Then execute the shared tail once. |

Every entry must occupy exactly 34 RUN or STORE blocks before PORT and have a following FIX. The corrected T bit `head` is invalid at the beginning of each attempt. It is overwritten after blocks 2, 4, …, 30 and first readable at block 3. The CHECK zero test is available at PORT and FIX. Retry preserves locals, the data map, Pauli frames and live decoder state. It clears the measurement validity of the previous attempt. The logged `issues` contain the sampled inputs, PC and before/after locals. The `steps` include the physical tail and both sign lanes. Simulator truth, fault counts and conditional amplitudes are unavailable as instruction sources.

Three different outcomes matter.

* **Release** follows successful delivery, FIX, the tail and a clean receiver status. The logical target and known byproduct are defined. Physical noise can still cause an incorrect answer.
* **Exhaustion** follows the last rejected PORT. No phase or tail executes. Previously issued linear operations remain in effect. The interpreter reports their ideal map for diagnosis and withholds release.
* **Receiver abort** means an unclosed chain has made a sign unreliable. The program stops without a target or release. A factory retry cannot repair this condition. A `Run` executes one loaded job. Use `execute_sequence` for consecutive requests without an intermediate scoring cut.

## Meaning on an arbitrary input

Write $x$ for the column of five computational basis bits, with D0 least significant. Let $A$ be the ordered product over $\mathbb F_2$ of **all** outward gates issued through the accepting PORT, including rejected attempts. Initially $A=I$. CX adds the control row into the target row. SWAP exchanges two rows. Let $C$ denote CX04 and $B$ the tail product. Write $s=+1$ or $-1$ according to the FIX predicate and $\omega=\exp(i\pi/4)$.

$$
|x\rangle\ \longmapsto\ \omega^{s(Ax)_4}\;|B C A x\rangle .
$$

On exhaustion the corresponding expression is $|A x\rangle$ without a phase. These are ideal, frame-corrected maps up to a common branch scalar. They assume the installed primitive instruments implement their specified operations on arbitrary inputs. Linearity then gives the same contract for superpositions and inputs entangled with an external reference. Verifying an instruction stream is separate from proving those physical assumptions.

`Target(rows, mask, power)` stores five invertible output row masks, a parity mask and a signed exponent. `Run.target` reports what the chosen path intended. A perfect score against that target alone could conceal a programming error. `Image.verify(success, exhausted=...)` checks a **declared** target over every corrected feedback history. Omitting `exhausted` leaves only that outcome unchecked. The parity compiler checks both outcomes after deserializing its own bytes.

For each of the 32 possible basis inputs the checker maintains reachable triples of local bits, current head and current basis label. Within an attempt the PC and remaining count at a given block are fixed by the retry history. All preceding gates are linear permutations with no phase. Two histories reaching the same triple therefore have identical future choices and effects for this input. At a new measurement the checker forks both head values. At a verdict it checks the success branch and propagates the failure branch, using one representative of the 15 indistinguishable nonzero syndromes. This gives at most $16\cdot2\cdot32=1024$ simultaneous triples per input and block, even with 45 measurement bits over three attempts. It overapproximates physically possible feedback. A failure supplies an input and measurement history to investigate.

### A programming error the checker catches

```python
from php.walk_pair_program import Program, run, port, fix
from php.walk_lake_program import Image, Target, CX04

body = Program.compile(
    run(3),
    run(1, when="head", write=("r2", 1)),
    run(1),
    run(1, when="r2", write=("r2", 0)),
    run(28),
    port(0, when="check_ok"),
    fix(when=True),
)
swap = ("SWAP", 2, 3)
cx = ("CX", 1, 4)
request = Image.bind(body, {1: swap, 3: swap, 5: cx}, tail=(CX04, cx))
request.verify(Target(mask=18, power=-1), exhausted=Target())
```

The two SWAPs cancel even if the second T measurement changes `head`. Replacing the second SWAP's `when="r2"` by `when="head"` produces a counterexample with head bits beginning 01. Input `00100` becomes `01000`. The program is structurally valid, yet its logical contract fails. Another error is computing CX04 unconditionally at **every** PORT. With no tail that passes the first attempt test and fails after one rejection.

## Parity synthesis and composition

For any nonempty five-bit mask, `compile_phase` picks the highest addressed member as pivot. If the pivot is below D4 it swaps with D4. The other members each control a CX into D4. The program does this once, gated by r0, even if delivery takes three attempts. The tail cancels the fixed return and reverses the outward gates, dropping two adjacent identical CX04s when possible. Thus $BCA=I$ and row 4 of $A$ is exactly the requested mask. On exhaustion row 4 is still that mask, and if D4 was outside the support its original value is at the pivot. Resending the request from this state could compute the wrong parity.

`compile_ccz(a,b,c)` emits seven individually checked requests using

$$
a+b+c-(a\oplus b)-(a\oplus c)-(b\oplus c)+(a\oplus b\oplus c)=4abc.
$$

Each successful request restores its own linear map to identity. Their phases multiply to $(-1)^{abc}$. The [basis tests](../tests/test_walk_lake_phase.py) apply all seven decoded programs in sequence. The [noisy CCZ demonstration](walking-lake-sequence.md) executes all seven requests with the same live decoder. There is one ideal probe at the very end. Wrapping these seven requests in `compile_h(c)` on both sides gives [Toffoli](walking-lake-hadamard.md#toffoli-in-one-load) with target c. After a basis change the simulator scores complete branch matrices. The linear `Target` contract still applies to each factory packet separately.

## What remains, in suggested order

1. **Source protection.** The [adaptive argument](walking-lake-adaptive.md) covers the program under explicit hypotheses. The [bounded station model](walking-lake-buffer-bound.md) allows 4,000 clocks per solve at distance 7. Matching runs in software. The [reader witness](walking-lake-reader-witness.md) shows why solver choice matters. A hardware implementation must meet the service bound and account for the independent raw T error floor.
2. **Hardware and control protection.** The [walking banks](walking-lake-spatial.md) now have measured RTL service and buffering. The [protected build](walking-lake-protected.md) covers physical detector delivery and redundant resident control. Check timing, verify physical separation of the replicas and account for the voters, common inputs and final enable wiring.
3. **Scale and reuse.** The [universal gate set and terminal readout](walking-lake-hadamard.md) now run in protected RTL. Study routing capacity, backpressure, distance and clock budgets with continuing data. The [autocorrected T](walking-lake-auto-t.md) exercises measurement, reset and reuse. A persistent outcome can toggle an X/Z or Y/X basis or enable a Pauli. The [parity packet](walking-lake-parity.md) uses the dock latch for an internal basis choice and writes two results at once. A D4 reset can request a raw T in place of a checked factory transfer. General jumps on these bits remain outside the language. The present result establishes programmability inside a bounded family. Streaming new program bytes while running, recovery from exhaustion and handling a receiver abort each still need their own protocols.

## Noisy coverage

The [62 runs](walk-lake-program.json) cover every signed nonempty parity once with $d=7$, $p=2\times10^{-6}$, seed 1 and dock coin 0. All accepted on the first attempt, restored the five wire labels and scored zero residual error. Durations ranged from 248289 to 319633 ticks. Reusing the seed exercises different schedules under related draws. These runs are correlated and give no useful estimate of a logical failure probability.

The following replays the saved bytes, checks the logical targets and compares the inverse byproduct against an independent expression in the output basis.

```python
import json
from pathlib import Path
from php.walk_lake_pair import Run
from php.walk_lake_program import Target

for case in json.loads(Path("docs/walk-lake-program.json").read_text()):
    m, inv = case["mask"], case["inverse"]
    sim = Run(d=case["d"], p=case["p"], seed=case["seed"])
    result = sim.execute(request=bytes.fromhex(case["image"]), coin=case["actual"])
    assert sim.target == Target(mask=m, power=-1 if inv else 1)
    assert sim.known_frame == (m << 5 if inv and result["installed"] else 0)
    assert result["released"] and result["residual"] == 0
    assert result["fidelity"] > 1 - 1e-12
```

## Regressions

```sh
python -m unittest tests.test_walk_pair_program tests.test_walk_lake_program \
  tests.test_walk_lake_phase tests.test_walk_lake_machine tests.test_walk_lake_consumer \
  tests.test_walk_lake_pair tests.test_walk_lake_rect tests.test_walk_lake_sources \
  tests.test_walk_lake_examples tests.test_walk_lake_view \
  tests.test_walk_lake_sequence tests.test_walk_lake_evolution tests.test_walk_lake_prefetch
python -m tests.check_walk_lake_proof
```

The program tests include malformed packets, retry jumps, stale measurements, exhaustion and the two noisy inverse outcomes. The consumer test independently computes five-wire overlaps with faults interspersed through the tail. The [proof regressions](walking-lake-proof-checks.md) cover NARROW, adaptive packet transport, live cuts and both sources. Passing finite tests leaves the uniform bounds to the argument.
