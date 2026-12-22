# Changing basis on the walking rings

The [fixed-bridge processor](walking-lake-strips.md) uses the same serial program with independent strip clocks. The common lap, physical layout and timing examples below describe the earlier continuous configuration.

[Compiler](../php/walk_lake_program.py) · [Surgery](../php/walk_lake_machine.py) · [Controller](../rtl/walk_lake_system.sv) · [Toffoli experiment](../php/walk_lake_universal.py) · [Matrix run](walk-lake-universal.json) · [Readout run](walk-lake-toffoli-readout.json)

The missing operation was a data Hadamard. Every previous data program sent each basis vector to one basis vector times a phase. Even CCZ has that property. A standalone H, the existing CX and the existing T injection now give a universal gate set. The machine still has five wires and a bounded program store. The gate set describes what can be composed, without promising that an arbitrarily long circuit fits in one load.

## How D4 changes basis

Keep D4 in its usual orientation. Launch a new $|Y+\rangle=(|0\rangle+i|1\rangle)/\sqrt2$ for each of three contacts. A horizontal neighbor supplies ZZ and a vertical neighbor supplies XX. Read and discard each neighbor before launching the next. This uses the existing Y preparation circuit at **one additional launch position**, V4. Its runway uses V5. D5 needs D6 as before. D5 is also the Bell port, so the new request runs between factory requests.

```text
                       time →
              first            middle             last
D row    … D3  D4══D5     … D3  D4  ·       … D3  D4══D5
                                  ║
V row    …  ·   ·   ·     …  ·   V4  ·       …  ·   ·   ·
               ZZ                XX                ZZ
             read X            read Z            read X
```

At distance seven the guard slot is 328 rounds. Times are relative to the start of the native H block. Each launch gets a slot before it becomes live, then a slot of walking memory. A join and a read each take two slots including their guard.

| Leg | Fresh Y enters | Join interval | Destructive read | End of guard |
|---|---:|---|---|---:|
| D5 | 328 | ZZ [656, 984) | X at 1,640 | 1,968 |
| V4 | 2,296 | XX [2,624, 2,952) | Z at 3,608 | 3,936 |
| D5 | 4,264 | ZZ [4,592, 4,920) | X at 5,576 | 5,904 |

Padding to a revolution boundary costs another 32 rounds. The walk continues throughout. `compile_h(i)` routes any other wire to D4 and back with the existing SWAPs. All five data labels are restored. These times exclude the end-of-job diagnostic.

| Wire | Packet in hex | Layers | Rounds at d = 7 |
|---|---|---:|---:|
| D0 | `63 18 1f 18 40` | 69 | 38,864 |
| D1 | `63 1b 1f 1b f4` | 57 | 32,368 |
| D2 | `63 1d 1f 1d 9b` | 45 | 25,648 |
| D3 | `63 1e 1f 1e 2f` | 27 | 15,792 |
| D4 | `61 1f bd` | 9 | 5,936 |

## Six raw bits and two frames

For each leg take the joint meter XOR the subsequent destructive meter, giving $a,b,c$ in order. A reported minus eigenvalue is one. Up to a global phase the all-zero measurements give $S(H S^\dagger H)S=ZHZ$. The fixed signs matter. With arbitrary meters the physical operation, ignoring noise, is

$$
 X_4^{1\oplus a\oplus b} Z_4^{1\oplus b\oplus c} H_4.
$$

The controller captures the six raw meters over the existing local input and folds this Pauli into the known frame. Independently the decoder folds changes to those same meters into its estimated frame. In the ten-bit encoding X4 has weight 16 and Z4 weight 512. The six decoder columns are `16, 16, 528, 528, 512, 512`. The constants cancel in differences. H exchanges the incoming X4 and Z4 bits in **both** frames.

The [projector tests](../tests/test_walk_lake_hadamard.py) multiply the actual two-qubit projections for all 64 meter words, eight choices of Y signs and four input Paulis. Every branch has squared norm $1/64$ and agrees as an operator on an arbitrary input, including one entangled with a spectator. This also justifies sampling the raw bits uniformly in the simulator. No T state is needed.

There is a further change to T consumption. A known Z byproduct can now become X. The D4 X entering the next ZZ selector is the XOR of the estimated and known X bits. With installed S bit $j$ and inverse flag $v$, the known Z update before the fixed return CX is $z_k\gets z_k\oplus j(x_k\oplus v)$. The estimated frame carries its own $j x_e$ and resource terms. [Independent projections](../tests/test_walk_lake_h_evolution.py) include noisy resources, both T signs and interleaved H gates. After H the simulator keeps 32-by-32 branch operators to score interference. The RTL continues to hold only the two ten-bit data frames.

## What the host sends

`pack_sequence` still accepts one through sixteen complete requests in the checked serial envelope. The legacy T request retains its two CRC8s, predicates, attempt bound and route restrictions. The two additional packet types used here each have one CRC8, covered also by the outer CRC32.

