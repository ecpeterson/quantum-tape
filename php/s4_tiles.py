"""§§4.2–4.5. A physical, depth-three clock for a periodic ribbon of qubits.

Unlike the logical processor, this module can execute *every* SWAP, even
those involving garbage qubits. See also the comoving execution of Fig. 9.
"""
from dataclasses import dataclass
from functools import cached_property
from .circuit import Gate
from .state import State


def apply(state: State, g: Gate):
    """Elementary 1D operations. PREP removes entropy into a fresh ancilla."""
    a, b = g.a, g.b
    if g.op == "PREP":
        state.reset(a, 0)
    elif g.op == "CX":
        state.h(b)
        state.cz(a, b)
        state.h(b)
    elif g.op == "XCHG":
        state.swap(a, b)
    else:
        getattr(state, g.op.lower())(*g.targets)


def embed(g: Gate):
    """Move a remote partner along a line and back (see also Prop. 4.1)."""
    a, b = g.a, g.b
    if b is None or abs(b-a) <= 1:
        yield g
        return
    step = 1 if b > a else -1
    path = [Gate("XCHG", i, i-step) for i in range(b, a+step, -step)]
    yield from path
    yield Gate(g.op, a, a+step)
    yield from reversed(path)


@dataclass(frozen=True)
class Tile:
    """Tail-biting version of Construction 4.3 on a 2D × W grid.

    layers[i] is the 1D layer at station i. XCHGs are realized by crossed
    transport into that station. Site (row, lane) has index row * width + lane.
    """
    width: int
    layers: tuple[tuple[Gate, ...], ...]

    def __post_init__(self):
        if not self.layers or self.width < 1:
            raise ValueError("a tile requires at least one station and one lane")
        for layer in self.layers:
            occupied = set()
            for g in layer:
                if g.op not in ("H", "T", "X", "Z", "PREP", "CX", "CS", "CZ", "SWAP", "XCHG"):
                    raise ValueError(f"unsupported gate {g}")
                if (g.b is not None) != (g.op in ("CX", "CS", "CZ", "SWAP", "XCHG")):
                    raise ValueError(f"wrong arity {g}")
                if g.b is not None and abs(g.a - g.b) != 1:
                    raise ValueError("tile gates must be nearest-neighbor")
                for i in g.targets:
                    if i in occupied or not 0 <= i < self.width:
                        raise ValueError("lane conflict or out of bounds")
                    occupied.add(i)

    @property
    def sites(self):
        return 2 * self.width * len(self.layers)

    @classmethod
    def from_circuit(cls, width, gates):
        """Serialize, route and pack consecutive disjoint gates. Pad with Id."""
        layers = [[]]
        busy = set()
        for gate in gates:
            for g in embed(gate):
                if busy.intersection(g.targets):
                    layers.append([])
                    busy.clear()
                layers[-1].append(g)
                busy.update(g.targets)
        # A physical slot at station zero has already crossed its incoming
        # SWAP layer. Make that crossing straight at the lap boundary.
        if any(g.op == "XCHG" for g in layers[0]):
            layers.insert(0, [])
        layers.append([])
        return cls(width, tuple(map(tuple, layers)))

    def clock(self):
        """Fig. 7, layers 0, 1, 2. The gate layout is independent of time."""
        return self._period

    @cached_property
    def _period(self):
        operate, forward, cross = [], [], []
        for i, layer in enumerate(self.layers):
            even = 2 * self.width * i
            odd = even + self.width
            prev = (even - self.width) % self.sites
            permutation = list(range(self.width))
            for g in layer:
                if g.op == "XCHG":
                    permutation[g.a], permutation[g.b] = g.b, g.a
                else:
                    operate.append(Gate(g.op, *(even + q for q in g.targets)))
            for j, k in enumerate(permutation):
                forward.append(Gate("SWAP", even+j, odd+j))
                cross.append(Gate("SWAP", prev+j, even+k))
        return tuple(map(tuple, (operate, forward, cross)))

    def tick(self, state, *, faults=(), after_gates=None):
        """Execute one period, leaving any external reference qubits untouched.

        faults contains (layer, physical site, 'X'/'Z'/'Y') after-layer errors.
        after_gates observes the even sites just before transport.
        """
        if state.n < self.sites:
            raise ValueError("state does not fit the tile")
        faults = tuple(faults)
        for layer, site, pauli in faults:
            if layer not in range(3) or not 0 <= site < self.sites or pauli not in ("X", "Y", "Z"):
                raise ValueError("invalid fault location or Pauli")
        for i, layer in enumerate(self.clock()):
            for g in layer:
                apply(state, g)
            for phase, site, pauli in faults:
                if phase == i:
                    if pauli in ("X", "Y"):
                        state.x(site)
                    if pauli in ("Y", "Z"):
                        state.z(site)
            if i == 0 and after_gates:
                after_gates(state)

    def follow(self, state, *, observe=None):
        """Fig. 9. Evolve only one slot, starting just before entry to station 0.

        The crossed SWAPs perform the incoming XCHGs, including any at station
        zero. All other transport cancels in this frame (Proposition 4.4).
        The state may contain spectator qubits, e.g. an entangled reference.
        """
        if state.n < self.width:
            raise ValueError("slot too narrow")
        for i, layer in enumerate(self.layers):
            for g in layer:
                apply(state, g)
            if observe:
                observe(i, layer, state)


def memory_capacity(width, depth, side):
    """Theorem 4.5, W = d floor(4wL²/d), for the paper's allowed dimensions."""
    if not side >= 4 * depth or not depth >= width >= 1:
        raise ValueError("require L ≥ 4d and d ≥ w ≥ 1")
    return depth * (4 * width * side ** 2 // depth)
