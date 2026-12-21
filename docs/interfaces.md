# Following a program through the interfaces

[Figure 2, §§2.3 and 5.1–5.3 of the paper](https://arxiv.org/pdf/2611.23919#page=15)
describe protection at the chip boundary. The program code handles classical
errors frozen at entry. The readout code protects the results until the user
can decode them. Both directions use the same code here.

The wire counts in [`s5_1_interfaces.py`](../php/s5_1_interfaces.py) follow
[Construction 5.5 and Proposition 5.6](https://arxiv.org/pdf/2611.23919#page=52).
The introductory design in §2.3.5 uses separate activation lines. Equation
(24) combines the commands into two bits per tick.

| Wire index | Direction | Payload |
| --- | --- | --- |
| 0–3 | In | Low bit of the command |
| 4–7 | In | High bit of the command |
| 8 | In | Metronome shared by all lanes |
| 0–3 | Out | Z outcomes, padded at unused ticks |

Each wire string runs from the earliest tick on the left to the latest on
the right. Indexing starts at zero. Command values are 0 for idle, 1 for H,
2 for measure and reset, and 3 for CS.

The optional native T extension adds one more §5.1.6 control tile and
four input wires, taking the count to 17. It reuses the metronome.
Call `extra_control(t_bits, pulses=tx.pulses)` with one enable bit per
command tick. Its wire indices run from 0 to 3 within the extension.
Without an explicit pulse string the extension assumes ideal framing.

## Inspect a transmission

Run this from the repository root with `python3`.

```python
from php.s5_1_interfaces import N, control, readout

commands = [0, 1, 2, 3] * 4
tx = control(commands, flips=[(0, 1), (0, 6), (8, 0)])
print(tx.frame(0))
assert tx.clock[0] == "0" and tx.pulses[0] == "1"
assert tx.errors == 3 and tx.decoded == tuple(commands)

# Example outcomes, one per tick. Keep idle positions until after decoding.
outcomes = [0, 0, 1, 0] * 4
rx = readout(outcomes, pulses=tx.pulses, flips=[(1, 8)])
print([b for op, b in zip(commands, rx.decoded) if op == 2])  # [1, 1, 1, 1]

# One lost frame mark drops all its commands.
lost = control(commands, flips=[(8, N * i) for i in range(8)])
assert lost.framing_errors == (0,) and lost.decoded == (0,) * N
```

`sent` and `received` contain only the data wires. The inbound metronome
appears separately in `clock` and `tail`. For readout and extra control
`clock` is the user's reference cadence. In both directions `pulses` gives the marks used inside
the device. The simulator exposes `mismatches` and `framing_errors` by comparing
against the intended inputs. These diagnostics supply no feedback to the chip.

## Trace the tiles

1. **Program code, Ingredient 5.1.** Each 16-tick frame contains four consecutive
   four-bit messages per command bit. Lane `i` carries ticks `4*i` through
   `4*i + 3` of that frame. `encode` sends the parities of all 15 nonempty
   subsets of the four bits, in the order of integer masks 1 through 15,
   then repeats the parity of all four bits. The first message bit has
   weight 8 in the mask. For example, `0011` becomes `1100110011001100`.
2. **Interface, §5.1.4.** `_interface` independently flips each input or
   output bit with probability `p`. It then XORs explicit `(wire, tick)`
   faults. `errors` counts the net changed bits including the metronome tail.
   Give control and readout different seeds for independent noise. The
   input or output error probability is an effective parameter at INJECT
   or EJECT. Encoded logical transport and gates are ideal here.
3. **Metronome, Figure 4, §5.1.5.** `metronome` applies Eq. (4) at every
   position. For start tick `t` the window supplies 16 votes at
   `t, t+16, ..., t+240`. An 8–8 tie emits zero. The same input sample
   contributes to multiple votes, so framing failures can be correlated.
4. **Control, §§5.1.1–3 and 5.1.6.** `_deserialize` indexes sliding windows
   to implement the relative advances of Figures 10–11. It skips decoding
   windows whose output is identically zero by Eq. (5). At a mark it
   decodes each 16-bit window, delays lane `i` by `4*i`, and combines the
   outputs with XOR as in Eq. (6). A false mark really decodes a window
   starting at the wrong tick. Its outputs can cancel commands from both
   neighboring frames.
5. **Readout, §5.1.7.** `_serialize` uses the recovered marks to gate
   four parallel encoders. The external decoder knows the intended phase.
   Sampling Z before encoding gives the same classical distribution as
   applying the linear CNOT encoder and measuring every output in Z. Each
   computational basis string maps to a distinct codeword, and the
   measured qubits undergo no further coherent operations. This also
   preserves the conditional states of the unmeasured qubits.

## Bounds and timing

The linear code has parameters **[16, 4, 8]**. For any two distinct messages
their difference is nonzero, so exactly eight masks among the first fifteen
have odd parity on that difference. The repeated parity adds either zero or
one to the distance. Consequently the nearest-word decoder always corrects
up to three flips per wire per frame. Beyond that radius the lowest
integer message wins ties, and corruption can be silent. The
[tests](../tests/test_interfaces.py) try all 16 messages with all 697
patterns of weight zero through three and show an explicit five-flip
miscorrection. This fixed code permits a 16-candidate search. Demonstrating
the paper's asymptotic threshold would require a family of codes and a
physical model of the computation code.

Source ticks remove the common pipeline delay. The batch starts with empty
delay lines and zero-pads its last frame to 16 ticks. Data wires retain
that padding while `decoded` is trimmed to the supplied length. The sender
continues the metronome for 240 ticks so the final vote uses a full set
of noisy samples. A spurious window extending beyond the batch sees zero
data there. Contributions outside the batch are discarded. The model
therefore describes a finite experiment with known start time and excludes
faults before the experiment.
