"""§§2.4, 6. Fast processor with classical broadcast wires.

Work at the logical side of the §6.1 transducers. A Bell measurement returns
bits (xx, zz) for eigenvalues ((-1)^xx, (-1)^zz). All coordinates start at
zero with the primary at the southwest corner. See docs/fast.md.
"""

from collections.abc import Iterable, Sequence
from itertools import zip_longest
from random import Random
from typing import TypedDict

from .circuit import ARITY, Gate
from .s5_2_operations import primitive
from .s6_6_compilation import (
    PRIMARY, Cell, Exchange, Location, NeighborSwap, Visit, compile_a, compile_b,
)
from .state import State


class Bell(TypedDict):
    cell: list[int]
    xx: int
    zz: int


def _pauli(state: State, i: int, x: int, z: int) -> None:
    if z:
        state.z(i)
    if x:
        state.x(i)


# §6.2. Contract the two independent chains of Bell links, one per direction.
def teleport(state: State, destination: int, path: Sequence[Cell], rng: Random) -> list[Bell]:
    """Apply the uncorrected Bell channel to a payload relabeled to destination.

    For a given outcome at one hop, contraction with |Φ+> gives X^zz Z^xx / 2,
    even when the payload is entangled with a reference. The bits are uniform.
    Accumulate Paulis in the direction of travel, ignoring overall phase, and
    act on the state only once. The classical fixup uses separate wire logic.
    """
    outcomes = []
    x = z = 0
    for cell in path[:-1]:
        xx, zz = rng.getrandbits(1), rng.getrandbits(1)
        outcomes.append(Bell(cell=list(cell), xx=xx, zz=zz))
        x ^= zz
        z ^= xx
    _pauli(state, destination, x, z)
    return outcomes


# §6.3. Address deserialization, metronome, hold, and access enable.
class AddressPort:
    def __init__(self, side: int):
        if not isinstance(side, int) or side < 1:
            raise ValueError("side must be a positive integer")
        self.side = side
        self.width = max(1, (side - 1).bit_length())
        self.period = 2 * self.width
        self.held = PRIMARY
        self._shift = 0
        self._count = 0

    def encode(self, x: int, y: int) -> str:
        if not all(isinstance(i, int) and 0 <= i < self.side for i in (x, y)):
            raise ValueError("cell outside the grid")
        return f"{x:0{self.width}b}{y:0{self.width}b}"

    def push(self, bit: int) -> None:
        """A complete word becomes visible on the following tick."""
        if bit not in (0, 1):
            raise ValueError("address wire takes one bit")
        self._shift = (self._shift << 1) | bit
        self._count += 1
        if self._count == self.period:
            x, y = divmod(self._shift, 1 << self.width)
            self._shift = self._count = 0
            if x >= self.side or y >= self.side:
                raise ValueError("unused address word")
            self.held = x, y

    def selected(self, enable: bool) -> Cell:
        return self.held if enable else PRIMARY

    def unary(self) -> tuple[str, str]:
        # Figure 13. Include one sentinel 0 past the last row and column.
        def bus(i: int) -> str:
            return "1" * (i + 1) + "0" * (self.side - i)

        x, y = self.held
        return bus(x), bus(y)


def _tree(bits: list[int]) -> list[list[int]]:
    """Return the bus words followed by each parallel round of XOR gates."""
    layers = [bits]
    while len(bits) > 1:
        # An odd final input has a zero on the other pin. Keep the
        # recorded layer at its physical width, including at the buses.
        pairs = iter(bits)
        bits = [a ^ b for a, b in zip_longest(pairs, pairs, fillvalue=0)]
        layers.append(bits)
    return layers


def correction(side: int, target_row: int, outcomes: Iterable[Bell],
               *, trace: dict | None = None) -> list[int]:
    """§§6.1, 6.3–4. OR onto buses, then combine the two peripheral parities.

    Each traced word stores the ZZ report (X fixup) in bit 0 and the XX
    report (Z fixup) in bit 1. Columns go north and rows go east.
    """
    north, east = [0] * side, [0] * side
    for m in outcomes:
        c, r = m["cell"]
        word = (m["xx"] << 1) | m["zz"]
        if c == 0 and target_row:
            east[r] |= word  # vertical protocol, including the corner
        else:
            north[c] |= word
    columns, rows = _tree(north), _tree(east)
    word = columns[-1][0] ^ rows[-1][0]
    if trace is not None:
        trace.update(columns=columns, rows=rows, word=word)
    return [word & 1, word >> 1]  # fx, fz