| Packet | Bytes before CRC8 | Meaning |
|---|---|---|
| `Clifford(gates)` | `0x60 \| count` followed by 1–6 route IDs | Sequential CX or SWAP (1–30), or native H4 (31). No T attempt. |
| `Readout(x_mask)` | `0x80 \| x_mask` | Last request only. Measure every Di in X for a set bit i, Z otherwise. |

Standalone gates occupy blocks 36–41. On a cold start the factory row stays empty. A warm factory continues walking and carries its prefetched signs through the gates. The next T request starts warm only if an actual prefetch exists. A failed batch retries only its own request. It cannot repeat a preceding H.

Block 42 interprets all five route bits as the readout mask. Even 31 means all X here. One layer measures all five data slots simultaneously. D0–D3 arrive on the four raw meter lines at layer close, D4 on the low line at retirement. For each bit, XOR the raw result with the decoder's read sign and the incoming combined X frame for a Z read or Z frame for an X read. The voted outputs `read_valid` and `read_bits` become usable only on successful release. An abort, lost vote or exhausted factory suppresses them. The raw meter inputs are local device signals. No new host instruction line or mid-program host response is needed.

```python
from php.walk_lake_pair import Run
from php.walk_lake_program import Readout, compile_h, pack_sequence

wire = pack_sequence([compile_h(4).to_bytes(), Readout(16).to_bytes()])
r = Run(p=0, input_label=19).execute_sequence(wire)
assert r["readout"]["value"] == 19
```

`input_label` is simulator stimulus. The simulated measurement samples the actual branch with its true Pauli and read faults. The classical device receives just the raw bits and local syndrome inputs. The result is terminal. It consumes the data and returns no live frame. A diagnostic probe and drain still close the simulation after the signed reads, including any surviving factory memory.

## Toffoli in one load

For controls D0, D1 and target D2, the compiler emits H2, the [seven signed parity phases for CCZ](walking-lake-sequence.md), then H2. The ten-request version appends an all-Z read. Both recordings use protected spatial RTL, distance 7, $p=2\times10^{-6}$, seed 1 and a deliberate Z on the first seed of the second T request. Its CHECK results are 3 then 0. No decoder reset occurs between requests.

| Quantity | Quantum output | Five-bit readout |
|---|---:|---:|
| Program bytes including checks | 134 | 136 |
| Physical rounds before diagnostic | 2,158,464 | 2,159,136 |
| Layers | 3,778 | 3,779 |
| Detector hits | 32,592 | 32,596 |
| Peak service clocks per row | 29 | 29 |
| Stall clocks at 100 clocks per round | 0 | 0 |

For the quantum output the independent target sends $x$ to $x\oplus4$ if both low bits are set and to $x$ otherwise. After the advertised output frame 921 is removed, the largest entry error is $2.23\times10^{-16}$, using a **single** phase for all 32 columns. D3 and D4 are spectators. The measured program starts in `10011` (D4 on the left). Raw `01110` XOR correction `11001` yields `10111` in RTL. These are related functional runs with a forced rejection. They give no logical failure rate or timing-closure guarantee.

## Checks and limits

The [reverse flow audit](../php/walk_lake_flow_check.py) follows both D5 lifetimes separately. It checks the Y signs, the V5 runway, all 32 terminal bases and the allowed overlaps. The [adaptive argument](walking-lake-adaptive.md) still depends on the local erosion, source and control hypotheses. A [directed RTL test](../tests/test_walk_lake_universal.py) inserts an X on D1 and a Z on D4 at tick 5,935. The H packet ends with truth 514 and estimate 0. Both pending corrections cross into the readout packet, which has truth 0 and estimate 18. The final bits remain correct. Separate [replica tests](../tests/walk_lake_protected_tb.sv) upset a captured H meter and a readout bit.

As a distance check, H4 followed by X4 and Z0–Z3 readout returned the input 19 at every odd distance from 7 to 17 in software with the background noise above. At distance 17 the shared-engine RTL also returned 19 after 357 hits and 6,804 physical rounds. These are single shots.

The walking decoder, feedback, basis masks and output corrections run in RTL. Source-local checked matching, quantum evolution and raw logical meter sampling remain in software. The extra Y station must deliver the same source contract as the existing ones. The [autocorrected T experiment](walking-lake-auto-t.md) adds mid-circuit data reads, reset and conditional action. A fabricated source, an unbounded instruction stream and clock closure remain outside these experiments.

```sh
python -m php.walk_lake_universal --protected --output build/toffoli.lake
python -m php.walk_lake_universal --protected --measure --output build/toffoli-readout.lake
python -m php.walk_lake_pair --continuous build/toffoli-readout.lake --protected --input-label 19 --strike-at 2
python -m unittest tests.test_walk_lake_universal tests.test_walk_lake_protected
python -m tests.check_walk_lake_proof
```
