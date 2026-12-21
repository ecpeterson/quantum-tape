"""Re-clock recorded quantum measurements onto four local detector links.

This is a measurement source for the testbench. The old acquisition files
list reports by circuit piece, losing their original spatial and time order.
Use the recorded circuit templates to recover that order. Only the raw
report bits cross each sector link. The device still has to identify,
join and decode the detectors using its own program and geometry.
"""

import argparse
from itertools import zip_longest
import json
from mmap import ACCESS_READ, mmap
from pathlib import Path

from .walk_pair_grid_image import NAMES, WORD, image

DOCS = Path(__file__).resolve().parents[1] / "docs"
LAP = 112
SECTORS = 4
COLUMNS = 14


def sensor_rows(templates, reports, *, rom=None):
    """Return raw 28-bit IDs by comparison and sector, including the final probe."""
    # One factory piece and one register piece per lap. After handoff,
    # INIT and NARROW run on successive laps alongside one two-lap FIX.
    consumer = bool(templates) and templates[-1] in ("FIX0", "FIX1")
    pairs, partial = divmod(len(templates) - (3 if consumer else 0), 2)
    if partial or pairs < 0 or (consumer and tuple(templates[-3:-1]) != ("INIT", "NARROW")):
        raise ValueError("incomplete two-ring schedule")
    origins = [lap * LAP for lap in range(pairs) for _ in range(2)]
    if consumer:
        origins.extend([pairs * LAP, (pairs + 1) * LAP, pairs * LAP])
    end = (pairs + 2 * consumer) * LAP
    rows = [[[] for _ in range(SECTORS)] for _ in range(end + 1)]
    path = image(7) if rom is None else Path(rom)
    with path.open("rb") as f, mmap(f.fileno(), 0, access=ACCESS_READ) as memory:

        def word(address):
            at = address * WORD
            if at + WORD > len(memory):
                raise ValueError("truncated detector image")
            return int.from_bytes(memory[at : at + WORD], "little")

        directory = [word(NAMES.index(name) + 1) for name in templates]
        for raw in reports:
            owner, local = divmod(raw, 1 << 20)
            if not 0 <= owner < min(256, len(directory)):
                raise ValueError(("unknown circuit piece", raw))
            desc = directory[owner]
            if not 1 <= local <= (desc >> 32 & 0xFFFFF):
                raise ValueError(("invalid local detector", raw))
            pos = word((desc & 0xFFFFFFFF) + 3 * (local - 1))
            dt, x = pos & 0xFFFF, pos >> 16 & 1023
            t = origins[owner] + dt
            if dt > (desc >> 52 & 0xFFFF) or t > end or x >= SECTORS * COLUMNS:
                raise ValueError(("invalid detector position", raw, t, x))
            # Keep repeated reports and both sides of every cut. Only the
            # hardware may decide which ones identify the same check.
            rows[t][x // COLUMNS].append(raw)
    return rows


def acquisition(row, text=None, *, rom=None):
    """Return fixture headers and the raw detector IDs on each simulated link."""
    if row["d"] != 7:
        raise ValueError("the four-link sensor layout requires distance seven")
    if text is None:
        text = (DOCS / "walk-pair-inputs" / (row["id"] + ".txt")).read_text()
    header, *words = text.splitlines()
    program, limit, policy, count = header.split()
    n = int(count)
    if not 0 <= n <= len(words):
        raise ValueError("invalid detector count")
    reports = [int(w, 16) for w in words[:n]]
    meters = [int(w, 16) for w in words[n:]]
    if any(m < 0 or m > 15 for m in meters):
        raise ValueError("invalid raw meter reading")
    rows = sensor_rows(row["rtl"]["machine"]["templates"], reports, rom=rom)
    if len(rows) != row["laps"] * LAP + 1:
        raise ValueError("inconsistent recorded lap count")

    taps = " ".join([str(len(meters)), *(f"{m:x}" for m in meters)])
    return f"{program} {limit} {policy}", taps, rows


def stimulus(row, text=None, *, rom=None):
    """Format a streaming bench fixture from one original machine input file."""
    # Counts and zero padding are file framing. Each tuple is a simultaneous
    # set of up to four valid reports, one per link. Time follows row order.
    command, taps, rows = acquisition(row, text, rom=rom)
    out = [command, taps]
    for links in rows:
        width = max(map(len, links))
        data = (f"{w:x}" for beat in zip_longest(*links, fillvalue=0) for w in beat)
        out.append(" ".join([str(width), *data]))
    return "\n".join(out) + "\n"


def main():
    runs = json.loads((DOCS / "walk-pair-rtl.json").read_text())["runs"]
    cases = {r["id"]: r for r in runs}
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=cases)
    parser.add_argument("--rom", type=Path, help="read a previously compiled geometry image")
    args = parser.parse_args()
    print(stimulus(cases[args.case], rom=args.rom), end="")


if __name__ == "__main__":
    main()
