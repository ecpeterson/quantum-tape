"""Compile T and Y launches and destructive MY into stationary gate words.

Addresses within a site row are doubled x coordinates divided by two.
A physical round has six ordered layers. Parallel report commands are
addressed by site. The reports table restores the circuit's record order
for the local detector calculations, independent of the lab placement.
"""

import argparse
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from .walk_circuit import data_sites
from .walk_lake_sources import _launch, _stationary, rounds
from .walk_lake_y_read import readout

DEFAULT_ROM = Path("build/walk_lake_station.hex")
KINDS = ("T", "Y", "MY")
# Shared with the walking panels. CX and CZ use the direction from the
# endpoint issuing the command to the other endpoint, in NW NE SW SE order.
_SINGLE = {
    "I": 1,
    "R": 2,
    "RX": 3,
    "M": 4,
    "MX": 5,
    "RT": 14,
    "H": 15,
    "C_XYZ": 16,
    "C_ZYX": 17,
    "SQRT_X": 18,
    "SQRT_X_DAG": 19,
}


@dataclass(frozen=True)
class Station:
    gates: tuple[int, ...]
    # (round, layer, site) per physical measurement, in Stim record order.
    reports: tuple[tuple[int, int, int], ...]


def _pack(d, kind, lines, ids):
    pitch = 2 * (d + 1)
    width = 5 * pitch * (d + 1)
    coords = {value: point for point, value in ids.items()}
    if len(coords) != len(ids) or any(
        not (0 <= x < pitch and 0 <= y < pitch and x % 2 == y % 2)
        for x, y in coords.values()
    ):
        raise ValueError("invalid physical site map")
    slots = {q: y * (d + 1) + x // 2 for q, (x, y) in coords.items()}
    data = {ids[q] for q in data_sites(d)}
    live = data.copy() if kind == "MY" else set()
    result = [0] * rounds(d, "Y" if kind == "MY" else kind)
    reports = []
    t = -1
    seeds = 0
    commands = {}

    def finish():
        if t < 0:
            return
        if t >= 6 * len(result):
            raise ValueError("station overran its reservation")
        for q in live:
            commands.setdefault(q, _SINGLE["I"])
        word = sum(code << (5 * slots[q]) for q, code in commands.items())
        result[t // 6] |= word << (width * (t % 6))
        commands.clear()

    for line in lines:
        name, *targets = line.split()
        if name == "TICK":
            finish()
            t += 1
            continue
        if t < 0:
            raise ValueError("gate before first tick")
        qs = list(map(int, targets))
        if len(set(qs)) != len(qs) or not commands.keys().isdisjoint(qs):
            raise ValueError("simultaneous use of a station wire")
        if name in ("R", "RX", "RT"):
            if not live.isdisjoint(qs):
                raise ValueError("reset of live data")
            if name == "RT":
                if kind != "T" or t or qs != [ids[1, 1]]:
                    raise ValueError("misplaced raw T input")
                seeds += 1
            live.update(qs)
        elif not live.issuperset(qs):
            raise ValueError("station gate on a vacant site")
        elif name in ("M", "MX"):
            live.difference_update(qs)
            reports.extend((t // 6, t % 6, slots[q]) for q in qs)
        if name in ("CX", "CZ"):
            for a, b in zip(qs[::2], qs[1::2], strict=True):
                (x, y), (u, v) = coords[a], coords[b]
                if abs(x - u) != 1 or abs(y - v) != 1:
                    raise ValueError("nonlocal two-qubit gate")
                direction = 2 * int(v > y) + int(u > x)
                commands[a] = (6 if name == "CX" else 20) + direction
                commands[b] = (10 if name == "CX" else 20) + (3 - direction)
        elif name in _SINGLE:
            commands.update((q, _SINGLE[name]) for q in qs)
        else:
            raise ValueError(f"unknown station gate {name}")
    finish()
    if t + 1 != len(result) * 6 or seeds != int(kind == "T"):
        raise ValueError("incorrect station duration or injection count")
    if live != (set() if kind == "MY" else data):
        raise ValueError("incorrect station interface")
    return Station(tuple(result), tuple(reports))


@lru_cache(maxsize=12)
def station(d, kind):
    """Use the exact clean circuits, including the T seed before simulation."""
    reader = readout(d)
    if kind == "MY":
        lines = str(reader.body).splitlines()
    elif kind in ("T", "Y"):
        builder = _stationary if kind == "T" else _launch
        lines = builder(d, reader.ids)[0]
    else:
        raise ValueError("expected T, Y or MY")
    return _pack(d, kind, lines, reader.ids)


def write_rom(path=DEFAULT_ROM, d=7):
    """Write one 6-layer word per round, in T, Y, MY order."""
    rows = [word for kind in KINDS for word in station(d, kind).gates]
    width = 6 * 5 * 2 * (d + 1) ** 2
    if len(rows) != 5 * (d + 1) or max(rows).bit_length() > width:
        raise ValueError("bad station ROM dimensions")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(f"{row:0{width // 4}x}\n" for row in rows))
    return path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--d", type=int, default=7)
    parser.add_argument("-o", "--output", type=Path, default=DEFAULT_ROM)
    args = parser.parse_args()
    print(write_rom(args.output, args.d))
