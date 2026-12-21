"""§§4.2, 4.4. The live quantum SWAPs of a one-dimensional gadget.

Use the same stations as web/compiled.js. A sample addresses a travelling
state by its *home* wire. The route at any instant is a permutation, so
sampling these wires uniformly samples the live physical outputs uniformly,
including the crossed links. Every link has two SWAPs per travelling state.

On a particular home wire, a Pauli on a SWAP output is equivalent to the
same Pauli just after the previous gate. For waits before the first move,
use that move's output instead. In either direction there is no intervening
interaction on the wire. This projection lets the fast simulator retain
its Clifford contraction, including the suffix of a partly completed
encoder. Keep the original station and phase for replay.
"""

from bisect import bisect_right
from functools import lru_cache

from .s4_3_steane import encoder


_PITCH = 5  # data, flag, ancilla/readout, scratch, repair
_D, _A = 0, 2


def _walk(a, b):
    """Stations for walking one operand out, interacting and returning."""
    return 2 * (abs(a-b) - 1) + 1


def _spread(length, broadcast):
    # §§2.5, 6.1. A single broadcast along a fixed classical wire
    # replaces the chain of neighbor copies. A length-one wire is local.
    if broadcast:
        return int(length > 1)
    return (length - 1) * _walk(0, _PITCH)


@lru_cache(maxsize=5)
def _encoding(levels):
    """Ready station and the output index of each gate on each leaf.

    Share one table between all preparations. It has n initializations
    plus one entry per output of each of (n-1)/6 seven-qubit encoders.
    """
    n = 7**levels
    gates = encoder()
    per_node = sum(len(gate)-1 for gate in gates)
    outputs = [[(0, leaf)] for leaf in range(n)]
    x, first = 1, n
    for k in reversed(range(levels)):
        stride = 7**k
        count = n // (7*stride)
        offset = first
        for _, *args in gates:
            depth = 1 if len(args) == 1 else _walk(*(_PITCH*stride*i for i in args))
            gate = x + depth//2
            for j, i in enumerate(args):
                for group in range(count):
                    leaf = (group*7 + i) * stride
                    outputs[leaf].append((gate, offset + j + group*per_node))
            offset += len(args)
            x += depth
        first += count*per_node
    return x, outputs


@lru_cache(maxsize=30)
def _decode(levels, word, repair, broadcast):
    """Classical gate batches still take a station, even with fast wires."""
    def classical(a, b):
        return 1 if broadcast else _walk(a, b)

    depth = int(repair)  # Clear
    for k in range(levels):
        step = _PITCH * 7**k

        def a(i):
            return word + step*i

        def s(i):
            return 3 + step*i

        # The three Hamming checks, then the selector and correction
        # logic. A repair saves the old bit to compute a correction pulse.
        for j, row in enumerate(((0, 2, 4, 6), (1, 2, 5, 6), (3, 4, 5, 6))):
            depth += sum(classical(a(i), s(3*j)) for i in row)
        for i in range(7):
            depth += classical(s(0), s(1)) + classical(s(3), s(1)) + classical(s(6), s(1))
            depth += classical(s(1), a(i))
            if repair:
                depth += 2*classical(a(i), s(2)) + classical(s(2), 1+i*step)
        depth += sum(classical(a(i), a(0)) for i in range(1, 7))
        if repair:
            depth += _spread(7**k, broadcast) + classical(1, 4)
    return depth


_REGISTERS = {
    "mem": ("mem",), "prepare": ("mem",), "mr": ("mem", "meter"),
    "H": ("H",), "T": ("T",), "CS": ("CS.a", "CS.b"),
    "edge.a": ("edge", "CS.b"), "edge.b": ("CS.a", "edge"),
}
for _side in ("enter.", "exit."):
    _REGISTERS[_side + "H"] = ("mem", "H")
    _REGISTERS[_side + "T"] = ("mem", "T")
    _REGISTERS[_side + "CS"] = ("CS.a", "mem", "CS.b")


