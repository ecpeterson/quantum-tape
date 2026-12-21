"""§§2.2.1 and 4.3. A finite concatenated [[7,1,3]] CSS block.

Leaf i is bit i. X and Z masks are separate planes. In each group of
seven, child j has the binary Hamming column j+1. The same classical
circuit corrects either plane. An optional fault hook addresses every
two-input XOR, AND and correction output. See docs/steane.md.
"""

from dataclasses import dataclass


_ROWS = (0b1010101, 0b1100110, 0b1111000)
_ENCODER = (
    ("H", 1), ("H", 3), ("H", 6),
    ("CX", 3, 2), ("CX", 6, 2),
    ("CX", 1, 4), ("CX", 6, 4),
    ("CX", 1, 5), ("CX", 3, 5),
    *(("CX", 0, j) for j in range(1, 7)),
    *(("CX", j, 0) for j in range(1, 7)),
)


def encoder():
    """Encode arbitrary input on leaf 0 and six |0⟩ ancillas, one level.

    H on columns 2, 4, 7 supplies independent uniform summation bits.
    The remaining non-input columns 3, 5, 6 are their pairwise XORs.
    The final fanout and parity set the logical coset and column 1.
    Both X₀ and Z₀ conjugate to all-ones logical representatives.
    """
    return _ENCODER


