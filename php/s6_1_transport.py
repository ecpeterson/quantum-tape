"""§§6.1–6.5. Live 1D links inside encoded teleportation gadgets.

Use the same encoding, shuffles, decoders and SWAP projection as the §5
tape. The array supplies the adjacent pairs of blocks to these local
operations. No quantum link spans the full address route.
"""

from functools import lru_cache

from .s4_4_transport import Timeline, _D, _decode, _spread, timeline


class _Teleportation(Timeline):
    """One compiled group on a Bell link, a readout or a correction."""

    def __init__(self, levels, kind, broadcast):
        self._start(levels, 2 if kind in ("bell", "measure") else 1, broadcast)
        blocks = range(self.blocks)
        for b in blocks:
            if kind == "bell":
                self._prepare(b, _D, "prepare")
            else:
                self._mark(b, _D, "move1", 0)
        self.incoming = self.width
        for b in blocks:
            self._mark(b, _D, "move2", self.incoming)
        self.width += 1

        if kind in ("bell", "measure"):
            # The inverse of H then CX converts the Bell basis to Z readout.
            if kind == "bell":
                self._hadamard()
            self.width += self._shuffle
            self._couple(0, 1, "cx")
            self.width += self._shuffle
            if kind == "measure":
                self._hadamard()

        if kind in ("read", "measure"):
            # Destroy both Bell operands at the same station, before
            # performing either classical decode.
            for b in blocks:
                self._mark(b, _D, None, self.width)
            self.width += 1 + self.blocks * _decode(levels, _D, False, broadcast)
        if kind == "fix":
            for axis in ("x", "z"):
                self.width += 1 + _spread(self.n, broadcast)
                self._mark(0, _D, "fix." + axis, self.width)
                self.width += 1

        # A Bell pair feeds the next measurement directly. A destructive
        # measurement has no surviving block. Only a fixup needs recovery.
        self._finish(() if kind == "fix" else blocks)

    def _hadamard(self):
        self._mark(0, _D, "h", self.width)
        self.width += 1


@lru_cache(maxsize=100)
def grid_timeline(levels, kind, broadcast=True):
    """A fixed schedule per geometry, independent of the classical bits."""
    if kind in ("mem", "prepare", "H", "T", "CS", "S"):
        # The transversal S (S† on odd levels) uses one pulse like H.
        return timeline(levels, "H" if kind == "S" else kind, broadcast)
    if kind not in ("bell", "measure", "read", "fix"):
        raise ValueError(f"unknown grid operation {kind}")
    return _Teleportation(levels, kind, broadcast)
