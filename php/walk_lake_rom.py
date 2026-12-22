"""Compile the installed Lake operations into the two-lane RTL layer ROM."""

import argparse
from pathlib import Path

from .walk_lake_machine import columns, fold_rows, steps
from .walk_lake_program import H4, ROUTES, Measure, Readout

# Directory addresses shared with walk_lake_layers.sv. The data lane uses
# addresses 13..43 for the linear routes, 44..45 for the dock, 46 for H4
# and 47 for the readout template. Address 48 transfers the state from
# the port. Address 49 reads then prepares a wire selected at issue.
# PAR0 and PAR1 at 50 and 51 share the first three layers.
# DIR0 and DIR1 at 52 and 53 share two ZZ layers.
FACTORY = (
    "INIT",
    "NARROW",
    "T+Y",
    "S+NARROW",
    "DUMP+NARROW",
    "S",
    "DUMP",
    "CHECK",
    "WAIT_OUT",
    "PORT",
    "REJECT",
    "HOLD",
    "INIT+NARROW",
)
DATA = (
    "WAIT",
    *ROUTES[1:],
    "FIX0",
    "FIX1",
    H4,
    Readout(),
    "TAKE",
    Measure(0),
    "PAR0",
    "PAR1",
    "DIR0",
    "DIR1",
)
DEFAULT_ROM = Path("build/walk_lake_layers.hex")


def _slot(q):
    return 7 * "FWDV".index(q[0]) + int(q[1])


def _rows(name, *, packed=False):
    if packed and name == "INIT+NARROW":
        name = "INIT"  # Keep directory ID 12 for the outgoing live packet.
    if name == "INIT+NARROW":
        layers = steps("INIT") + [[], []] + steps("NARROW")
        name = "NARROW"  # INIT has no meters
    else:
        layers = steps(name, packed=packed)
    masks = iter(columns(name, packed=packed)[0])
    folded = fold_rows(name, layers) if packed else set()
    for index, layer in enumerate(layers):
        if len(layer) > 5:
            raise ValueError("too many operations on one lane")
        # count[2:0], kind[4:3], 5 x {basis,b,a} then 5 x packet column.
        # Bit 135 lies above the five meter columns. Both halves carry it.
        row = len(layer) | (int(index in folded) << 135)
        for i, (kind, basis, a, *rest) in enumerate(layer):
            if kind != layer[0][0]:
                raise ValueError("mixed layer kinds")
            row |= ("prep", "join", "read").index(kind) << 3
            b = _slot(rest[0]) if rest else 0
            op = "ZXTY".index(basis) << 10 | b << 5 | _slot(a)
            row |= op << (5 + 12 * i)
            if kind != "prep":
                mask = next(masks)
                if mask >= 1 << (14 if name in FACTORY else 11):
                    raise ValueError("packet column out of range")
                row |= mask << (65 + 14 * i)
        yield row
    if next(masks, None) is not None:
        raise ValueError("unassigned measurement column")


def write_rom(path=DEFAULT_ROM, *, packed=False):
    """Write a fixed 1024 x 136 ROM with a {length[5:0], offset[9:0]} directory."""
    names = FACTORY + DATA
    rom = [0] * len(names)
    for i, name in enumerate(names):
        rows = list(_rows(name, packed=packed))
        if len(rows) >= 64 or len(rom) + len(rows) > 1024:
            raise ValueError("layer ROM overflow")
        if name in ("FIX0", "PAR0"):
            common = rows[:3]
        if name in ("FIX1", "PAR1") and common != rows[:3]:
            raise ValueError("dock continuations must share their first three layers")
        rom[i] = len(rows) << 10 | len(rom)
        rom.extend(rows)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(f"{row:034x}\n" for row in rom + [0] * (1024 - len(rom))))
    return path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-o", "--output", type=Path, default=DEFAULT_ROM)
    parser.add_argument("--packed", action="store_true",
                        help="install fast/short layers for WALK_LAKE_FAST")
    args = parser.parse_args()
    print(write_rom(args.output, packed=args.packed))