class Timeline:
    """Compact register lifetimes and quantum operations in a compiled visit."""

    def _start(self, levels, blocks, broadcast):
        self.blocks = blocks
        self.levels = levels
        self.broadcast = broadcast
        self.n = 7**levels
        self.width = 0
        self._gates = {}
        self._shuffle = self.n * _PITCH - 1

    def __init__(self, levels, kind, broadcast=False):
        paths = _REGISTERS[kind]
        self._start(levels, len(paths), broadcast)
        temporary = {"edge", "meter"}
        drop = []
        for b, path in enumerate(paths):
            if path in temporary or (kind.startswith("exit.") and path != "mem"):
                drop.append(b)
            if (path in temporary or kind == "prepare" or
                    (kind.startswith("enter.") and path != "mem")):
                self._prepare(b, _D, "prepare")
            else:
                # The incoming block can wait while a companion is prepared.
                # Until the first move there is no gate on this block.
                self._mark(b, _D, "move1", 0)

        self.incoming = self.width
        for b, path in enumerate(paths):
            if path not in temporary:
                self._mark(b, _D, "move2", self.incoming)
        self.width += 1

        if kind == "mr" or kind.startswith(("enter.", "exit.")):
            mem = paths.index("mem")
            for b, path in enumerate(paths):
                if b != mem:
                    site = "mr" if kind == "mr" else kind.split(".")[0] + "." + path
                    self.width += 1 + _spread(self.n, broadcast) + self._shuffle
                    for suffix in (".1", ".2", ""):
                        self._couple(mem, b, site + suffix)
                    self.width += self._shuffle
        if kind == "CS" or "edge" in paths:
            self._inject(0, "t.")
            self._inject(1, "t.")
            for site in ("cx1", "cx2"):
                self.width += self._shuffle
                self._couple(0, 1, site)
                self.width += self._shuffle
                if site == "cx1":
                    self._inject(1, "tdg.")
        elif kind == "H":
            self._mark(0, _D, "gate", self.width)
            self.width += 1
        elif kind == "T":
            self._inject(0, "")
        elif kind == "mr":
            self._mark(1, _D, None, self.width)  # destructive meter
            self.width += 1 + _decode(levels, _D, False, broadcast)

        for b in drop:
            if paths[b] != "meter":
                self._mark(b, _D, None, self.width)
            self.width += 1
        self._finish(drop)

    def _finish(self, skip=()):
        """Append normal recovery except on consumed or immediately used blocks."""
        if self.levels:
            for b in range(self.blocks):
                if b not in skip:
                    for prefix in ("x.", "z."):
                        self._extract(b, prefix, True)
                        depth = 1 if self.broadcast else _walk(4, _D)
                        self._mark(b, _D, prefix + "correct", self.width + depth//2)
                        self.width += depth
        self._lifetimes()
        self.width += 1  # Out has no outgoing link.

    def _mark(self, block, rail, site, x):
        self._gates.setdefault((block, rail), []).append((x, site))

    def _prepare(self, b, rail, site):
        self._mark(b, rail, site + ".encode", self.width)
        self.width += _encoding(self.levels)[0]
        self._mark(b, rail, site, self.width)
        self.width += 1

    def _couple(self, a, b, site):
        self._mark(a, _D, site, self.width)
        self._mark(b, _D, site, self.width)
        self.width += 1

    def _extract(self, b, prefix, repair):
        self._prepare(b, _A, prefix + ("prepare" if repair else "magic"))
        depth = _walk(_D, _A)
        gate = self.width + depth//2
        self._mark(b, _D, prefix + ("extract" if repair else "couple"), gate)
        self._mark(b, _A, prefix + "ancilla", gate)
        self.width += depth
        self._mark(b, _A, None, self.width)
        self.width += 1 + _decode(self.levels, _A, repair, self.broadcast)

    def _inject(self, b, prefix):
        self._extract(b, prefix, False)
        self.width += _walk(_A, 1) + _spread(self.n, self.broadcast)
        self._mark(b, _D, prefix + "gate", self.width)
        self.width += 1

    def _lifetimes(self):
        """Number only occupied quantum outputs, skipping whole rectangles."""
        self._spans = []
        self.opportunities = 0
        for (block, rail), gates in self._gates.items():
            start = None
            for x, site in [*gates, (self.width, None)]:
                if site is None and start is not None:
                    self._spans.append((self.opportunities, start, block, rail))
                    self.opportunities += (x-start) * 2*self.n
                    start = None
                elif site is not None and start is None:
                    start = x

    def locate(self, i):
        """Map one Bernoulli-trial index to (column, phase, block, leaf, rail)."""
        if not 0 <= i < self.opportunities:
            raise IndexError(i)
        for first, start, block, rail in reversed(self._spans):
            if i >= first:
                phase, leaf = divmod(i-first, self.n)
                return start + phase//2, 1 + phase%2, block, leaf, rail

    def project(self, x, phase, block, leaf, rail):
        """Fast simulator (site, output) at a SWAP, or None off quantum wires."""
        if not (0 <= x < self.width-1 and phase in (1, 2) and 0 <= leaf < self.n):
            return None
        for start, site in reversed(self._gates.get((block, rail), ())):
            if start > x:
                continue
            if site is None:
                return None
            if site.endswith(".encode"):
                outputs = _encoding(self.levels)[1][leaf]
                j = bisect_right(outputs, x-start, key=lambda output: output[0]) - 1
                return site, outputs[j][1]
            if site == "move2" and x == self.incoming and phase == 1:
                return "move1", leaf
            return site, leaf
        return None


@lru_cache(maxsize=10*len(_REGISTERS))
def timeline(levels, kind, broadcast=False):
    """Shared timing for each geometry, independent of payload and controls."""
    return Timeline(levels, kind, broadcast)
