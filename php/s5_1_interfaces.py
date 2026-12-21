"""§§2.3, 5.1, 5.3. Program, metronome and readout on the 13 external wires.

Time runs left to right in each string. We use source ticks throughout,
subtracting the common pipeline latency. See docs/interfaces.md for the
finite code, boundary conditions, and noise model.
"""

from dataclasses import dataclass
from functools import lru_cache
from random import Random
from typing import Iterable


# Ingredient 5.1. One concrete binary linear [16,4,8] code. Send the parity
# of the message on each nonempty subset of its bits, then repeat full parity.
K = 4
N = 16
LANES = N // K
LOOKAHEAD = N * (N - 1)
_WORDS = tuple(
    "".join(str((data & mask).bit_count() % 2) for mask in (*range(1, 16), 15))
    for data in range(1 << K)
)


def _check_bits(bits: str, width: int) -> None:
    if len(bits) != width or set(bits) - {"0", "1"}:
        raise ValueError(f"expected {width} binary digits")


def encode(message: str) -> str:
    """E_prog maps four consecutive control bits on one lane to 16 wire bits."""
    _check_bits(message, K)
    return _WORDS[int(message, 2)]


@lru_cache(maxsize=1 << N)
def decode(word: str) -> str:
    """D_prog, nearest word in Hamming distance. Ties go to the lowest message."""
    _check_bits(word, N)
    received = int(word, 2)
    data = min(range(1 << K), key=lambda i: (received ^ int(_WORDS[i], 2)).bit_count())
    return format(data, "04b")


