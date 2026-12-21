"""Fuse CX0, XC1 and the three adjacent exchanges into one walking operation.

All indices in _steps are local to a 5 x 2 rectangle. A vertical XX
split into a fresh zero maps B to (B xor J, J) in superposition. In the
second window two ZZ joins fix J=A, K=A xor B xor C (up to signs) for
the splits of B and C. The third window splits A xor B once more. Its
lower half is Bell measured against K in window four, leaving C above.
A ZZ join to a fresh plus has already extended K toward the dock.

NARROW uses two additional windows to avoid three simultaneous retirements.
Its first CNOT leaves A xor B on W1. Fresh D1 mediates the next CNOT and
becomes the new home of C. The two rows shift in opposite directions.
"""

from functools import lru_cache

from .walk_drive import Window

# For a frame bit of each kind at output i, which input slots contribute?
SOURCES = {
    "X": ((0,), (2,), (3,), (4,), (0, 1, 2)),
    "Z": ((0, 1), (1, 2), (3,), (4,), (1,)),
}


def frame(mask, axis):
    """Conjugate one five-bit plane of the incoming Pauli frame."""
    return sum(
        (sum((mask >> j) & 1 for j in group) % 2) << i
        for i, group in enumerate(SOURCES[axis])
    )


def _steps():
    # Entries are (ordered joins, preparations, retirements).
    # XX vertically, ZZ horizontally. Each letter names one logical sign.
    yield ([(0, 5, "a"), (1, 6, "c"), (2, 7, "d")], {5: "Z", 6: "Z", 7: "Z"}, {0: ("Z", "b")})
    yield ([(1, 2, "e"), (5, 6, "g"), (7, 8, "i")], {8: "X"}, {2: ("X", "f"), 6: ("X", "h")})
    yield (
        [(0, 5, "j"), (1, 6, "l"), (2, 3, "m"), (8, 9, "o")],
        {0: "Z", 6: "Z", 2: "X", 9: "X"},
        {5: ("Z", "k"), 3: ("X", "n"), 8: ("X", "p")},
    )
    yield ([(6, 7, "q"), (3, 4, "t")], {3: "X"}, {6: ("X", "r"), 7: ("X", "s"), 4: ("X", "u")})
    yield ([(4, 9, "v")], {4: "Z"}, {9: ("Z", "w")})


def _narrow():
    # Entries are (ordered joins, preparations, retirements).
    # XX vertically, ZZ horizontally. Each letter names one logical sign.
    yield ([(1, 6, "a")], {6: "Z"}, {})
    yield ([(0, 1, "b")], {}, {1: ("X", "c")})
    yield ([(1, 6, "d")], {1: "Z"}, {})
    yield ([(1, 2, "e"), (6, 7, "g")], {7: "X"}, {2: ("X", "f"), 6: ("X", "h")})
    for i, (u, v, w, x) in enumerate(("ijkl", "mnop"), 2):
        yield (
            [(i, i + 1, u), (i + 5, i + 6, w)],
            {i: "X", i + 6: "X"},
            {i + 1: ("X", v), i + 5: ("X", x)},
        )
    yield ([(4, 9, "q")], {4: "Z"}, {9: ("Z", "r")})


def windows(slots, macro="ROUTE"):
    """Sequence on the factory's two moving tapes, excluding the memory tail."""
    if slots < 5:
        raise ValueError("need five columns")

    def slot(i):
        return i % 5 + slots * (i // 5)

    for joins, prep, read in _VARIANTS[macro][0]():
        yield Window(
            tuple((slot(i), slot(j)) for i, j, _ in joins),
            {slot(i): b for i, b in prep.items()},
            {slot(i): b for i, (b, _) in read.items()},
        )


def _correction(m):
    # Retiring D2 with result f phases C xor K. This contributes f
    # on BOTH D1 and D4. The two X reads r,s together give Bell XX.
    return {
        (0, "X"): m["b"] ^ m["k"],
        (0, "Z"): m["a"] ^ m["c"] ^ m["h"] ^ m["j"],
        (1, "X"): m["e"] ^ m["q"],
        (1, "Z"): m["f"],
        (2, "X"): m["m"],
        (2, "Z"): m["n"],
        (3, "X"): m["t"],
        (3, "Z"): m["u"],
        (4, "X"): m["b"] ^ m["g"] ^ m["e"] ^ m["i"] ^ m["o"] ^ m["w"],
        (4, "Z"): m["d"] ^ m["f"] ^ m["l"] ^ m["p"] ^ m["r"] ^ m["s"] ^ m["v"],
    }


def _narrow_correction(m):
    # After window 4 the parity sits on W2. Its X offset is b+e+g,
    # and its phase offset is a+h. All subsequent transfers are disjoint.
    return {
        (0, "X"): set(),
        (0, "Z"): m["c"],
        (1, "X"): m["e"],
        (1, "Z"): m["a"] ^ m["d"] ^ m["f"],
        (2, "X"): m["i"],
        (2, "Z"): m["j"],
        (3, "X"): m["m"],
        (3, "Z"): m["n"],
        (4, "X"): m["b"] ^ m["e"] ^ m["g"] ^ m["k"] ^ m["o"] ^ m["r"],
        (4, "Z"): m["a"] ^ m["h"] ^ m["l"] ^ m["p"] ^ m["q"],
    }


_VARIANTS = {"ROUTE": (_steps, _correction), "NARROW": (_narrow, _narrow_correction)}


MACROS = tuple(_VARIANTS)


@lru_cache(maxsize=6)
def block(d, width, macro="ROUTE"):
    """Ten signed logical flows, record masks and boundary checks, with open ends."""
    from .walk_tile import _compile
    steps, correction = _VARIANTS[macro]
    return _compile(
        d,
        labels="01234",
        windows=steps(),
        correction=correction,
        outputs=lambda i, b: tuple(j for j, row in enumerate(SOURCES[b]) if i in row),
        circumference=width,
    )
