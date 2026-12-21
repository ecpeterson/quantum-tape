"""Distance-seven local detector wiring for the two-ring streaming replay.

The immutable tables convert sector wires to one-based template detector
indices. They are compiled without a schedule or a shot. The separate
fixture converter uses the recorded circuit only to drive the simulated
quantum outputs. Each link presents a fixed 256-bit bitmap per comparison.
No detector numbers or active-line counts travel on these links.
"""

import argparse
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from .walk_pair_grid_image import NAMES, image
from .walk_pair_sensors import COLUMNS, DOCS, LAP, SECTORS, acquisition

SLOTS = 256


@lru_cache(maxsize=1)
def _tables(rom):
    """Direct wiring and its testbench-only inverse, in local ID order."""
    grid = np.memmap(rom, mode="r", dtype="<u8").reshape(-1, 2)
    # address = {template[3:0], local_time[7:0], slot[7:0]}. Unwired
    # positions read zero. Big endian permits direct byte-to-hex conversion.
    ids = np.zeros((SECTORS, 16, 256, SLOTS), dtype=">u2")
    inverse = {}
    for code, name in enumerate(NAMES, start=1):
        desc = int(grid[code, 0])
        base, n = desc & 0xFFFFFFFF, desc >> 32 & 0xFFFFF
        if not 1 <= n < 65536:
            raise ValueError(("local detector width", name, n))
        coords = grid[base : base + 3 * n : 3, 0]
        dt = (coords & 0xFFFF).astype(np.int64)
        sector = ((coords >> 16 & 1023) // COLUMNS).astype(np.int64)
        if len(coords) != n or max(dt) > 2 * LAP or max(sector) >= SECTORS:
            raise ValueError(("detector outside sector grid", name))
        link = dt * SECTORS + sector
        counts = np.bincount(link)
        if counts.max() > SLOTS:
            raise ValueError(("sector slot overflow", name, counts.max()))
        # Stable sorting assigns slots in ascending local ID order, even
        # if two different detectors have identical physical coordinates.
        order = np.argsort(link, kind="stable")
        slot = np.empty(n, dtype=np.uint8)
        slot[order] = np.arange(n) - (counts.cumsum() - counts)[link[order]]
        ids[sector, code, dt, slot] = np.arange(1, n + 1)
        inverse[code] = slot

    # The data register's S choice is determined at offset 56 or 64.
    # Its measuring circuit must have identical wires before the choice.
    a, b = (NAMES.index(f"FIX{i}") + 1 for i in (0, 1))
    if not np.array_equal(ids[:, a, :65], ids[:, b, :65]):
        raise ValueError("branch-dependent sensor map before S selection")
    return ids, inverse


def wiring():
    """Compile four fixed $readmemh files for all shots of the machine."""
    rom = image(7)
    digest = sha256(Path(__file__).read_bytes() + rom.name.encode()).hexdigest()[:16]
    target = rom.parent / ("wiring-" + digest)
    if not target.exists():
        ids, _ = _tables(rom)
        with TemporaryDirectory(dir=rom.parent) as tmp:
            bundle = Path(tmp) / "wiring"
            bundle.mkdir()
            for s in range(SECTORS):
                (bundle / f"sector{s}.hex").write_text(ids[s].tobytes().hex("\n", 2) + "\n")
            bundle.rename(target)
    return target


def _ports(templates, count):
    """Map (comparison, circuit piece) to one of the four physical buses."""
    if templates[-1] in ("FIX0", "FIX1"):
        tail = len(templates) - 3
    else:
        tail = len(templates)
    laps = [(i, i + 1) for i in range(0, tail, 2)]
    if tail < len(templates):
        laps.extend([(tail, tail + 2), (tail + 1, tail + 2)])
    if len(laps) * LAP + 1 != count:
        raise ValueError("incorrect number of sensor rows")
    for t in range(count):
        lap, dt = divmod(t, LAP)
        ports = {}
        if lap and dt == 0:
            for bus, owner in enumerate(laps[lap - 1]):
                ports[owner] = bus
        if lap < len(laps):
            for bus, owner in enumerate(laps[lap], 2):
                # FIX spans two laps. During lap two its dt=112 reports
                # use only the current computer bus, even at the boundary.
                ports[owner] = bus
        yield ports


def stimulus(row, text=None, *, rom=None):
    """Encode each comparison as 4 buses × 4 sectors × 256 detector wires.

    Bus order is previous factory, previous computer, current factory,
    current computer. Sectors run 0..3 within a bus. Bit 0 is the smallest
    local address on the link. Both halves of a joined check can fire.
    """
    rom = image(7) if rom is None else Path(rom)
    command, taps, rows = acquisition(row, text, rom=rom)
    templates = row["rtl"]["machine"]["templates"]
    codes = [NAMES.index(name) + 1 for name in templates]
    _, inverse = _tables(rom)
    out = [command, taps]
    for ports, links in zip(_ports(templates, len(rows)), rows, strict=True):
        groups = [0] * (4 * SECTORS)
        for sector, reports in enumerate(links):
            for raw in reports:
                owner, local = divmod(raw, 1 << 20)
                index = ports[owner] * SECTORS + sector
                bit = 1 << int(inverse[codes[owner]][local - 1])
                if groups[index] & bit:
                    raise ValueError(("duplicate report on one detector wire", raw))
                groups[index] |= bit
        out.append(" ".join(f"{group:064x}" for group in groups))
    return "\n".join(out) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", nargs="?", help="emit a testbench fixture instead of the ROM path")
    args = parser.parse_args()
    if args.case is None:
        print(wiring())
    else:
        runs = json.loads((DOCS / "walk-pair-rtl.json").read_text())["runs"]
        cases = {r["id"]: r for r in runs}
        if args.case not in cases:
            parser.error("expected one of " + ", ".join(cases))
        print(stimulus(cases[args.case]), end="")


if __name__ == "__main__":
    main()
