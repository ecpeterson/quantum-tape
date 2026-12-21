# Replaying host-compiled surgery windows

> **Research archive.** See the [gallery](gallery.md) for the current two-ring processor and example programs.

[Host compiler](../php/walk_address.py) · [SystemVerilog player](../rtl/walk_address_replay.sv) · [Icarus replay tests](../tests/test_walk_address_rtl.py)

The host chooses every move. Each byte tells one or two neighboring columns which seams to open, which patches to prepare and which to retire. The player shifts to the next byte after \(d\) comparisons. It holds a second packet for the next lap. It never has to find a path, identify operands or know whether the enclosing operation is a CNOT or a SWAP.

At distance 7 the longest CNOT uses 13 windows, or 91 of the 112 comparisons. The last 21 comparisons run as ordinary walking memory. The next lap can start immediately.

## Stream

Each lap consumes 112 bits, most significant bit first in each byte. There are 13 command bytes in time order and one CRC byte. The CRC uses polynomial \(x^8+x^2+x+1\) (07 hex), zero seed, final XOR FF hex and no reflection. The receiver feeds all 112 bits through the CRC circuit and checks the raw remainder against F3 hex.

For example, these are the complete host packets for CX(0,4) and SWAP(0,4), in that order.

```text
08 18 19 1a 13 34 3b 14 0b 22 21 20 10 01
08 18 19 1a 1b 2b 22 21 20 10 00 00 00 70
```

Bit 7 is reserved and must be zero. Bits 6–3 select the operation. Bits 2–0 name column \(i\). Write \(j=i+1\), D for the upper data tape and W for the lower work tape. Only columns 0–4 participate. Pair instructions therefore allow \(i\) from 0 to 3. X preparations reset to + and Z preparations to 0.

| Op | Seams held throughout the window | Prepare at entry | Retire at exit |
|---|---|---|---|
| 0, walk, \(i=0\) | — | — | — |
| 1, down | XX at \(i\) | Z on Wi | Z on Di |
| 2, up | XX at \(i\) | Z on Di | Z on Wi |
| 3, right | ZZ on Di–Dj and Wi–Wj | X on Di, Wj | X on Dj, Wi |
| 4, left | ZZ on Di–Dj and Wi–Wj | X on Dj, Wi | X on Di, Wj |
| 5, turn | XX at \(i,j\) | Z on Wi, Dj | Z on Di, Wj |
| 6, split | XX at \(i\) | Z on Wi | — |
| 7, join right | ZZ on Di–Dj | — | X on Dj |
| 8, join left | ZZ on Di–Dj | — | X on Di |

Zero padding is part of the checksum. A memory lap consists of 13 zero bytes followed by FF hex. Complementing the checksum lets the receiver reject a full packet of zeros if the input sticks low.

## Timing

* All inputs are sampled on the rising edge of `clk`. Synchronous `rst` clears both buffers, the lap counter and the fault. After reset the first lap has no scheduled surgery while the player receives the first packet.
* `ce` consumes the current comparison and advances `step`, counting from zero through \(14(d+1)-1\). Hold `ce` low during intermediate fast clocks. The six-layer drive uses the current masks before the consuming edge.
* Each `bit_valid` edge takes one `din` bit, independently of `ce`. The last bit may arrive on the last comparison edge of the lap. With exactly one clock per comparison at distance 7, `bit_valid` and `ce` can both stay high. At other rates a shared clock schedule can generate the enables locally.
* At the lap boundary a valid packet becomes active at step 0 and `play_valid` goes high. The next packet can start arriving on the very next clock. Send complete idle packets during planned waits. An absent packet counts as an underrun.
* `xx[6:0]` marks vertical seams by upper endpoint. `zz[13:0]` marks horizontal seams by left endpoint. `prep_x`, `prep_z`, `read_x` and `read_z` each have 14 bits. Bit \(i\) denotes Di and bit \(7+i\) denotes Wi. Preparation masks appear only on the first comparison of a window, retirement masks only on the last. All mask bits are zero during a memory tail.

The receiver checks packet size, checksum and each field as it arrives. A bad successor leaves the current lap undisturbed. At the boundary, all surgery masks go to zero, `play_valid` goes low and `fault` stays high until reset. Recovery requires a new control session. The player assumes ordinary memory extraction continues when masks are zero.

## Evidence and limits

Run `python -m unittest tests.test_walk_address_rtl` with Icarus Verilog and `vvp`. The test streams 20 directed CNOTs and 10 unordered exchanges back to back, followed by a memory lap. It compares every clock against the Python window masks, including fast clocks that hold a comparison.

| Distance | Comparisons per lap | Test clocks per comparison | Available clocks per packet |
|---|---:|---:|---:|
| 3 | 56 | 2 | 112 |
| 5 | 84 | 2 | 168 |
| 7 | 112 | 1 | 112 |
| 9 | 140 | 1 | 140 |

The distance-7 fault test flips each of the 112 bits of CX(0,4) separately. It also supplies six invalid command fields with correct checksums, three bad lengths (0, 111 and 113 bits), a full packet stuck low and a full packet stuck high. All 123 cases suppress the bad packet and retain the fault across later valid packets.

The host must check occupancy and certify its schedule. A checksum cannot detect replacement by another valid packet. The test assumes a reliable clock and local logic. It checks digital control lines and leaves physical distribution, decoder programming, Pauli tracking and timing closure to separate tests.
