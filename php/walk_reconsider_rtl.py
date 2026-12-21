"""Compile the radius-three decoder's static graph for all resident branches.

The decoder determines occupancy, priority, reciprocity and every match
from measured comparisons. This pass has no recording or shot input.
"""

import argparse
import json
from collections import defaultdict
from pathlib import Path

import numpy as np

from .walk_dual_rtl import _keys, _number
from .walk_reconsider import LocalTable

ROOT = Path(__file__).resolve().parents[1]
LANES = 16
STRIDE = 512


def _sites(g):
    """Yield row descriptors. A route has a signed row offset, slot, gain and two masks."""
    raw = np.empty((g.links, 5), np.int32)
    nlabels = g.fn.arcs(g.ptr, raw.ctypes.data)
    labels = np.empty((nlabels, 5), np.uint64)
    boundary = np.empty(g.size, np.int32)
    g.fn.masks(g.ptr, labels.ctypes.data, boundary.ctypes.data)
    if labels[:, 1:].any() or int(labels[:, 0].max()) >= 1 << 28:
        raise ValueError("mask overflow")
    labels = labels[:, 0]
    links = raw[(raw[:, 0] < g.end) & (raw[:, 1] < g.end)]
    rows = np.repeat(np.arange(len(g.cuts) - 1, dtype=np.int32), np.diff(g.cuts))
    a, b, gain, _, tag = links.T
    delta = rows[b] - rows[a]
    if abs(delta).max() > 7 or np.diff(g.cuts).max() > STRIDE or gain.min() <= 0:
        raise ValueError("invalid relative address or gain")
    # Zero gain marks padding. Targets are relative to the source row.
    target = ((delta & 15) * STRIDE + b - g.cuts[rows[b]]).astype(np.uint64)
    data = (labels[tag] << 25) | (gain.astype(np.uint64) << 13) | target
    offsets = np.cumsum(np.bincount(a, minlength=g.end))
    start = 0
    for t, end in enumerate(g.cuts[1:]):
        row = []
        for u in range(g.cuts[t], end):
            stop = offsets[u]
            row.append((int(labels[boundary[u]]), data[start:stop].tobytes()))
            start = stop
        yield tuple(row)


def lower(target, d=7):
    target = Path(target)
    target.mkdir(parents=True, exist_ok=True)
    if d not in (5, 7):
        raise ValueError("choose distance 5 or 7")
    w = 7 * (2 * d + 2)
    rows = {}
    streams = {}
    desc = []
    base = []
    programs = defaultdict(list)
    peak = count = 0
    with (target / "routes.hex").open("w") as routes:
        for key, following in _keys():
            g = LocalTable(d, key, following, None, 3, 8, "bounded")
            table = []
            for row in _sites(g):
                if row not in rows:
                    rows[row] = len(desc)
                    for exit_mask, word in row:
                        if word not in streams:
                            links = np.frombuffer(word, np.uint64)
                            n = len(links)
                            peak = max(peak, n)
                            streams[word] = (count, n)
                            for offset in range(0, n, LANES):
                                line = 0
                                for x in reversed(links[offset : offset + LANES].tolist()):
                                    line = (line << 53) | x
                                routes.write(f"{line:x}\n")
                                count += 1
                        pc, n = streams[word]
                        desc.append((exit_mask << 32) | (n << 24) | pc)
                table.append(rows[row])
            programs[_number(key)].append((_number(following), len(base), table))
            base.extend(table)
            del g
    if len(desc) >= 1 << 20 or count >= 1 << 24 or peak > 255 or len(base) >= 4096:
        raise ValueError("ROM address overflow")
    cases = []
    for op, options in programs.items():
        # Before dispatch the successor can be unknown. Neither a hit
        # nor its routes depend on the branch over this common prefix.
        first = options[0]
        for _, _, table in options[1:]:
            if table[: w // 2] != first[2][: w // 2]:
                raise ValueError("premature branch dependence")
        cases.append(f"6'd{op}: begin")
        if len(options) == 1:
            cases.append(f"  chart=12'd{first[1]};")
        else:
            cases.append(f"  if (early) chart=12'd{first[1]}; else case (dest)")
            cases.extend(f"    6'd{after}: chart=12'd{start};" for after, start, _ in options)
            cases.append("    default: chart=12'hfff; endcase")
        cases.append("end")
    for filename, vals in [("rows", base), ("sites", desc)]:
        (target / f"{filename}.hex").write_text("".join(f"{n:x}\n" for n in vals))
    meta = dict(
        d=d,
        lanes=LANES,
        joins=sum(map(len, programs.values())),
        opcodes=len(programs),
        rows=len(base),
        unique_rows=len(rows),
        sites=len(desc),
        unique_lists=len(streams),
        lines=count,
        route_bits=53,
        fan=peak,
        rom_bits=20 * len(base) + 60 * len(desc) + count * 53 * LANES,
    )
    (target / "rom.json").write_text(json.dumps(meta, indent=2) + "\n")
    (target / "chart.txt").write_text("\n".join(cases))
    return meta


def emit(target):
    target = Path(target)
    meta = json.loads((target / "rom.json").read_text())
    code = (ROOT / "rtl/walk_reconsider.sv.in").read_text()
    for k in ("d", "lanes", "rows", "sites", "lines"):
        code = code.replace(f"@{k.upper()}@", str(meta[k]))
    (target / "decoder.sv").write_text(code.replace("@CHART@", (target / "chart.txt").read_text()))
    return meta


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=ROOT / "build/walk-rtl/reconsider7")
    p.add_argument("-d", type=int, choices=(5, 7), default=7)
    p.add_argument("--emit-only", action="store_true")
    args = p.parse_args()
    if not args.emit_only:
        lower(args.out, args.d)
    print(json.dumps(emit(args.out), indent=2))
