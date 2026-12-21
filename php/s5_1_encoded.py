"""§§2.3, 5.1. Protected logical circuits for the chip side of Figure 2.

Bit-slice all sliding windows, including those not aligned with a frame.
Each column packs up to BATCH independent ticks, earliest bit first. The
caller supplies the physical computation code at every labelled boundary.
The external computer still uses the ordinary wire codec in s5_1_interfaces.
"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass

from .s5_1_interfaces import (
    K, LANES, LOOKAHEAD, N, Transmission, _check_bits, _deserialize, _interface,
    _marks, _pad, _serialize,
)

Protect = Callable[[str, int, int, int], int]
BATCH = 256


@dataclass(frozen=True)
class _Batch:
    protect: Protect
    name: str
    start: int
    size: int

    def layer(self, stage: str, columns: list[int]) -> list[int]:
        """Each bit of the packed value is a separate computation-code block."""
        # Padded streams and clock lookahead are multiples of 16. Use bytes
        # to pack the columns in linear time even in a large comparator layer.
        stride = self.size // 8
        data = b"".join(x.to_bytes(stride, "little") for x in columns)
        width = len(data) * 8
        result = self.protect(f"{self.name}.{stage}", self.start,
                              int.from_bytes(data, "little"), width)
        if not isinstance(result, int) or result < 0 or result.bit_length() > width:
            raise ValueError(f"{self.name}.{stage} returned a value outside {width} bits")
        data = result.to_bytes(len(data), "little")
        return [int.from_bytes(data[i:i+stride], "little") for i in range(0, len(data), stride)]

    def pack(self, stream: str, extra: int = 0) -> int:
        return int(stream[self.start:self.start+self.size+extra][::-1], 2)

    def unpack(self, value: int) -> str:
        return format(value, f"0{self.size}b")[::-1]


def _batches(protect, name, length):
    for start in range(0, length, BATCH):
        yield _Batch(protect, name, start, min(BATCH, length - start))


def _inject(protect, name, streams):
    """Construction 5.2. Inject once, before a bit fans out to many votes."""
    parts = [[] for _ in streams]
    for batch in _batches(protect, name, len(streams[0])):
        values = batch.layer("inject", [batch.pack(s) for s in streams])
        for chunks, value in zip(parts, values):
            chunks.append(batch.unpack(value))
    return tuple("".join(chunks) for chunks in parts)


def _windows(batch, streams, stride=1):
    """§§5.1.1–2. Relative ADV delays select the inputs of every sliding window."""
    mask = (1 << batch.size) - 1
    inputs = []
    for stream in streams:
        packed = batch.pack(stream, (N - 1) * stride)
        inputs.extend((packed >> (j * stride)) & mask for j in range(N))
    return batch.layer("window", inputs)


def _majorities(batch, bits, size):
    """Bitonic sorting networks on contiguous groups of 8 or 16 inputs.

    Each comparator has two Boolean outputs AND and OR, realized by Toffoli
    into fresh targets (negative controls and an inverted target for OR).
    Retain one order statistic per group after the last comparator layer.
    """
    layer = 0
    span = 2
    while span <= size:
        step = span // 2
        while step:
            for a in range(len(bits)):
                b = a ^ step
                if a < b:
                    lo, hi = bits[a] & bits[b], bits[a] | bits[b]
                    ascending = not ((a % size) & span)
                    bits[a], bits[b] = (lo, hi) if ascending else (hi, lo)
            if span == size and step == 1:
                # Ascending, so position size/2 - 1 is one for a strict majority.
                return batch.layer("vote", bits[size // 2 - 1::size])
            bits = batch.layer(f"sort.{layer}", bits)
            layer += 1
            step //= 2
        span *= 2


def _metronome(protect, clock):
    """§5.1.5, Eq. (4). The vote at t uses t, t+16, ..., t+240."""
    injected = _inject(protect, "clock", (clock,))
    marks = []
    for batch in _batches(protect, "clock", len(clock) - LOOKAHEAD):
        votes = _windows(batch, injected, stride=N)
        marks.append(batch.unpack(_majorities(batch, votes, N)[0]))
    return "".join(marks)


def _decode(batch, windows):
    """§5.1.6. Four independent majority-logic checks per 16-bit wire word."""
    checks = []
    for start in range(0, len(windows), N):
        # v[m] is the parity on subset m of a four-bit message. For each
        # coordinate e, v[m] XOR v[m|e] gives a vote for that message bit.
        # Choose a different copy of full parity for the last two bits.
        v = [0] + windows[start:start+N]
        for e in (8, 4, 2, 1):
            if e == 2:
                v[15] = v[16]
            checks.extend(v[m] ^ v[m | e] for m in range(16) if not (m & e))
    return _majorities(batch, batch.layer("pairs", checks), 8)


def _encode(batch, messages):
    """§5.1.7. Two XOR layers compute the 15 parities and repeat full parity."""
    pairs = (3, 5, 6, 9, 10, 12)
    partial = []
    for first in range(0, N, K):
        # Messages arrive most significant bit first. Mask 1 selects the last.
        a, b, c, d = messages[first:first+K][::-1]
        partial.extend((a, b, c, d, a ^ b, a ^ c, b ^ c, a ^ d, b ^ d, c ^ d))
    partial = batch.layer("parity", partial)
    words = []
    for first in range(0, len(partial), 10):
        v = dict(zip((1, 2, 4, 8, *pairs), partial[first:first+10]))
        v[7], v[11] = v[3] ^ v[4], v[3] ^ v[8]
        v[13], v[14] = v[12] ^ v[1], v[12] ^ v[2]
        v[15] = v[3] ^ v[12]
        words.extend(v[i] for i in range(1, N))
        words.append(v[15])
    return batch.layer("encode", words)


def _reserialize(batch, columns, pulses, carry):
    """§5.1.3. Gate every window, delay column j by j, XOR overlapping outputs."""
    mark = batch.pack(pulses)
    enables = batch.layer("fanout", [mark] * len(columns))
    gated = batch.layer("mask", [x & m for x, m in zip(columns, enables)])
    outputs = []
    for i, bits in enumerate(gated):
        # On control, i%N is lane*K + bit. On readout it is the codeword
        # offset. The carry crosses a simulator batch boundary without reset.
        delayed = (bits << (i % N)) | carry[i]
        carry[i] = delayed >> batch.size
        outputs.append(delayed & ((1 << batch.size) - 1))
    outputs = batch.layer("delay", outputs)
    span = N
    while span > 1:
        span //= 2
        combined = [a ^ b for a, b in zip(outputs[::2], outputs[1::2])]
        outputs = batch.layer(f"xor.{span}" if span > 1 else "out", combined)
    return outputs


def _control_tile(protect, name, received, pulses):
    """Construction 5.3, Eqs. (5)–(6). Process four wires per command plane."""
    streams = _inject(protect, name, received)
    carry = [0] * (len(streams) * K)
    result = []
    for batch in _batches(protect, name, len(pulses)):
        data = _decode(batch, _windows(batch, streams))
        planes = _reserialize(batch, data, pulses, carry)
        for j in range(batch.size):
            result.append(sum(((x >> j) & 1) << k for k, x in enumerate(planes)))
    return tuple(result)


def encoded_control(
    opcodes: Iterable[int], protect: Protect, *, p: float = 0., seed: int | str = 0,
    flips: Iterable[tuple[int, int]] = (),
) -> Transmission:
    """Host encoding → noisy INJECT → protected majority and control circuits."""
    source = tuple(opcodes)
    symbols = _pad(source, 2)
    n = len(symbols)
    sent = _serialize(symbols, 2, _marks(n))
    frozen, errors = _interface((*sent, _marks(n + LOOKAHEAD)), p, seed, flips)
    pulses = _metronome(protect, frozen[-1])
    decoded = _control_tile(protect, "control", frozen[:-1], pulses)
    return Transmission(source, decoded[:len(source)], sent, frozen[:-1],
                        frozen[-1][:n], pulses, errors, frozen[-1][n:])


def _phase(protect, pulses, n):
    if pulses is None:
        return _metronome(protect, _marks(n + LOOKAHEAD))
    _check_bits(pulses, n)
    return pulses


def encoded_extra_control(
    bits: Iterable[int], protect: Protect, *, p: float = 0., seed: int | str = 0,
    flips: Iterable[tuple[int, int]] = (), pulses: str | None = None,
) -> Transmission:
    """One additional control plane for the optional T path."""
    source = tuple(bits)
    symbols = _pad(source, 1)
    reference = _marks(len(symbols))
    pulses = _phase(protect, pulses, len(symbols))
    sent = _serialize(symbols, 1, reference)
    frozen, errors = _interface(sent, p, seed, flips)
    decoded = _control_tile(protect, "extra", frozen, pulses)
    return Transmission(source, decoded[:len(source)], sent, frozen, reference, pulses, errors)


def encoded_readout(
    bits: Iterable[int], protect: Protect, *, p: float = 0., seed: int | str = 0,
    flips: Iterable[tuple[int, int]] = (), pulses: str | None = None,
) -> Transmission:
    """Construction 5.4. Protected linear encoder → noisy EJECT → host decoder."""
    source = tuple(bits)
    symbols = _pad(source, 1)
    reference = _marks(len(symbols))
    pulses = _phase(protect, pulses, len(symbols))
    data = ("".join(str(int(b)) for b in symbols),)
    carry = [0] * (LANES * N)
    parts = [[] for _ in range(LANES)]
    for batch in _batches(protect, "readout", len(symbols)):
        words = _encode(batch, _windows(batch, data))
        outputs = _reserialize(batch, words, pulses, carry)
        for chunks, bits_out in zip(parts, outputs):
            chunks.append(batch.unpack(bits_out))
    sent = tuple("".join(chunks) for chunks in parts)
    received, errors = _interface(sent, p, seed, flips)
    decoded = _deserialize(received, reference)
    return Transmission(source, decoded[:len(source)], sent, received, reference, pulses, errors)
