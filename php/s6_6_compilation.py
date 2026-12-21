"""§6.6.1. Fetch individual operands (A) or schedule a dense layer (B)."""

from collections import defaultdict
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass

from .circuit import Circuit, Gate
from .s5_2_operations import sort_network

Cell = tuple[int, int]
Location = tuple[int, int, int]
PRIMARY = (0, 0)


@dataclass(frozen=True)
class Exchange:
    cell: Cell
    slots: tuple[int, ...]


@dataclass(frozen=True)
class NeighborSwap:
    a: int
    b: int


# §6.6.1, Compilation A. Each move is its own inverse.
def compile_a(
    targets: Sequence[Location], slots: int
) -> tuple[list[Exchange | NeighborSwap], list[int]]:
    """Fetch one or two operands, then align them on the primary tape."""
    moves: list[Exchange | NeighborSwap] = []
    local = [s for _, _, s in targets]
    if len(local) == 2 and local[0] == local[1]:
        # Same column. Park the first payload next door before fetching the
        # second. If either is already at home, park that one first.
        first = 1 if targets[1][:2] == PRIMARY else 0
        s = local[first]
        spare = s + 1 if s + 1 < slots else s - 1
        if targets[first][:2] != PRIMARY:
            moves.append(Exchange(targets[first][:2], (s,)))
        moves.append(NeighborSwap(s, spare))
        local[first] = spare
        moves.append(Exchange(targets[1 - first][:2], (s,)))
    else:
        cells: dict[Cell, list[int]] = {}
        for x, y, s in targets:
            if (x, y) != PRIMARY:
                cells.setdefault((x, y), []).append(s)
        moves.extend(Exchange(cell, tuple(group)) for cell, group in cells.items())

    if len(local) == 2:
        while abs(local[1] - local[0]) > 1:
            nxt = local[0] + (1 if local[0] < local[1] else -1)
            moves.append(NeighborSwap(local[0], nxt))
            local[0] = nxt
    return moves, local


# §6.6.1, Compilation B. Rows of the M × R matrix are cells. Each contains
# R slots and therefore has degree at most R in the gate multigraph.
@dataclass(frozen=True)
class Visit:
    row: int
    layers: list[list[Gate]]


def _permutation(columns: dict[int, int], slots: int) -> list[list[Gate]]:
    """Complete a partial assignment to a bijection and sort slots accordingly."""
    occupied = set(columns.values())
    spare = iter(s for s in range(slots) if s not in occupied)
    rank = [columns[s] if s in columns else next(spare) for s in range(slots)]
    return sort_network(rank)


def compile_b(gates: Iterable[Gate], n: int, slots: int) -> Iterator[tuple[str, Visit | Gate]]:
    """Schedule a disjoint two-qubit layer in at most two color batches."""
    layer = Circuit(n, tuple(gates)).gates
    targets = {i for g in layer for i in g.targets}
    if len(targets) != 2 * len(layer):
        raise ValueError("Compilation B requires disjoint two-qubit gates")

    local = defaultdict(list)
    used = defaultdict(set)
    batches = [[], []]
    for g in layer:
        a, b = g.a // slots, g.b // slots
        if a == b:
            local[a].append(g)
            continue
        # Each endpoint has at most R-1 previously colored edges, including
        # parallel edges, so the first available color is at most 2R-2.
        color = 0
        while color in used[a] or color in used[b]:
            color += 1
        used[a].add(color)
        used[b].add(color)
        batches[color // slots].append((g, color % slots))

    # A self-loop cannot put both operands in the same slot. Instead sort all
    # such pairs in a cell next to each other and process them in one visit.
    for row, group in local.items():
        columns = {
            q % slots: 2 * i + j for i, g in enumerate(group) for j, q in enumerate(g.targets)
        }
        swaps = _permutation(columns, slots)
        pairs = [Gate(g.op, 2 * i, 2 * i + 1) for i, g in enumerate(group)]
        yield f"Local pairs in cell {row}", Visit(row, swaps + [pairs] + swaps[::-1])

    for batch in batches:
        # First sweep. Align endpoints to the column assigned to their color.
        columns = defaultdict(dict)
        for g, column in batch:
            for q in g.targets:
                row, s = divmod(q, slots)
                columns[row][s] = column
        visits = []
        for row, assignment in columns.items():
            swaps = _permutation(assignment, slots)
            if swaps:
                visits.append(Visit(row, swaps))
                yield f"Route cell {row}", visits[-1]

        # Second sweep. Compilation A on a same-column pair needs only one
        # neighboring parking move in each direction, independent of R.
        for g, column in sorted(batch, key=lambda item: item[0].a // slots):
            yield str(g), Gate(g.op, *(q - q % slots + column for q in g.targets))
        for visit in reversed(visits):
            yield f"Restore cell {visit.row}", Visit(visit.row, visit.layers[::-1])
