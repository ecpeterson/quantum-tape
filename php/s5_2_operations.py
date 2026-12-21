"""§§2.1.2, 4.2 and 5.2. From arbitrary connectivity to Fig. 12 operations."""

from dataclasses import dataclass, field
from functools import cached_property
from .circuit import Circuit, Gate

# The three native operations of Eq. (24). Code 4 is an opt-in §2.1.1 tile.
IDLE, H, MR, CS, T = range(5)
NAMES = ("I", "H", "MR", "CS", "T")
MIN_WIDTH = 16  # space for the fixed stations assumed in s5_3_processor


@dataclass(frozen=True)
class Program:
    width: int
    ticks: int
    # Time address -> nonidle opcode. The initial MR lap is implicit.
    pulses: dict[int, int]
    # Source-level labels and readout addresses are debugger/host information.
    # They are never inputs to the chip.
    labels: dict[int, str]
    reads: tuple[int, ...]
    extension: bool
    # Direct pulse → source gate. Distinct occurrences of identical source
    # instructions must remain distinguishable in the circuit viewer.
    source_indices: dict[int, int] = field(default_factory=dict)
    # First issue tick and the two tape positions of each routing SWAP.
    # A SWAP requested by the user has a source index and is excluded.
    routes: tuple[tuple[int, int, int], ...] = ()

    @property
    def layers(self):
        return self.ticks // self.width

    def issues(self):
        for i in range(self.width):
            yield i, MR
        yield from self.pulses.items()

    @cached_property
    def codes(self) -> bytes:
        """Expand only for the actual wire experiment or an explicit request."""
        wire = bytearray(self.ticks)
        for t, op in self.issues():
            wire[t] = op
        return bytes(wire)


def primitive(g: Gate):
    """Lower one *adjacent* operation using CS² = CZ, CX = H CZ H."""
    a, b = g.a, g.b
    if g.op in ("M", "RESET", "H", "T"):
        yield g
    elif g.op == "CS":
        yield Gate("CS", min(a, b), max(a, b))
    elif g.op == "CZ":
        yield from primitive(Gate("CS", a, b))
        yield from primitive(Gate("CS", a, b))
    elif g.op == "CX":
        yield Gate("H", b)
        yield from primitive(Gate("CZ", a, b))
        yield Gate("H", b)
    elif g.op == "SWAP":
        for first, second in ((a, b), (b, a), (a, b)):
            yield from primitive(Gate("CX", first, second))
    else:
        raise ValueError(g)


def _pairs(gate: Gate, ancilla: int):
    """Use a clean |1⟩ partner for S as in §5.2. It is restored after use."""
    if gate.op not in ("S", "X", "Z"):
        yield gate
        return
    if gate.op == "X":
        yield Gate("H", gate.a)
    yield Gate("CS" if gate.op == "S" else "CZ", gate.a, ancilla)
    if gate.op == "X":
        yield Gate("H", gate.a)


def _matchings(circuit):
    """Greedy disjoint layers, preserving source order even for readout."""
    used, layer = set(), []
    for index, gate in enumerate(circuit.gates):
        for g in _pairs(gate, circuit.n):
            if used.intersection(g.targets):
                yield layer
                used, layer = set(), []
            used.update(g.targets)
            layer.append((index, g))
    if layer:
        yield layer


def sort_network(rank: list[int], *, max_swaps=None) -> list[list[Gate]]:
    """Prop. 4.1. Odd-even transposition, rank[i] is the destination of i."""
    n = len(rank)
    order = list(range(n))
    if sorted(rank) != order:
        raise ValueError("rank must be a permutation")
    current = rank.copy()
    swaps = []
    count = 0
    for parity in range(n):
        matching = []
        for i in range(parity % 2, n - 1, 2):
            if current[i] > current[i + 1]:
                current[i], current[i + 1] = current[i + 1], current[i]
                matching.append(Gate("SWAP", i, i + 1))
                count += 1
                if max_swaps is not None and count > max_swaps:
                    raise ValueError("routing exceeds the operation budget, increase --max-ops")
        if matching:
            swaps.append(matching)
        if current == order:
            break
    assert current == order
    return swaps


def _brickwork(layer, n, max_swaps):
    """Sort into adjacent pairs, remember how to get home again."""
    if all(g.b is None or abs(g.a - g.b) == 1 for _, g in layer):
        return [], layer
    partner = {q: g.a + g.b - q for _, g in layer if g.b is not None for q in g.targets}
    order = sorted(range(n), key=lambda q: min(q, partner.get(q, q)))
    rank = {q: i for i, q in enumerate(order)}
    network = sort_network([rank[i] for i in range(n)], max_swaps=max_swaps)
    swaps = [[(None, g) for g in matching] for matching in network]
    return swaps, [(index, Gate(g.op, rank[g.a], rank.get(g.b))) for index, g in layer]


def compile_circuit(circuit: Circuit, width=None, *, max_ticks=None, max_ops=None) -> Program:
    """Eq. (24): every layer occupies W symbols. One full reset lap first."""
    ancilla = any(g.op in ("X", "Z", "S") for g in circuit.gates)
    n = circuit.n + ancilla
    w = max(MIN_WIDTH, n) if width is None else width
    if w < max(MIN_WIDTH, n):
        raise ValueError(f"need at least {max(MIN_WIDTH, n)} stations")
    if max_ticks is not None and w > max_ticks:
        raise ValueError(f"trace exceeds {max_ticks} ticks")
    ticks = w
    pulses, labels, reads, sources = {}, {}, {}, {}
    routes = []

    def append_layer(layer):
        # Gates on different pairs can have different decompositions.
        nonlocal ticks
        start = ticks
        for index, local in layer:
            for depth, g in enumerate(primitive(local)):
                t = start + depth * w + g.a
                if t >= ticks:
                    ticks += w
                    if max_ticks is not None and ticks > max_ticks:
                        raise ValueError(f"wire trace exceeds {max_ticks} ticks, increase --max-ticks")
                if max_ops is not None and len(pulses) >= max_ops:
                    raise ValueError(f"program exceeds {max_ops} operations, increase --max-ops")
                pulses[t] = {"H": H, "CS": CS, "T": T, "M": MR, "RESET": MR}[g.op]
                if index is None:
                    if depth == 0:
                        routes.append((t, local.a, local.b))
                    labels[t] = f"Route · {local}"
                else:
                    labels[t] = str(circuit.gates[index])
                    sources[t] = index
                if g.op == "M":
                    reads[index] = t

    for layer in _matchings(circuit):
        # One SWAP costs twelve pulses. Run the matching in both directions.
        budget = None if max_ops is None else (max_ops - len(pulses)) // 24
        route, local = _brickwork(layer, n, budget)
        for matching in route:
            append_layer(matching)
        append_layer(local)
        for matching in reversed(route):
            append_layer(matching)
    ordered = dict(sorted(pulses.items()))
    return Program(w, ticks, ordered, labels, tuple(reads[i] for i in sorted(reads)),
                   T in pulses.values(), sources, tuple(routes))
