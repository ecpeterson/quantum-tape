# Inside the protected control and readout tiles

[Figure 2 and §§2.3, 5.1](https://arxiv.org/pdf/2611.23919#page=15) use
two codes for distinct tasks. The [wire code](interfaces.md) corrects
individual bits corrupted at the boundary. The computation code protects
the decoder, metronome and readout encoder themselves. In
[`s5_1_encoded.py`](../php/s5_1_encoded.py), `protect` passes each logical
bit at a circuit boundary through its own computation-code block.

## Watch the host encode a command

Expand **Instruction encoding** below **Logical circuit** in either layout.
In **Compare layouts**, select **§5 Tape** and then **See CS instruction · t 816**.
The ring symbol is `011`. The T enable is off and the two base bits
are on. On each base plane, lane 0 carries `1000` from issues 816–819.
The ideal host sends `0000000111111111` on that wire over ticks 816–831.
Advance one tick to see the next XOR, or use **Classical logic** to
inspect the protected decoder. The tape's switches see the command
later, and CS acts on the data at tick 826.

The host is outside the device. [`_serialize` and `encode`](../php/s5_1_interfaces.py)
split each bit plane into four parallel messages per 16-tick frame.
For each four-bit message, the binary [16,4,8] code sends all 15
nonempty subset parities in mask order and repeats the full parity.
The panel uses the recorded words on each side of the noisy wires.
Ticks refer to the source frame throughout, with the common pipeline
latency removed. A decoder can use the entire word before acting on its
first bit. The physical encoder inside the **readout** tile protects
results traveling back to the host.

On **§6 Grid**, click **See the transfer**. The [grid control
interface](../php/s6_3_controls.py) uses the same code with a third
opcode plane and a separate serial address. Select **Address · t 116**
to inspect the address bits, **Bell · t 121** for the `111` access
command, and **Apply CS** for the `010` gate at t 128.

## Inside the chip

Follow a 16-tick frame through the system.

1. **Host → INJECT.** The external computer encodes the two command
   planes as eight parallel binary strings. `p` and `flips` affect these
   wires and the metronome. Each bit enters the computation code once.
   ADV paths then distribute that value to every window that needs it.
2. **Metronome, Eq. (4).** At each possible starting tick, a bitonic
   sorting network compares 16 samples, spaced 16 ticks apart. A comparator
   emits AND and OR. Both can use Toffoli into fresh targets, with negative
   controls and an inverted target for OR. An ascending network of depth
   ten places the strict majority bit at zero-based index 7. A tie gives
   zero. The clock continues for another 240 wire ticks for these votes.
3. **Control, Eqs. (5)–(6).** For every window, the decoder uses XOR
   checks followed by depth-six sorting networks. The recovered mark
   gates the results with AND. Each wire contributes four bits. Delay
   bit `j` of lane `i` by `4*i + j`, then combine all contributions
   with a four-level XOR tree per command plane. Even the 15 unaligned
   windows in a clean frame run the entire logic. A fault after masking
   can make any one of them contribute to the output.
4. **Readout, Construction 5.4.** Four parallel encoders take the Z
   results and dummy values. Two XOR layers construct the 16 codeword
   positions from the four message bits. First compute all pair parities,
   then the triples and full parity. Mask, stagger by codeword position,
   and XOR as above. After EJECT and wire noise the host applies its
   external nearest-word decoder. The Z-sampling equivalence is explained
   in [the interface notes](interfaces.md).

The optional T control uses another four input wires and shares the
recovered marks. Pass `pulses=tx.pulses` to `encoded_extra_control` and
`encoded_readout`. Standalone calls without pulses run a separate
protected metronome with a clean input wire.

## Why eight votes per message bit suffice

The wire code sends all nonempty subset parities of a four-bit message
and repeats the parity of all four bits. Denote the received parity for
subset mask `m` by `v[m]` and supply `v[0] = 0`. For each coordinate
`e` in `8, 4, 2, 1` there are eight masks lacking that coordinate.

```text
vote(m, e) = v[m] XOR v[m | e]       where m & e == 0
```

In a clean word the other message bits cancel and each vote equals the
desired bit. For a fixed coordinate the eight pairs are disjoint. Use
the first full parity for coordinates 8 and 4 and its duplicate for 2
and 1. Each bad wire bit spoils at most one vote per coordinate. With
up to three bad bits there are at least five correct votes out of eight.

The protected decoder and the ordinary nearest-word decoder can disagree
outside that radius. For example, flip positions 0, 1, 3, 6 and 14 in a
zero codeword. The hardware votes yield `0100`, while the host decoder
selects `0111`. Neither recovers the original. The
[tests](../tests/test_encoded_interfaces.py) exercise all 11,152
message and correctable-error combinations through the circuit.

## Address a logical fault

The hook has signature `protect(stage, tick, value, width) -> int`.
The simulator packs a batch of up to 256 adjacent source ticks into
one integer per column. With `m` ticks in this batch, position
`column * m + offset` is the logical bit for source tick
`tick + offset`. The first column occupies the low bits. `width`
counts the total number of protected bits at this stage. The result
must fit the same width. Batches include zero padding to a multiple
of 16. Delayed columns retain their high bits for the next batch.

This experiment isolates an uncorrected logical fault on the low
command bit at tick 5. Other boundaries pass their values through
unchanged. The command becomes H even though every wire was clean.

```python
from php.s5_1_encoded import encoded_control

def fault(stage, tick, value, width):
    if stage == "control.out" and tick == 0:
        return value ^ (1 << 5)
    return value

tx = encoded_control([0] * 16, fault)
assert tx.errors == 0
assert tx.mismatches == (5,)
assert tx.decoded[5] == 1
```

The stage prefix is `clock`, `control`, `extra` or `readout`.
Columns follow wire order, then bit order within each wire. Low
command wires precede high command wires.

| Suffix | Packed values |
| --- | --- |
| `inject` | One per incoming wire. The clock includes the lookahead tail. |
| `window` | 16 aligned inputs per stream, earliest first |
| `pairs` | Control only, eight XOR checks per message bit |
| `sort.0` … `sort.8` | Comparator outputs. The eight-input decoder stops at `sort.4`. |
| `vote` | Selected outputs from the final comparator layer |
| `parity`, `encode` | Readout only, 10 intermediate and then 16 final bits per lane |
| `fanout`, `mask`, `delay` | Copies of the mark, masked data, staggered data |
| `xor.8`, `xor.4`, `xor.2`, `out` | Successive XOR reductions. `control.out` has low then high plane. |

For `n` padded issue ticks the clock protects `162*n + 240` bits,
the two command planes `1830*n`, and readout `372*n`. The T plane
adds `915*n`. These are **logical block visits**. A batch is a
simulation optimization. It does not alter the pulse period or
the number of wires. Logical layers include comparator outputs,
fanout and delay endpoints. Intermediate physical routing and
individual ancillas within those operations are contracted.
The supplied hook determines how faults and recovery act on the
blocks. The scalar check in the tests uses an independent Steane
word for every bit at every boundary.
