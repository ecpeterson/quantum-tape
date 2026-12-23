"""Physical cross-strip gates in the distance-seven two-panel proposal."""

from math import lcm

from .walk_lake_rect import WEST, _plan
from .walk_lake_turnout import panel


LENGTHS = (8, 9)
PAIR = ("join", "X", "W5", "D5")


def check_phase(data_phase, lengths=LENGTHS):
    """D and V share a reset displacement in whole physical panels."""
    if type(data_phase) is not int or not 0 <= data_phase < lengths[1]:
        raise ValueError(f"data_phase must be a panel number in 0..{lengths[1]-1}")
    return data_phase


def rendezvous(earliest, pitch, lengths=LENGTHS, *, data_phase=0, receiver="D5"):
    """First common arrival of W5 and the receiver at physical panel zero."""
    if receiver not in ("D4", "D5"):
        raise ValueError("unknown Bell receiver")
    homes = [panel("W5", lengths)[1],
             panel(receiver, lengths)[1] + check_phase(data_phase, lengths)]
    first = (earliest + pitch - 1) // pitch
    for k in range(first, first + lcm(*lengths)):
        if all((k + x) % n == 0 for x, n in zip(homes, lengths, strict=True)):
            return k * pitch
    raise ValueError("incompatible phases at aperture")


def seam_cycle():
    """Crossing CX endpoints by round, from the gate templates for the viewer.

    The join and split change initialization and readout only. Each edge
    is identified by the smaller x of its two endpoints. Its odd x is on W.
    """
    pitch = 16
    rows = []
    for t in range(2 * pitch):
        west = t >= pitch
        x = 2 * pitch - t if west else t
        plan = _plan(7, "vertical", (WEST if west else 0) + t % 2,
                     None, None, False, False)
        edges = set()
        for _, op, sites in plan.locations:
            if op != "CX":
                continue
            (y, a), (v, b) = sorted((j + t % 2, i + x) for i, j in sites)
            if y < pitch <= v:
                if (y, v, a % 2, abs(a - b)) != (15, 16, 1, 1):
                    raise ValueError("unexpected seam edge")
                edges.add(min(a, b))
        rows.append([x, sorted(edges)])
    return rows
