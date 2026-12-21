# The encoded ring

[Construction 5.5](https://arxiv.org/pdf/2611.23919#page=52) brings together
the program decoder, the operation bank and a memory tape. Start in
[`s5_3_system.run`](../php/s5_3_system.py). The same execution produces
the host's readout, the final decoded quantum state and the ring
drawings in **Encoded device**.

```sh
python3 -m php view --seed 7
python3 -m php run examples/interference.phpq --device system --levels 2 \
    --fault 38:T0:gate:0:Y --fault 38:T0:gate:1:Y --trace build/pair.json
python3 -m php view examples/interference.phpq --seed 7 --levels 2 \
    --fault 38:T0:gate:0:Y --fault 38:T0:gate:1:Y -o build/pair.html
```

The runtime uses a concrete [Steane code](https://errorcorrectionzoo.org/c/steane)
for both storage and computation. In [§2.2.2](https://arxiv.org/pdf/2611.23919#page=16)
the memory runs the computation code's identity gadget repeatedly. Here
every surviving memory and auxiliary block undergoes recovery at every
station, whether the instruction was active or idle. The earlier
[Shor experiment](blocks.md) remains available separately.

## Compare classical wiring

Use `--broadcast` with `view` or `run --device system` for
[fast classical paths](ribbon.md#follow-a-broadcast) inside each visit.
The pulse can reach every leaf at once. Syndrome bits can reach the
decoder directly. A shorter visit has fewer transfer links on which a
data qubit or an ancilla can pick up a Pauli. The pin protocol, issue
schedule and gate fault locations stay the same. With ideal transport,
the two layouts reproduce the same seeded trajectory.

```sh
python3 -m php run examples/interference.phpq --device system --seed 7 \
    --p .012 --physical-p 2e-5 --logic-p 2e-7 --swap-p 4e-8
python3 -m php run examples/interference.phpq --device system --seed 7 \
    --p .012 --physical-p 2e-5 --logic-p 2e-7 --swap-p 4e-8 --broadcast
```

At that fixed SWAP rate the expected fault count goes from 12.05 to
5.28. Seed 7 yields 14 and 6 transfer faults and readout `11` for both.
Use the same rate for a wiring comparison. Automatic galleries choose a
different rate per layout to keep faults visible. A numbered SWAP site
can move or disappear when the layout changes, so use the same layout
to replay a physical address. The [§6 grid](fast.md) changes the logical
schedule separately.

## A fault to follow

Open `build/index.html` with the local-relay settings above. Switch
between [Full circuit](circuit.md) and [Full circuit · 1D](ribbon.md)
at the same tick. The miniature ring and logical circuit stay above the
physical drawing. Click a slot in the ring to follow it, or a logical
gate to jump to the tick when it acts. Purple marks on the tick slider
denote gates on the selected slot.
Orange marks denote circuit faults anywhere on the ring. Each entry in
**Ring faults** selects an individual output, including multiple faults
at a single tick. At higher levels this also selects its seven-lane group.

The automatic gallery uses a fresh initial seed on each export unless
you specify `--seed`. The default circuit records three shots with
consecutive seeds. The random draws are independent of the playback
and are never conditioned on a hit. With seed 7 the first shot has
25 quantum faults, including 14 on SWAPs. A lower rate can give zero.

In the seed 7 shot, select q12 at tick 22 in **Ring faults**. Amber
traces the [faulty ancilla](physical.md) into the data and the decoder.
Advance one tick. New ancillas detect the remaining X and Z errors.
The highlight ends at the repair and is gone at tick 24. **Play**
advances at a fixed cadence, including across faults. Pause and use
**Shift + ← / →** in the 1D drawing to inspect each physical layer.
At tick 31, a fault on a CS magic-state encoder affects the spare
register CS.a5. Use the **Register** menu to compare that path with q5.

The highlight compares the recorded shot with a local replay that
omits the selected fault. Both use the same sampled measurement
branches, decoded commands and other faults. At each tick the
[tracker](../php/web/fault_trail.js) follows all surviving Pauli
differences to their next registers. A changed conditional phase can
alter the logical state beyond what a Pauli frame records. The viewer
flags that branch change and continues tracing the Pauli differences.
The end of a highlight therefore certifies only that the tracked
differences have ended. Use **Clear trace** or click an ordinary wire
to inspect a single path.

For a location within a recovery, the viewer opens the corresponding
encoder gate, CNOT pair, measurement, parity operation, decoder node or
repair. At other sites, such as a transport SWAP or magic-state encoder,
it names the operation and shows its effect at the entrance to recovery.
Meter, stream-edge and discarded outputs can have no subsequent recovery
of their own. The inspector identifies the distinct surviving register.
The ring list counts quantum outputs, measurement bits and decoder gates.
The footer counts packed interface circuit faults and external wire
flips separately.

## Controlled comparison of code levels

For a fixed experiment, use the explicit `--fault` option. The table
below uses seed 7 on the [interference circuit](../examples/interference.phpq)
with no random circuit faults. At time 32 the program requests T on q0.
The entry switch moves the block at 37. The T tile fires at 38, and the
exit switch returns the block at 39.

| Faults at the T output, before recovery | First X and Z syndromes | Net physical correction in each plane | Residual frame at 38 | Host bits |
| --- | --- | --- | --- | --- |
| Y on lane 0, level 1 | 001 | 0x01 | I | 11 |
| Y on lanes 0 and 1, level 1 | 011 | 0x04 | Y | 01 |
| Y on lanes 0 and 1, level 2 | 011 | 0x7b | I | 11 |

A level-one decoder sees column 1 XOR column 2 and chooses column 3.
Now lanes 0–2 together act as a logical Y. In the two-level block this
is one bad child. The parent sees syndrome 001 and toggles all seven
leaves of that child. The net action is 0x04 XOR 0x7f. The outgoing
mask 0x78 on both planes is a stabilizer. It acts trivially on the
encoded state even though four lanes are still marked.

At tick 32 choose **Classical logic** to see the protected command and
the metronome samples that locate its frame. In **Full circuit** select
the logical T to jump to tick 38, when that earlier command reaches
the payload. The **Issue**, **Taps** and **On data** rows distinguish
these stages. At tick 58 select either operand to inspect the two sides
of CS. Observe q0 and q1 at 81 and 82 for the actual measurements. The
host bits in the table are individual samples. The logical frame and
the Bloch vector give more information than agreement of two sampled
strings.

For a decoder error, try
`python3 -m php view --seed 7 --fault 14:q0:x.logic:0:X -o build/xor.html`.
A faulty check induces an unnecessary X at tick 14. Step one tick
to see the next station remove it.

## What runs in one shot

1. **§5.1, Figure 2.** The host encodes each command plane. Wires can
   flip before the computation code freezes the received bits. The
   [protected interface circuits](encoded_interfaces.md) recover framing
   by majority, decode every sliding window, gate it with the recovered
   mark, stagger the contributions and XOR them. The opposite path
   encodes even dummy readouts before transmission. The external host
   keeps only requested measurements. The 13-pin processor adds four
   input wires for circuits using the native T extension.
2. **§5.3, Eq. (24).** `_routing` derives one-hot pulses solely from the
   decoded commands. Each delay is another protected classical layer.
   Both CS operands use the same stream offset by one tick. A bad pulse
   after the entrance can miss its exit and discard data. Source labels,
   requested measurements and the intended opcodes never steer a switch.
3. **§§2.2, 4.5.** For width W, issue i reaches station s at time i+s.
   It carries slot i mod W. Each slot starts fresh on its first issue
   and finishes after its last complete lap. The compiled model samples
   both transport layers on each link carrying a qubit. The odd outputs
   move backwards and never feed back under this noise model. Station
   distances are the logical delays in [the timing table](simulation.md#5--what-drives-a-gate).
   The interface's common latency has been subtracted.
4. **§5.2, Figure 12.** Each switch uses the three Toffolis of §2.2.
   With a common basis-state enable, each acts as a transversal CNOT
   or a wait. The simulation propagates faults between all three.
   MR exchanges a block with a fresh encoded one and measures the ejected
   block. H, T and CS run even on bypassed auxiliaries. ADV aligns the
   second CS operand one station early. A fresh padding block fills the
   missing partner at either end of the finite stream. Auxiliary outputs
   are traced out after their return switch.
5. **§4.3.** [Gadgets](../php/s4_3_gadgets.py) extracts X errors with a
   fresh logical-plus target and Z errors with a fresh logical-zero
   control. Faults can cross the extraction CNOT back into the data.
   Measured words run through the [concatenated Hamming circuit](steane.md).
   Only its outputs determine the physical corrections. The outgoing
   frame persists through later operations, including the next lap.

Every path has a live block while in use. The implementation stores
travelling registers by slot index and recycles their workspace. The
`elapsed` count includes the final W−1 drain ticks. The single-shot
`probabilities` field describes the final state after ideal diagnostic
decoding and any program resets. The bits under `output` have already
passed through the physical meter, readout encoder, wires and host decoder.

## Where the non-Clifford work went

Write the state as P E |ψ⟩. E encodes each logical register recursively.
P has two physical bit masks per block. The [logical engine](simulation.md)
stores the joint state |ψ⟩, including its entanglement. H swaps the two
masks. CNOT XORs X forward and Z backward. An encoder table propagates
a fault at each individual preparation and gate output through the
remaining Clifford circuit. A single early error can spread over many
leaves. It would be inaccurate to replace it with independent errors on
the final block.

T uses an encoded magic block T|+⟩, a transversal CNOT from the data,
a Z readout of the magic block and a conditional S. The unframed
measurement bit m is uniform. Its two branches put T or T† on the data.
The simulator samples a whole physical word for m, applies the propagated
faults, and runs the noisy decoder to obtain b. Only b controls the S.
The unframed phase exponent in units of π/4 is 1−2m+2b. For T†, negate
the exponent. The physical S or S† also XORs the data X mask into Z.

CS executes three such injections and two transversal CNOTs. If the three
sampled powers are u, v, w, the phase on basis values a, b is

```text
u a + v b + w (a XOR b) = (u+w) a + (v+w) b − 2w ab    mod 8.
```

Store two vertex phases and one pair phase. The CNOTs still propagate
the physical masks and their own faults. This works even with wrong
injection branches. A chain of 127 CS gates on 128 plus states can
therefore keep one two-term factor per logical qubit. Later H gates
can force exponential growth. The simulator enforces `--max-terms`
before growing a factor too far.

The Boolean tapes consist entirely of basis records. Each logical layer
acts on the preceding decoded values. Its outputs receive independent
bit errors on the leaves of fresh encoded words and go through a
concatenated decoder, including noisy logic. The calculation uses the
[translation property](steane.md) to omit the random codeword and decode
only the error. An integer packs the same physical lane for many logical
outputs. When every gate is clean, this channel is exactly the identity
and can be skipped. Boolean ancillas never interfere again. Sampling
their records is equivalent to retaining orthogonal controls and tracing
them out in this model.

## Target a location

`--fault TICK:BLOCK:SITE:INDEX:PAULI` is repeatable. Indices start at zero.
Unknown locations, inactive paths and out-of-range indices are errors.
Scheduled faults add to any stochastic faults. Two identical flips at
one location cancel. The [location model](../php/s3_locations.py) counts
both events. A quantum location accepts X, Y or Z. A Boolean output or
meter bit accepts X.

| Block | Meaning |
| --- | --- |
| `q0`, `q1`, … | Memory registers, including the placeholder while a payload is away |
| `H0`, `T0`, `CS.a0`, `CS.b1`, … | Auxiliary register for the numbered slot |
| `meter`, `edge` | Fresh MR path and CS boundary padding |
| `pins` | Packed interface or control layer, addressed below |

| Quantum site | Index and timing |
| --- | --- |
| `prepare`, `move1`, `move2` | Leaf after encoding or after the respective transport SWAP |
| `swap.2500.1.a` | Leaf on the ancilla rail after the first transport layer of local station 2500. Use `d` for data and 2 for the second layer. |
| `mr`, `enter.H`, `exit.T`, `enter.CS.a`, … | Leaf after switch. Append `.1` or `.2` for either earlier Toffoli output |
| `gate` | H output or final T correction slot |
| `magic`, `couple`, `ancilla` | T magic preparation, data and magic outputs of its CNOT |
| `measure`, `logic` | Measured bit or decoder gate on T or the meter |
| `t.*`, `tdg.*`, `cx1`, `cx2` | On CS paths, prefix T sites with `t.` or `tdg.` for the inverse injection on b. CNOT outputs use `cx1` and `cx2` |
| `x.prepare`, `x.ancilla`, `x.extract`, `x.measure`, `x.logic`, `x.correct` | X extraction ancilla, ancilla and data CNOT outputs, readout bit, decoder gate and data after repair. Replace `x.` with `z.` for the second pass |

For example, isolate a [sampled transport fault](ribbon.md#follow-a-swap-fault)
by copying the displayed address and prefixing its ring tick.

```sh
python3 -m php view --seed 7 --p 0 --swap-p 0 --fault 43:q5:swap.2500.1.a:3:Y -o build/ancilla.html
```

The station belongs to the interacting group. The leaf follows the
moving wire through permutations. The viewer gives its instantaneous
physical lane separately. A station after measurement or outside the
selected register's live interval is invalid.

Append `.encode` to any preparation site including `magic` to address its
internal encoder. Indices 0 through n−1 are the n physical inputs. Gate
outputs then follow [encoder()](../php/s4_3_steane.py) in execution order,
outer level first, groups left to right, control before target. For instance,
`1:meter:prepare.encode:0:X` corrupts the source of the fresh replacement
for q0. Encoding spreads it to an entire logical X.

Decoder indices follow increasing level, then group. Each group has
36 outputs. Indices 0–8 are check XORs, 9–22 are selector ANDs, 23–29
are correction XORs and 30–35 are parity XORs. A bad local gate can
produce a repair for a clean block. Try `14:q0:x.logic:0:X` and compare
the outgoing frame with the next station's incoming frame.

For `pins`, TICK is the first source tick of a batch, a multiple of 256.
See [the column order](encoded_interfaces.md#address-a-logical-fault).
Bit j occupies physical indices j×n through (j+1)×n−1. The additional
`route.H.0`, `route.MR.1`, `route.CS.9`, etc. have a single column,
one bit per source tick. Zero means the one-hot conversion, then each
integer counts a delay. Append `.logic` to target a decoder gate. Its
index is gate × batch width in bits + j.

```sh
# One corrupted switch between entry and exit discards the H output.
printf 'QUBITS 1\nH 0\nM 0\n' | python3 -m php run - --device system \
    --fault 0:pins:route.H.3:112:X --fault 0:pins:route.H.3:113:X

# Change only the readout encoder's input. The physical measurement is 1.
printf 'QUBITS 1\nM 0\n' | python3 -m php run - --device system \
    --fault 0:pins:readout.window:112:X --fault 0:pins:readout.window:113:X
```

## Read a trajectory from Python

```python
from pathlib import Path
from php.circuit import Circuit
from php.s5_3_system import run

c = Circuit.parse(Path("examples/interference.phpq").read_text())
r = run(c, levels=2, seed=7, trace=True,
        faults=["38:T0:gate:0:Y", "38:T0:gate:1:Y"])
visit = r.tracks[0][38]
assert visit["before"] == ["0x3", "0x3"]
assert visit["after"] == ["0x78", "0x78"]
assert visit["residual"] == "I"
assert r.output == "11"
```

For slot q at time t use `tracks[q][t-q]`. The two masks are X then Z.
The `register` field names the active path. The two entries of `recovery`
give the [X and Z extraction records](physical.md#reading-the-trace).
The visit describes the selected payload after routing. Its fault list
also includes faults on the other paths of the same slot. With `trace=True`, the sparse `parallel` dictionary contains independent
recoveries for other live registers when they have faults or carry a
nonzero frame. `full=True` also records the clean spare recoveries, the
CS stream-edge injections and all protected signal values in `signals`
and `routing`. The browser uses this complete trace. Each visit's
`inputs` contains the travelling frames before preparation and motion.
The [compiled ribbon](ribbon.md) starts from those frames. The local
fault lists of parallel registers are subsets of the visit's list.
Count the latter once. On a noisy transport visit, `swaps` records
the station `x`, `phase`, `leaf`, `rail` (0 data, 2 ancilla) and
equivalent gate fault `raw`. Each such event is already included once
in `faults`, at that gate. The compact recovery records include its
effect there. **Full circuit · 1D** restores the exact physical time of
the hit. `before` is just before extraction. `correction` is the net intended action, and
`after` includes errors during extraction and repair. `checks` records
both decoder trees. Levels 3 and 4 omit groups with zero syndrome and
zero correction to keep large recordings small. The standalone
`Steane.recover(trace=[])` always records every node. The `meter` and
`injections` records include the sampled word and the branch actually
used. The residual frame and Bloch vector use a hypothetical perfect
decoder for observation. A clear frame alone cannot establish that a
command or injected phase was correct.

In full traces, `protection` stores the nonzero flip masks for each
protected classical batch. Plane numbers below `lanes` select physical
bits. Plane `lanes + j` selects decoder output j in `Steane.decode_many`
order. Within a plane, position i selects wire `i // size` and source
tick `tick + i % size`. Sparse masks list positions. Dense masks are
hexadecimal strings. Two flips at the same location cancel in these
masks but both count toward the fault statistics.

`errors` compares pin streams and decoded symbols. `stats` counts the
operations on all paths, including empty ones. A changed magic branch
is measured relative to the unframed state. `classical` records packed
layers with faults and a hex mask of changed outputs. The JSON trace
also includes the complete external transmissions. Independent random
streams for data measurements, ancillary branches, wire errors and
fault locations make the draw reproducible with or without recording.

## Scope and noise assumptions

- `--p` is the external wire flip probability. `--physical-p` applies
  independently to ordinary quantum gate outputs (uniform X, Y or Z)
  and each classical basis lane (bit flip). `--logic-p` controls
  measurement-bit and decoder-gate flips. For `view`, the automatic
  rates are `--physical-p 2e-5 --logic-p 2e-7`, a SWAP rate targeting
  twelve hits and external `--p .012`. Specifying a circuit rate or
  scheduled fault switches off the automatic circuit rates. Then an omitted
  `--physical-p` is zero and `--logic-p` defaults to `--physical-p`.
  Use `--logic-p 0` to isolate physical errors from decoder faults.
  No stochastic noise is enabled by default in `run`.
- A numeric `--swap-p` samples the two forward transfers per live
  quantum wire per link throughout the compiled circuit. This replaces
  the incoming `move1` and `move2` draws. Zero gives ideal transport.
  Omit it outside the automatic gallery to retain the original two draws
  at `--physical-p`. The transfer RNG is independent of all gate draws.
  `stats.quantum_swaps` counts live trials and `stats.swap_faults` is
  included in `stats.quantum_faults`. `stats.moves` still counts incoming
  block moves. See [the timing model](ribbon.md#how-transport-noise-is-sampled).
- `--levels` accepts 0 through 4, from one bare qubit to 2,401 leaves
  per data block. `--max-visits` bounds W times the issued ticks.
  Recording all stations costs much more memory than a single shot.
- [Ingredient 4.2](https://arxiv.org/pdf/2611.23919#page=39) specifies
  properties of a family of local fault-tolerant gadgets. This model
  chooses a finite circuit and a gate-output noise model. It contracts
  uninterrupted runs of SWAPs and the implementation of Boolean gates.
  Classical copy and transport are ideal. Controls are held constant within a switch. Magic
  sources and other fresh encoders are unverified. Decoder gates are
  fallible elementary Boolean locations even at the outermost level.
  A single source or decoder fault can cause a logical failure.
  Increasing the level need not improve reliability under this model.
  The routed 1D circuits cover each active register group. The simulator
  does not place the entire chip, equalize pipeline delays or claim a threshold.
- The [expanded reference](../php/s4_3_reference.py) checks individual
  level-one gadgets on physical amplitudes. The [gadget tests](../tests/test_gadgets.py)
  compare noisy branches and joint observables. The [system tests](../tests/test_system.py)
  exercise the complete ring, including faulty control delays and the
  external host. The [physical grid tests](../tests/test_encoded_grid.py)
  check the same gadgets in Bell chains, memory and delayed fixups.
