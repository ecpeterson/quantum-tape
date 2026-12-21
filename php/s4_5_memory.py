"""§§2.2.1–2, 4.5. A finite coherent recovery example on the clocked ribbon.

The Shor [[9,1,3]] code corrects a single Pauli on the input block. Its
decode/correct/re-encode circuit here requires ideal internal operations.
Ingredient 4.2 gives an existence assumption for the stronger construction.
"""
from .circuit import Gate
from .s4_tiles import Tile
from .state import State

HEADS = (0, 3, 6)


def _fanout(a, b, c):
    yield Gate("CX", a, b)
    yield Gate("CX", a, c)


def _encode():
    yield from _fanout(*HEADS)
    for i in HEADS:
        yield Gate("H", i)
        yield from _fanout(i, i+1, i+2)


def _majority(a, b, c):
    """Coherently decode a repetition block. Toffoli(b,c → a) uses CS† = CS³."""
    yield from _fanout(a, b, c)
    # On |b,c>, the phase exponent on a is c - (b xor c) + b = 2bc.
    yield Gate("H", a)
    yield Gate("CS", c, a)
    yield Gate("CX", b, c)
    for _ in range(3):
        yield Gate("CS", c, a)
    yield Gate("CX", b, c)
    yield Gate("CS", b, a)
    yield Gate("H", a)


def _decode():
    for i in HEADS:
        yield from _majority(i, i+1, i+2)
        yield Gate("H", i)
    yield from _majority(*HEADS)
    for i in range(1, 9):
        yield Gate("PREP", i)


ENCODE = Tile.from_circuit(9, _encode())
DECODE = Tile.from_circuit(9, _decode())
RECOVER = Tile(9, DECODE.layers + ENCODE.layers)


def memory(faults=((4, "Y"),), *, seed=0, trace=False, physical=False):
    """Track an encoded half Bell pair through one or more correction laps.

    faults gives an iterable of (lane, Pauli) pairs per lap. A single pair
    stands for a one-fault lap. A ten-qubit state suffices regardless of the
    physical length. With physical=True clock every site on the ribbon.
    The last qubit is an external reference in either case.
    """
    ref = RECOVER.sites if physical else 9
    state = State(ref + 1, seed=seed)
    state.h(0)
    state.h(ref)
    state.cz(0, ref)
    state.h(ref)
    ENCODE.follow(state)
    records = []

    def observe(i, layer, block):
        offset = 2 * i * RECOVER.width if physical else 0
        records.append(dict(station=i, gates=[list(g) for g in layer],
                            ones=[block.probability(offset+j) for j in range(9)],
                            terms=block.term_count))

    for fault in faults:
        pairs = [fault] if len(fault) == 2 and isinstance(fault[0], int) else fault
        for lane, op in pairs:
            if lane not in range(9) or op not in ("X", "Y", "Z"):
                raise ValueError("expected a lane 0–8 and X, Y or Z")
            if op in ("X", "Y"):
                state.x(lane)
            if op in ("Y", "Z"):
                state.z(lane)
        if physical:
            # The chosen slot starts at station 0. Other input rows are |0>.
            for i, layer in enumerate(RECOVER.layers):
                RECOVER.tick(state, after_gates=(lambda s: observe(i, layer, s)) if trace else None)
        else:
            RECOVER.follow(state, observe=observe if trace else None)

    DECODE.follow(state)
    # Undo Bell preparation. Probability of |00> is entanglement fidelity.
    state.h(ref)
    state.cz(0, ref)
    state.h(ref)
    state.h(0)
    # Pauli input faults give a definite Bell label. Other slots may be
    # in arbitrary states, so avoid enumerating a joint distribution.
    fidelity = (1 - state.probability(0)) * (1 - state.probability(ref))
    return dict(fidelity=fidelity, simulated_qubits=state.n,
                stations=len(RECOVER.layers), sites=RECOVER.sites,
                events=records, peak_terms=state.peak_terms)