def _marks(length: int) -> str:
    """Eq. (3). Only the sender and the external readout decoder know the phase."""
    return ("1" + "0" * (N - 1)) * (length // N)


def _pad(symbols: tuple[int, ...], width: int) -> tuple[int, ...]:
    if any(not isinstance(x, int) or not 0 <= x < 1 << width for x in symbols):
        raise ValueError(f"expected unsigned {width}-bit symbols")
    return symbols + (0,) * (-len(symbols) % N)


# §§5.1.1–3. Evaluate the relative advances directly by indexing a sliding
# window. All n outputs of a window with m=0 vanish by Eq. (5), so skip it.
# For spurious marks, keep the CNOT (XOR) combination of overlapping outputs.
def _windows(pulses: str):
    for t, mark in enumerate(pulses):
        if mark == "1":
            yield t


def _serialize(symbols: tuple[int, ...], width: int, pulses: str) -> tuple[str, ...]:
    """Split each bit plane into four K-tick messages on four parallel wires."""
    n = len(symbols)
    padded = symbols + (0,) * (N - 1)
    wires = [bytearray(b"0" * (n + N - 1)) for _ in range(width * LANES)]
    for t in _windows(pulses):
        for wire, output in enumerate(wires):
            plane, lane = divmod(wire, LANES)
            start = t + lane * K
            message = "".join(str((x >> plane) & 1) for x in padded[start:start + K])
            for j, bit in enumerate(encode(message)):
                output[t + j] ^= int(bit)
    return tuple(output[:n].decode() for output in wires)


def _deserialize(wires: tuple[str, ...], pulses: str) -> tuple[int, ...]:
    """Eqs. (5)–(6). Gate decoders, stagger their outputs by lane*K, then XOR."""
    n = len(pulses)
    result = bytearray(n + N - 1)
    for t in _windows(pulses):
        for wire, stream in enumerate(wires):
            plane, lane = divmod(wire, LANES)
            word = stream[t:t + N].ljust(N, "0")
            for j, bit in enumerate(decode(word)):
                result[t + lane * K + j] ^= int(bit) << plane
    return tuple(result[:n])


def _interface(
    sent: tuple[str, ...], p: float, seed: int | str, flips: Iterable[tuple[int, int]]
) -> tuple[tuple[str, ...], int]:
    """§5.1.4. Freeze independent flips at INJECT or EJECT, then apply test faults."""
    if not 0 <= p <= 1:
        raise ValueError("interface flip probability must be between 0 and 1")
    flips = tuple(flips)
    if not p and not flips:
        return sent, 0
    rng = Random(seed)
    received = [bytearray(w, "ascii") for w in sent]
    if p:
        for wire in received:
            for t in range(len(wire)):
                if rng.random() < p:
                    wire[t] ^= 1
    for i, t in flips:
        if not 0 <= i < len(sent) or not 0 <= t < len(sent[i]):
            raise ValueError(f"wire or tick outside transmission: ({i}, {t})")
        received[i][t] ^= 1
    frozen = tuple(w.decode() for w in received)
    errors = sum(x != y for a, b in zip(sent, frozen) for x, y in zip(a, b))
    return frozen, errors


def metronome(clock: str) -> str:
    """§5.1.5, Eq. (4). Vote on N equal-phase samples, an exact tie yields zero."""
    if len(clock) < LOOKAHEAD or set(clock) - {"0", "1"}:
        raise ValueError(f"metronome needs {LOOKAHEAD} extra binary samples")
    return "".join(
        "1" if clock[t:t + N * N:N].count("1") > N // 2 else "0"
        for t in range(len(clock) - LOOKAHEAD)
    )


@dataclass(frozen=True)
class Transmission:
    """One batch before and after the interface and code, in source-tick order."""

    expected: tuple[int, ...]
    decoded: tuple[int, ...]
    sent: tuple[str, ...]
    received: tuple[str, ...]
    clock: str  # received metronome for control(), otherwise host reference
    pulses: str  # recovered marks used inside the device
    errors: int  # physical bit discrepancies including any metronome tail
    tail: str = ""

    @property
    def mismatches(self) -> tuple[int, ...]:
        return tuple(i for i, (a, b) in enumerate(zip(self.expected, self.decoded)) if a != b)

    @property
    def framing_errors(self) -> tuple[int, ...]:
        return tuple(t for t, m in enumerate(self.pulses) if (m == "1") != (t % N == 0))

    def frame(self, index: int) -> dict:
        """Return a JSON-friendly frame for inspection, indexed from zero."""
        start = index * N
        if not 0 <= start < len(self.pulses):
            raise IndexError("frame outside transmission")
        span = slice(start, start + N)
        return {
            "index": index,
            "expected": self.expected[span],
            "decoded": self.decoded[span],
            "sent": tuple(w[span] for w in self.sent),
            "received": tuple(w[span] for w in self.received),
            "clock": self.clock[span],
            "pulses": self.pulses[span],
        }


def control(
    opcodes: Iterable[int], *, p: float = 0.0, seed: int | str = 0,
    flips: Iterable[tuple[int, int]] = (),
) -> Transmission:
    """§5.1.6. Transmit Eq. (24) symbols, wires 0–3 low, 4–7 high, 8 metronome."""
    source = tuple(opcodes)
    symbols = _pad(source, 2)
    n = len(symbols)
    sent = _serialize(symbols, 2, _marks(n))
    clock = _marks(n + LOOKAHEAD)
    frozen, errors = _interface((*sent, clock), p, seed, flips)
    pulses = metronome(frozen[-1])
    decoded = _deserialize(frozen[:-1], pulses)
    return Transmission(source, decoded[:len(source)], sent, frozen[:-1],
                        frozen[-1][:n], pulses, errors, frozen[-1][n:])


def _four_wires(
    bits: Iterable[int], p: float, seed: int | str, flips: Iterable[tuple[int, int]],
    pulses: str | None, *, inbound: bool,
) -> Transmission:
    """One bit per tick. The chip uses the recovered phase in both directions."""
    source = tuple(bits)
    symbols = _pad(source, 1)
    reference = _marks(len(symbols))
    if pulses is None:
        pulses = reference
    _check_bits(pulses, len(symbols))
    sent = _serialize(symbols, 1, reference if inbound else pulses)
    received, errors = _interface(sent, p, seed, flips)
    decoded = _deserialize(received, pulses if inbound else reference)
    return Transmission(source, decoded[:len(source)], sent, received, reference, pulses, errors)


def extra_control(
    bits: Iterable[int], *, p: float = 0.0, seed: int | str = 0,
    flips: Iterable[tuple[int, int]] = (), pulses: str | None = None,
) -> Transmission:
    """Optional T extension. One more §5.1.6 tile sharing control().pulses."""
    return _four_wires(bits, p, seed, flips, pulses, inbound=True)


def readout(
    bits: Iterable[int], *, p: float = 0.0, seed: int | str = 0,
    flips: Iterable[tuple[int, int]] = (), pulses: str | None = None,
) -> Transmission:
    """§5.1.7. Encode Z outcomes using device pulses. The host knows the schedule."""
    return _four_wires(bits, p, seed, flips, pulses, inbound=False)