# §6.4. Follow the active cells using just their local unary address windows.
def route(columns: str, rows: str) -> list[Cell]:
    c = r = 0
    path = [PRIMARY]
    while True:
        local = columns[c:c + 2] + rows[r:r + 2]
        if local == "1010":  # selected cell
            return path
        if c == 0 and local in ("1011", "1111"):
            r += 1  # west column, move north
        elif local == "1110":
            c += 1  # corner or horizontal relay
        else:
            raise ValueError("invalid address on active path")
        path.append((c, r))


class Memory:
    """§6.5, Construction 6.2. Random-access quantum memory, ideal logical tiles."""

    def __init__(self, side: int = 4, slots: int | None = None, *, seed: int = 0,
                 max_terms: int = 262144, trace: bool = True):
        self.side = side
        self.port = AddressPort(side)
        self.slots = self.port.period if slots is None else slots
        if not isinstance(self.slots, int) or self.slots < self.port.period:
            raise ValueError(f"need at least {self.port.period} slots per cell")
        self.state = State(side * side * self.slots, seed=seed, max_terms=max_terms)
        self._rng = Random(f"bell:{seed}")  # independent of logical measurements
        self.tick = 0
        self._record = trace
        self.trace: list[dict] = []
        # Compilation A debugger. One entry per source instruction, even
        # for repeated gates or when a control fault changes a command.
        self.source_windows: list[tuple[int, int, int, int]] = []
        self.source_steps: list[list[dict]] = []
        self._instruction = ""

    def index(self, x: int, y: int, s: int) -> int:
        if not all(isinstance(i, int) for i in (x, y, s)):
            raise ValueError("locations require integer indices")
        if not (0 <= x < self.side and 0 <= y < self.side and 0 <= s < self.slots):
            raise ValueError("location outside memory")
        return (self.side * y + x) * self.slots + s

    def address(self, i: int) -> Location:
        if not isinstance(i, int) or not 0 <= i < self.state.n:
            raise ValueError("qubit index outside memory")
        cell, s = divmod(i, self.slots)
        y, x = divmod(cell, self.side)
        return x, y, s

    def _event(self, kind: str, duration: int = 1, **fields) -> None:
        if self._record:
            self.trace.append(dict(kind=kind, tick=self.tick, duration=duration,
                                   instruction=self._instruction, **fields))

    def snapshot(self) -> dict:
        return dict(side=self.side, slots=self.slots, tick=self.tick, events=self.trace.copy())

    def exchange(self, x: int, y: int, slots: Iterable[int]) -> None:
        """Bidirectionally teleport a subset of matching slots in one opening."""
        self._instruction = f"EXCHANGE ({x},{y})"
        self._access((x, y), tuple(slots))

    def _access(self, cell: Cell, slots: tuple[int, ...]) -> None:
        bits = self.port.encode(*cell)
        selected = set(slots)
        if len(selected) != len(slots) or any(
            not isinstance(s, int) or not 0 <= s < self.slots for s in slots
        ):
            raise ValueError("expected distinct slot indices in the cell")
        if not slots or cell == PRIMARY:
            return

        # Start at a metronome boundary. Repeating this word during the open
        # rotation holds the same value, so one deserialization suffices.
        self.tick += (-self.tick) % self.port.period
        for bit in bits:
            self.port.push(int(bit))
        columns, rows = self.port.unary()
        path = route(columns, rows)
        drawing = [list(p) for p in path]
        self._event("address", len(bits), cell=list(cell), bits=bits, columns=columns,
                    rows=rows, path=drawing, slots=list(slots))
        self.tick += len(bits)

        # The fd flags are represented sparsely by the pending fixups. Every
        # selected slot returns to the cell computation exactly R ticks later.
        pending = []
        for _ in range(self.slots):
            s = self.tick % self.slots
            if self.port.selected(s in selected) != PRIMARY:
                remote = self.index(*path[-1], s)
                self.state.swap(s, remote)  # relabel the two payloads
                inward = teleport(self.state, s, path[::-1], self._rng)
                outward = teleport(self.state, remote, path, self._rng)
                event = dict(primary_fix=correction(self.side, cell[1], inward),
                             remote_fix=correction(self.side, cell[1], outward))
                if self._record:
                    event.update(cell=list(cell), slot=s, path=drawing,
                                 to_primary=inward, to_remote=outward)
                self._event("exchange", **event)
                pending.append((self.tick + self.slots, s, remote, event))
            self.tick += 1

        for due, s, remote, event in pending:
            self.tick = due
            _pauli(self.state, s, *event["primary_fix"])
            _pauli(self.state, remote, *event["remote_fix"])
            self._event("fixup", **event)
            self.tick += 1


