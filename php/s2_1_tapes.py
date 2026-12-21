"""§§2.1.1–2.1.3, Fig. 1. The literal two-tape warm-up, including Eq. (1).

The processor with *travelling* controls appears in s5_3_processor. Here each
external bit switches both flanks simultaneously, even on unrelated slots.
Use it to investigate why the travelling controls of §2.1.6 are useful.
"""

from .state import State


def station(slot: int, tick: int, width: int) -> int:
    """Slot i reaches the input station at t = i mod W, then moves forward."""
    return (tick - slot) % width


def slot_at(position: int, tick: int, width: int) -> int:
    return (tick - position) % width


def transport(width: int):
    """Two disjoint SWAP layers on a 2W-site ring, including odd garbage sites."""
    return tuple(tuple((i, (i + 1) % (2 * width)) for i in range(parity, 2 * width, 2))
                 for parity in (0, 1))


class Figure1:
    """The state indices are W memory slots followed by W auxiliary slots.

    Relabel after the two transport layers. The odd sites never interact
    with either logical track at a tick boundary and can be traced out.
    a and b are *even-site ordinals* (the physical labels in Fig. 1 / 2).
    """

    def __init__(self, width=12, a=2, b=None, *, seed=0):
        self.w = width
        self.a, self.b = a, (a + width // 2) % width if b is None else b
        if not (0 <= self.a < width and 0 <= self.b < width and
                3 <= (self.b - self.a) % width <= width - 3):
            raise ValueError("T and H each need three non-overlapping stations")
        self.state = State(2 * width, seed=seed)
        self.time = 0

    def tick(self, c=0, d=0):
        """Advance, apply the fixed T and H, then apply the four switches."""
        if c not in (0, 1) or d not in (0, 1):
            raise ValueError("controls are bits")
        self.time += 1
        w = self.w
        self.state.t(w + slot_at(self.a, self.time, w))
        self.state.h(w + slot_at(self.b, self.time, w))
        swaps = []
        for bit, pos in ((c, self.a), (d, self.b)):
            if bit:
                for flank in (pos - 1, pos + 1):
                    i = slot_at(flank, self.time, w)
                    self.state.swap(i, w + i)
                    swaps.append(i)
        return swaps