@dataclass(frozen=True)
class _Layer:
    level: int
    width: int  # leaves in a child
    groups: int
    starts: int  # one bit at the low end of every seven-child group
    rows: tuple[int, ...]  # Hamming rows expanded to whole children

    @classmethod
    def make(cls, level, n, mask):
        width = 7 ** (level - 1)
        stride = 7 * width
        starts = mask // ((1 << stride) - 1)
        child = (1 << width) - 1
        rows = tuple(sum(child << (j * width) for j in range(7) if row >> j & 1)
                     for row in _ROWS)
        return cls(level, width, n // stride, starts, rows)


# One fault location per output of a two-input classical gate. Complemented
# controls are negative literals on the ANDs. Fanout is ideal in this circuit.
_LOCATIONS = tuple((kind, index) for kind, count in
                   (("xor", 9), ("and", 14), ("flip", 7), ("parity", 6))
                   for index in range(count))
_CLEAN = (0,) * len(_LOCATIONS)
GATES_PER_NODE = len(_LOCATIONS)


def _noise(layer, fault):
    """Transpose individual gate flips into parallel masks at group starts."""
    if fault is None:
        return _CLEAN
    if isinstance(fault, int):
        if not fault:
            return _CLEAN
        masks = [0] * GATES_PER_NODE
        while fault:
            low = fault & -fault
            group, gate = divmod(low.bit_length() - 1, GATES_PER_NODE)
            masks[gate] |= 1 << (group * 7 * layer.width)
            fault ^= low
        return masks
    masks = [0] * len(_LOCATIONS)
    for group in range(layer.groups):
        position = 1 << (group * 7 * layer.width)
        for slot, (kind, index) in enumerate(_LOCATIONS):
            flip = fault(layer.level, group, kind, index)
            if flip not in (0, 1):
                raise ValueError("decoder fault must return a bit")
            if flip:
                masks[slot] |= position
    return masks


def _logic(lanes, starts, noise):
    """Seven Boolean inputs, bit-sliced over groups or independent slots."""
    a, b, c, d, e, f, g = lanes
    # Three serial XOR gates per Hamming check. An output flip anywhere
    # along a chain propagates unchanged to its end.
    x = a ^ c ^ e ^ g ^ noise() ^ noise() ^ noise()
    y = b ^ c ^ f ^ g ^ noise() ^ noise() ^ noise()
    z = d ^ e ^ f ^ g ^ noise() ^ noise() ^ noise()
    nx, ny, nz = starts ^ x, starts ^ y, starts ^ z
    columns = ((x, ny, nz), (nx, y, nz), (x, y, nz), (nx, ny, z),
               (x, ny, z), (nx, y, z), (x, y, z))
    changes = []
    parity = a ^ b ^ c ^ d ^ e ^ f ^ g
    for lo, mid, hi in columns:
        first = (lo & mid) ^ noise()
        changes.append((first & hi) ^ noise())
    for j in range(7):
        changes[j] ^= noise()  # noisy XOR into this child
        parity ^= changes[j]
    for _ in range(6):
        parity ^= noise()
    return (x, y, z), changes, parity


def _circuit(plane, width, starts, noise):
    """Run all groups of one level in parallel, one bit per group per wire."""
    lanes = ((plane >> (j * width)) & starts for j in range(7))
    (x, y, z), changes, parity = _logic(lanes, starts, iter(noise).__next__)
    correction = sum(change << (j * width) for j, change in enumerate(changes))
    syndrome = x | (y << 1) | (z << 2)
    return syndrome, correction, parity


# Frequent one-level operations use precisely the same circuit.
_LOOKUP = tuple(_circuit(word, 1, 1, _CLEAN) for word in range(128))


class ActiveChecks(list):
    """Trace only nonzero syndromes and corrections in a large replay."""


def _record(trace, layer, bits, syndrome, correction, parity):
    w = layer.width
    sparse = isinstance(trace, ActiveChecks)
    if sparse and not (syndrome or correction):
        return
    for group in range(layer.groups):
        start = group * 7 * w
        if sparse and not ((syndrome | correction) >> start) & ((1 << (7*w)) - 1):
            continue
        raw = sum(((bits >> (start + j*w)) & 1) << j for j in range(7))
        delta = sum(((correction >> (start + j*w)) & 1) << j for j in range(7))
        trace.append(dict(level=layer.level, group=group, input=raw,
                          syndrome=(syndrome >> start) & 7, correction=delta,
                          corrected=raw ^ delta, bit=(parity >> start) & 1))


class Steane:
    """One concatenated Steane block. Level zero is one bare physical qubit."""

    def __init__(self, levels: int):
        if type(levels) is not int or levels < 0:
            raise ValueError("levels must be a nonnegative integer")
        self.levels = levels
        self.n = 7 ** levels
        self.mask = (1 << self.n) - 1
        self._layers = tuple(_Layer.make(k, self.n, self.mask) for k in range(1, levels + 1))

    def _check(self, bits):
        if not isinstance(bits, int) or not 0 <= bits <= self.mask:
            raise ValueError(f"expected a mask on {self.n} leaves")

    def word(self, bit, rng) -> int:
        """Uniform computational-basis sample from logical |bit⟩.

        Each of the three independent generators at each node acts as
        logical X on selected children. Their physical images are all-ones
        blocks. One random draw per level suffices for all parallel groups.
        """
        if bit not in (0, 1):
            raise ValueError("expected logical bit 0 or 1")
        bits = self.mask if bit else 0
        for layer in self._layers:
            random_bits = rng.getrandbits(self.n - 7 * layer.width + 3)
            for k, row in enumerate(layer.rows):
                # Distinct translated rows occupy disjoint groups. Integer
                # multiplication therefore implements carry-free replication.
                bits ^= ((random_bits >> k) & layer.starts) * row
        return bits

    def encode_fault(self, x: int, z: int) -> tuple[int, int]:
        """Propagate input Pauli planes through the ideal encoder, up to phase.

        Recursively encode outer to inner, placing each child input on its
        first leaf. Faults during the gates themselves require encoder().
        """
        self._check(x)
        self._check(z)
        for layer in reversed(self._layers):
            for gate in _ENCODER:
                i = gate[1] * layer.width
                if gate[0] == "H":
                    changed = (x ^ z) & (layer.starts << i)
                    x ^= changed
                    z ^= changed
                else:
                    j = gate[2] * layer.width
                    x ^= ((x >> i) & layer.starts) << j
                    z ^= ((z >> j) & layer.starts) << i
        return x, z

    def _run(self, bits, fault, trace):
        self._check(bits)
        if self.levels == 1 and fault is None and trace is None:
            _, correction, parity = _LOOKUP[bits]
            return correction, parity
        total = 0
        for layer in self._layers:
            if isinstance(fault, int):
                if fault < 0:
                    raise ValueError("invalid negative decoder fault mask")
                size = layer.groups * GATES_PER_NODE
                local = fault & ((1 << size) - 1)
                fault >>= size
            else:
                local = fault
            syndrome, delta, parity = _circuit(bits, layer.width, layer.starts,
                                               _noise(layer, local))
            if trace is not None:
                _record(trace, layer, bits, syndrome, delta, parity)
            # Expand each logical correction to all leaves of the child.
            # Different levels compose by XOR, including cancellations.
            total ^= delta * ((1 << layer.width) - 1)
            bits = parity
        if isinstance(fault, int) and fault:
            raise ValueError("decoder fault index out of range")
        return total, bits

    def decode(self, bits: int, *, fault=None, trace=None) -> int:
        """Destructively read a measured block, returning the corrected parity.

        fault(level, group, gate, index) returns an output flip (0 or 1).
        Alternatively use a gate mask ordered by level, group, gate (LSB first).
        trace may be a list to receive one dictionary per decoded group.
        """
        return self._run(bits, fault, trace)[1]

    def decode_many(self, planes: list[int], width: int, noise=None) -> int:
        """Decode width independent words packed across self.n leaf planes.

        Bit j of planes[i] is physical leaf i of word j. If supplied, noise()
        returns a width-bit flip mask for each of the 36 gates per group,
        ordered as in decode(). Each output bit is one decoded logical bit.
        """
        if type(width) is not int or width < 0:
            raise ValueError("width must be a nonnegative integer")
        if len(planes) != self.n or any(
            not isinstance(p, int) or p < 0 or p.bit_length() > width for p in planes
        ):
            raise ValueError(f"expected {self.n} planes of width {width}")
        mask = (1 << width) - 1

        def checked_noise():
            flips = noise()
            if not isinstance(flips, int) or not 0 <= flips <= mask:
                raise ValueError(f"expected a {width}-bit decoder noise mask")
            return flips

        for _ in self._layers:
            outputs = []
            for start in range(0, len(planes), 7):
                lanes = planes[start:start+7]
                if noise is None:
                    # A perfect selector flips exactly one child iff the
                    # syndrome is nonzero. Only parity survives readout.
                    a, b, c, d, e, f, g = lanes
                    hit = (a ^ c ^ e ^ g) | (b ^ c ^ f ^ g) | (d ^ e ^ f ^ g)
                    outputs.append(a ^ b ^ c ^ d ^ e ^ f ^ g ^ hit)
                else:
                    outputs.append(_logic(lanes, mask, checked_noise)[2])
            planes = outputs
        return planes[0]

    def recover(self, bits: int, *, fault=None, trace=None) -> int:
        """Return the correction MASK for one measured X or Z syndrome plane.

        A valid encoded word of either logical value contributes zero syndrome.
        Each node chooses the minimum-weight Hamming correction on its seven
        children. Logical corrections use the all-ones representative.
        """
        return self._run(bits, fault, trace)[0]