class FastProcessor(Memory):
    """§6.6, Construction 6.3. Operations live only in the primary cell."""

    def _gate(self, op: str, *slots: int) -> int | None:
        if op in ("S", "X", "Z"):
            # Contract the |1> partner of §5.2 instead of allocating an
            # additional slot for it. Z = S² and X = H Z H.
            lowered = (Gate(name, slots[0]) for name in {"S": "S", "Z": "SS", "X": "HSSH"}[op])
        else:
            lowered = primitive(Gate(op, *slots))
        result = None
        for gate in lowered:
            result = self._layer([gate])
        return result

    def _layer(self, gates: Iterable[Gate]) -> int | None:
        # Disjoint primitive operations share one Eq. (24) rotation. Measure
        # instructions come from Compilation A and occupy a layer alone.
        start = self.tick + (-self.tick) % self.slots
        result = None
        for gate in sorted(gates, key=lambda g: g.a):
            self.tick = start + gate.a
            result = self._pulse(gate)
        self.tick = start + self.slots
        return result

    def _pulse(self, gate: Gate) -> int | None:
        op, slots = gate.op, gate.targets
        i = slots[0]
        result = None
        if op == "H":
            self.state.h(i)
        elif op == "CS":
            assert abs(i - slots[1]) == 1
            self.state.cs(*slots)
        elif op == "S":  # CS with a fixed |1> ancilla, contracted out
            self.state.t(i)
            self.state.t(i)
        elif op == "T":  # optional §2.1 tile
            self.state.t(i)
        elif op in ("M", "RESET"):
            outcome = self.state.reset(i, value=1)
            if op == "M":
                result = outcome
        else:
            raise ValueError(f"unsupported primitive {op}")
        self._event("gate", op=op, slots=list(slots), result=result)
        return result

    def _move(self, action: Exchange | NeighborSwap) -> None:
        if isinstance(action, Exchange):
            self._access(action.cell, action.slots)
        else:
            self._gate("SWAP", action.a, action.b)

    def apply(self, op: str, *indices: int) -> int | None:
        """Execute one flat-index instruction and restore the original placement."""
        op = op.upper()
        if op not in ARITY:
            raise ValueError(f"unknown gate {op}")
        arity = ARITY[op]
        if len(indices) != arity or len(set(indices)) != arity:
            raise ValueError(f"{op} requires {arity} distinct operands")
        gate = Gate(op, *indices)
        self._instruction = str(gate)
        return self._execute(gate, source=self._record)

    def _execute(self, gate: Gate, *, source: bool = False) -> int | None:
        start = self.tick
        moves, local = compile_a([self.address(i) for i in gate.targets], self.slots)
        steps = []

        def transport(move, returning):
            # Record the compiler's boundaries before any noisy controls.
            # A neighboring SWAP contains many of the very same H and CS
            # pulses used for the requested instruction.
            prior = self.tick
            self._move(move)
            if not source:
                return
            if isinstance(move, Exchange):
                step = dict(kind="return" if returning else "fetch",
                            slots=move.slots, cell=move.cell)
            else:
                step = dict(kind="undo" if returning else "align", slots=(move.a, move.b))
            steps.append(dict(step, start=prior, end=self.tick))

        for move in moves:
            transport(move, False)
        first = len(self.trace)
        ready = self.tick
        result = self._gate(gate.op, *local)
        if source:
            begin, end = self.trace[first]["tick"], self.trace[-1]["tick"]
            steps.append(dict(kind="apply", slots=local, start=ready, end=self.tick))
        for move in reversed(moves):
            transport(move, True)
        if source:
            self.source_windows.append((start, begin, end, self.tick))
            self.source_steps.append(steps)
        return result

    def _visit(self, cell: Cell, slots: tuple[int, ...], layers: list[list[Gate]]) -> None:
        self._access(cell, slots)
        for matching in layers:
            for layer in zip_longest(*(primitive(g) for g in matching)):
                self._layer(g for g in layer if g is not None)
        self._access(cell, slots)

    def initialize(self, n: int) -> None:
        """Reset the first n registers to |1⟩, one rotation per fetched row."""
        if not isinstance(n, int) or not 0 <= n <= self.state.n:
            raise ValueError("initialization width outside memory")
        for base in range(0, n, self.slots):
            cell = self.address(base)[:2]
            slots = tuple(range(min(n - base, self.slots)))
            self._instruction = f"Initialize cell {base // self.slots}"
            self._visit(cell, slots, [[Gate("RESET", s) for s in slots]])

    def apply_layer(self, gates: Iterable[Gate]) -> None:
        """Compilation B for a dense layer of disjoint two-qubit gates."""
        for label, step in compile_b(gates, self.state.n, self.slots):
            self._instruction = label
            if isinstance(step, Visit):
                cell = self.address(step.row * self.slots)[:2]
                self._visit(cell, tuple(range(self.slots)), step.layers)
            else:
                self._execute(step)
