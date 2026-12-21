"""§4.3. Ideal physical preparation traces for the Steane recovery view."""

from .s4_3_reference import _cx
from .s4_3_steane import encoder
from .state import State


def microscope() -> dict:
    """Return the encoder, seven lane marginals at each step, and clean words.

    A child of an outer code block starts maximally mixed. Purify its input
    with an eighth qubit and leave that reference untouched by the encoder.
    The symbols describe reduced states only. The correlations responsible
    for a syndrome appear in the joint measurement words, with lane 0 at bit 0.
    """
    symbols = {(0, 0, 1): "0", (0, 0, -1): "1", (1, 0, 0): "+",
               (-1, 0, 0): "-", (0, 0, 0): "½"}
    gates = list(encoder())
    ancillas = {}
    for source in ("plus", "zero", "mixed"):
        state = State(8 if source == "mixed" else 7)
        if source != "zero":
            state.h(0)
        if source == "mixed":
            _cx(state, 0, 7)

        def row():
            return [symbols[state.bloch(q)] for q in range(7)]

        rows = [row()]
        for op, *args in gates:
            if op == "H":
                state.h(*args)
            elif op == "CX":
                _cx(state, *args)
            else:
                raise ValueError(f"unexpected encoding gate {op}")
            rows.append(row())
        ancillas[source] = rows

        # |+_L> in Z and |0_L> in X yield the same uniform support.
        if source == "plus":
            words = sorted(int(bits[::-1], 2) for bits in state.probabilities())

    return dict(encoder=gates, ancillas=ancillas, words=words)
