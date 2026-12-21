"""Sliding, rotated surface-code memories in the style of McEwen, Bacon & Gidney.

Geometry and CX order follow §5 and Appendix C of arXiv:2302.02192 and the
authors' https://github.com/Strilanc/midout/tree/main/src/midout/walking .
The record parities here are derived from the gates by binary elimination.

Use doubled grid coordinates, with y increasing downwards. The hardware is
the x == y (mod 2) sublattice and its edges are the four diagonals (±1,±1).
A sliding pair steps southeast then northeast. At round boundaries the new
data sites and check centers have both translated by the step vector.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

Site = tuple[int, int]
Support = frozenset[Site]


def _position(distance, width, completed_rounds, circumference, offset):
    if distance < 3 or distance % 2 == 0:
        raise ValueError("Use an odd distance of at least 3")
    if width < 3 or width % 2 == 0:
        raise ValueError("Use an odd width of at least 3")
    if completed_rounds < 0:
        raise ValueError("Number of completed rounds must be nonnegative")
    if circumference is not None and (circumference < 2*width + 2 or circumference % 2):
        raise ValueError("Circumference must be even and at least twice the width plus 2")
    if offset % 2:
        raise ValueError("The starting position must be even")

    def place(q):
        x = offset + completed_rounds + q[0]
        return (x if circumference is None else x % circumference,
                q[1] + completed_rounds % 2)

    return place


def data_sites(distance, completed_rounds=0, *, circumference=None, offset=0, width=None):
    """Sites holding the patch after this many moving rounds."""
    width = distance if width is None else width
    place = _position(distance, width, completed_rounds, circumference, offset)
    return {place((x, y)) for x in range(1, 2*width, 2) for y in range(1, 2*distance, 2)}


def logical_sites(distance, basis, completed_rounds=0, *, circumference=None, offset=0, width=None):
    """X spans the top row. Z and ZR run down the left column of each half."""
    width = distance if width is None else width
    place = _position(distance, width, completed_rounds, circumference, offset)
    if basis == "X":
        return frozenset(place((k, 1)) for k in range(1, 2*width, 2))
    if basis != "Z" and not (basis == "ZR" and width == 2*distance+1):
        raise ValueError("Choose basis X or Z")
    x = 1 if basis == "Z" else 2*distance+3
    return frozenset(place((x, k)) for k in range(1, 2*distance, 2))


def checks(distance, completed_rounds=0, *, circumference=None, offset=0, width=None):
    """Map each center to (basis, data neighbors) at a round boundary."""
    width = distance if width is None else width
    place = _position(distance, width, completed_rounds, circumference, offset)
    result = {}
    for i in range(width+1):
        for j in range(distance+1):
            basis = "X" if (i+j) % 2 else "Z"
            if i in (0, width) and basis != "X":
                continue
            if j in (0, distance) and basis != "Z":
                continue
            sites = frozenset(place((x, y))
                              for x in (2*i-1, 2*i+1) if 0 < x < 2*width
                              for y in (2*j-1, 2*j+1) if 0 < y < 2*distance)
            result[place((2*i, 2*j))] = basis, sites
    return result


@dataclass(frozen=True)
class Step:
    """A physical round and the classical parities at its two interfaces.

    contract[input check] gives the measurement sites in this round that
    read the old stabilizer. expand[output check] gives those that set the
    new stabilizer's sign. XOR these across the intervening round boundary
    to form a detector. An empty expansion means the sign is already +1.
    observable[basis] lists the measurements updating the logical frame.
    """
    reset: dict[Site, str]
    cx: tuple[tuple[tuple[Site, Site], ...], ...]
    measure: dict[Site, str]
    contract: dict[Site, Support]
    expand: dict[Site, Support]
    observable: dict[str, Support]


def _couplings(before, active, dx, dy):
    """Use input check centers for layers 1,2 and the shifted grid for 3,4.

    Relative to Z centers the first two directions run across a row. X
    centers reverse the two middle directions, so their hooks run down a
    column. The last direction points forward when walking, back when idle.
    """
    s = dy or 1
    for index, (vx, vy) in enumerate(((1, s), (-1, s), (1, -s), (1, s) if dx else (-1, -1))):
        sites = before if index < 2 else active
        ox, oy = (0, 0) if index < 2 else (dx, dy)
        pairs = []
        for x, y in sorted(sites):
            if (x-ox) % 2:
                continue
            is_x = (x-ox + y-oy) % 4 != 0
            sign = -1 if is_x and index in (1, 2) else 1
            q = (x + sign*vx, y + sign*vy)
            if q in sites:
                pairs.append(((x, y), q) if is_x else (q, (x, y)))
        yield tuple(pairs)


def _flows(basis, layers, resets, outgoing):
    """Conjugate CSS Paulis and solve for signs of outgoing operators.

    For a fixed basis, the propagated resets give +1 Pauli constraints.
    Row-reduce their restriction to the surviving qubits, retaining the
    measurement factors in each row. This also handles corners where a
    single outgoing check is a product of several reset generators.
    """
    spread = [dict(layer if basis == "X" else ((t, c) for c, t in layer))
              for layer in layers]

    def propagate(sites):
        current = set(sites)
        for targets in spread:
            current ^= {targets[q] for q in current if q in targets}
        return frozenset(current)

    table = {}

    def reduce_row(sites):
        data = sites & outgoing
        read = sites - outgoing
        while data and (pivot := min(data)) in table:
            other, parity = table[pivot]
            data ^= other
            read ^= parity
        return data, read

    for q, reset_basis in sorted(resets.items()):
        if reset_basis == basis:
            data, read = reduce_row(propagate({q}))
            if not data:
                raise ValueError("Redundant reset flow")
            table[min(data)] = data, read

    def parity(sites):
        data, read = reduce_row(sites)
        if data:
            raise ValueError("No reset product for this outgoing operator")
        return read

    return propagate, parity


@lru_cache(maxsize=24)
def _template(distance, width, dy):
    """Construct a local-coordinate step, including reset and readout edges."""
    dx = int(dy != 0)
    old = checks(distance, width=width)
    incoming = data_sites(distance, width=width)
    outgoing = {(x+dx, y+dy) for x, y in incoming}
    reset = {q: b for q, (b, _) in old.items()}
    # Complete the two leading edges. At the shared corner the southeast
    # step extends an X check and the northeast step extends a Z check.
    for x, y in sorted(outgoing - incoming - reset.keys()):
        reset[x, y] = "X" if x == 2*width and y != 0 else "Z"
    active = incoming | reset.keys()
    layers = tuple(_couplings(incoming | old.keys(), active, dx, dy))
    measure, contract, expand, observable = {}, {}, {}, {}

    def register(sites, basis):
        for q in sites:
            if q in outgoing or measure.setdefault(q, basis) != basis:
                raise ValueError("Incompatible readout at a boundary")
        return sites

    for basis in ("X", "Z"):
        propagate, parity = _flows(basis, layers, reset, outgoing)
        for (x, y), (kind, sites) in old.items():
            if kind != basis:
                continue
            # Multiplication by the input check's reset cancels its support
            # on the surviving data. The leftover factors must be measured.
            contract[x, y] = register(propagate(sites | {(x, y)}), basis)
            shifted = frozenset((u+dx, v+dy) for u, v in sites)
            expand[x+dx, y+dy] = register(parity(shifted), basis)
        # On a merged patch, also transport the original right-hand Z
        # representative. It differs from the left one by stabilizers.
        labels = ("Z", "ZR") if basis == "Z" and width == 2*distance+1 else (basis,)
        for label in labels:
            line = logical_sites(distance, label, width=width)
            shifted = frozenset((x+dx, y+dy) for x, y in line)
            observable[label] = register(parity(propagate(line) ^ shifted), basis)
    if measure.keys() != active - outgoing:
        raise ValueError("Not all departing sites were measured")
    return Step(reset, layers, measure, contract, expand, observable)


def step(distance, completed_rounds=0, *, circumference=None, offset=0, stationary=False, width=None):
    """Place one step on a strip. Stationary rounds leave completed_rounds unchanged."""
    width = distance if width is None else width
    place = _position(distance, width, completed_rounds, circumference, offset)
    dy = 0 if stationary else (1 if completed_rounds % 2 == 0 else -1)
    local = _template(distance, width, dy)

    def placed(mapping):
        return {place(q): frozenset(map(place, sites)) for q, sites in mapping.items()}

    return Step(
        {place(q): b for q, b in local.reset.items()},
        tuple(tuple((place(c), place(t)) for c, t in layer) for layer in local.cx),
        {place(q): b for q, b in local.measure.items()},
        placed(local.contract), placed(local.expand),
        {b: frozenset(map(place, sites)) for b, sites in local.observable.items()},
    )


def append_gate(circuit, name, targets=(), args=()):
    """Parse a layer in bulk to avoid per-target Python/C++ conversions.

    Supply integer site IDs, except for detector/observable annotations,
    which take negative record offsets from the end of the current record.
    """
    import stim

    if args:
        params = "(" + ",".join(map(str, args)) + ")"
    else:
        params = ""
    if name in ("DETECTOR", "OBSERVABLE_INCLUDE"):
        values = " ".join(f"rec[{i}]" for i in targets)
    else:
        values = " ".join(map(str, targets))
    circuit += stim.Circuit(f"{name}{params} {values}")


def emit_basis(circuit, qids, sites, operation):
    """Emit one preparation or readout layer. Return absolute record indices."""
    records = {}
    for b in ("X", "Z"):
        group = sorted(q for q, basis in sites.items() if basis == b)
        if group:
            if operation == "M":
                n = circuit.num_measurements
                records.update(zip(group, range(n, n + len(group))))
            append_gate(circuit, operation + ("X" if b == "X" else ""), (qids[q] for q in group))
    return records


def emit_round(circuit, qids, step):
    """Emit the six layers of a Step, each preceded by TICK."""
    append_gate(circuit, "TICK")
    emit_basis(circuit, qids, step.reset, "R")
    for pairs in step.cx:
        append_gate(circuit, "TICK")
        append_gate(circuit, "CX", (qids[q] for pair in pairs for q in pair))
    append_gate(circuit, "TICK")
    return emit_basis(circuit, qids, step.measure, "M")


def walking_memory(distance, rounds, basis="Z", *, circumference=None, offset=0, pause=None):
    """Build a noiseless Stim memory experiment, advancing one half-cell per round.

    `pause=(k,n)` inserts n stationary rounds after k moving rounds. The first
    and last layers are transversal preparation and destructive readout.
    Detector coordinates are (input check x, y, round, basis) with zero-based
    round, 0 for Z and 1 for X. There is one logical observable, numbered 0.
    """
    import stim

    if basis not in ("X", "Z"):
        raise ValueError("Choose basis X or Z")
    if rounds < 1:
        raise ValueError("At least one moving round is required")
    start, length = (rounds, 0) if pause is None else pause
    if not 0 <= start <= rounds or length < 0:
        raise ValueError("Pause must occur inside the walk and have nonnegative length")
    options = dict(circumference=circumference, offset=offset)
    circuit = stim.Circuit()
    initial = data_sites(distance, **options)
    qids = {q: i for i, q in enumerate(sorted(initial))}
    emit_basis(circuit, qids, dict.fromkeys(initial, basis), "R")

    def record(indices):
        n = circuit.num_measurements
        return [i-n for i in sorted(indices)]

    def detect(t, sites):
        for center in sorted(previous):
            b, _ = boundary[center]
            indices = previous[center] + [measurements[q] for q in sites[center]]
            append_gate(circuit, "DETECTOR", record(indices), [*center, t, int(b == "X")])

    boundary = checks(distance, **options)
    previous = {p: [] for p, (b, _) in boundary.items() if b == basis}
    moved = 0
    for t in range(rounds + length):
        stationary = start <= t < start + length
        current = step(distance, moved, **options, stationary=stationary)
        for q in sorted(current.reset):
            qids.setdefault(q, len(qids))
        measurements = emit_round(circuit, qids, current)
        detect(t, current.contract)
        update = current.observable[basis]
        if update:
            append_gate(circuit, "OBSERVABLE_INCLUDE", record(measurements[q] for q in update), [0])
        previous = {p: [measurements[q] for q in sites]
                    for p, sites in current.expand.items()}
        if not stationary:
            moved += 1
            boundary = checks(distance, moved, **options)

    append_gate(circuit, "TICK")
    final = data_sites(distance, moved, **options)
    measurements = emit_basis(circuit, qids, dict.fromkeys(final, basis), "M")
    previous = {p: indices for p, indices in previous.items() if boundary[p][0] == basis}
    detect(rounds + length, {p: sites for p, (_, sites) in boundary.items()})
    logical = logical_sites(distance, basis, moved, **options)
    append_gate(circuit, "OBSERVABLE_INCLUDE", record(measurements[q] for q in logical), [0])

    header = stim.Circuit()
    for q, i in qids.items():
        append_gate(header, "QUBIT_COORDS", [i], q)
    return header + circuit
