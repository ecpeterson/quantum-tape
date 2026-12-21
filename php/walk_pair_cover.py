"""Audit isolated physical signatures against the first scale of Boxes.

Run python -m php.walk_pair_cover. The audit asks only whether at least one
4x4x4 core can absorb all hits. A physical sign may differ from the chosen
forest sign. No graph path is borrowed from a neighboring piece.
"""

import ctypes as ct
from functools import lru_cache
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
import stim

from .walk_box_decoder import Boxes, Summary

NAMES = (
    "CHECK",
    "CX",
    "DUMP",
    "DUMP+NARROW",
    "FIX0",
    "FIX1",
    "INIT",
    "NARROW",
    "PORT",
    "REJECT",
    "S",
    "S+NARROW",
    "T+Y",
    "WAIT",
    "WAIT_OUT",
)


@lru_cache(maxsize=1)
def _library():
    cpp = Path(__file__).with_suffix(".cpp")
    root = cpp.parents[1] / "build" / "pair"
    root.mkdir(parents=True, exist_ok=True)
    path = root / f"cover-{sha256(cpp.read_bytes()).hexdigest()[:16]}.so"
    if not path.exists():
        with TemporaryDirectory(dir=root) as temp:
            out = Path(temp) / path.name
            subprocess.run(
                ["c++", "-std=c++17", "-O3", "-fPIC", "-shared", str(cpp), "-o", str(out)],
                check=True,
            )
            out.replace(path)
    fn = ct.CDLL(str(path)).cover
    num, ptr = ct.c_int, ct.c_void_p
    fn.argtypes = [num, num, ptr, num, ptr, num, ptr, ptr]
    fn.restype = num
    return fn


def _check(d, piece):
    from .walk_pair_graph import Tape

    tape = Tape(d)
    pos = np.array(piece.pos, dtype=np.int32)
    pos[:, 1] = pos[:, 1] * tape.period // tape.width
    edges = np.asarray([(min(e.detectors), max(e.detectors)) for e in piece.edges], dtype=np.int32)
    # Expand the three backward offsets and the anchor into a sorted ID row.
    pages = piece.pages
    records = np.frombuffer(pages.data, dtype="<u2").reshape(-1, 4)
    counts = np.diff(np.asarray(pages.offsets)) // pages.entry.size
    anchors = np.repeat(np.arange(len(pos), dtype=np.int32), counts)
    rows = np.empty(records.shape, dtype=np.int32)
    rows[:, :3] = anchors[:, None] - records[:, :3]
    rows[:, 3] = anchors
    rows[:, 1:][rows[:, 1:] == rows[:, :-1]] = -1
    codes = np.empty(len(rows), dtype=np.uint8)
    if _library()(
        len(pos),
        tape.period,
        pos.ctypes.data,
        len(edges),
        edges.ctypes.data,
        len(rows),
        rows.ctypes.data,
        codes.ctypes.data,
    ):
        raise ValueError("invalid incidence or physical signature")
    return pos, tape.period, rows, codes


def _exceptions(rows, codes):
    return {tuple(map(int, row[row >= 0])) for row in rows[codes == 255]}


def uncovered(d, piece):
    """Local physical hit tuples with no single feasible radius-2 core."""
    key = "_uncovered_d" + str(d)
    if not hasattr(piece, key):
        _, _, rows, codes = _check(d, piece)
        setattr(piece, key, _exceptions(rows, codes))
    return getattr(piece, key)


def _verify(piece, pos, period, rows, codes):
    """Recheck every miss and a deterministic sample of witnesses in Python."""
    boxes = Boxes(pos.tolist(), piece.edges, period=period)
    sample = np.flatnonzero(codes != 255)
    sample = sample[:: max(1, len(sample) // 64)]
    for i in [*sample, *np.flatnonzero(codes == 255)]:
        hits = tuple(map(int, rows[i][rows[i] >= 0]))
        if not any(hits == g for g, _ in piece.pages[hits[-1]]):
            raise AssertionError("incorrect physical signature expansion")
        anchor = boxes.pos[hits[-1]]
        code = int(codes[i])
        offsets = (
            product(range(4), repeat=3) if code == 255 else [(code >> 4, code >> 2 & 3, code & 3)]
        )
        valid = False
        for offset in offsets:
            lo = tuple(x - r for x, r in zip(anchor, offset))
            if all(boxes._box(lo, 4)(v) for v in hits):
                source = Summary(frozenset(hits))
                if boxes._route(source, lo, 4, 0, True) is not None:
                    valid = True
                    break
        if valid != (code != 255):
            raise AssertionError((piece.name, hits, code))
    return len(sample)


def audit(d, name):
    from .walk_pair_parts import part

    piece = part(d, name)
    pos, period, rows, codes = _check(d, piece)
    checked = _verify(piece, pos, period, rows, codes)
    sizes = np.count_nonzero(rows >= 0, axis=1)
    # Unwrap the seam relative to the first detector, within one half-period.
    raw = np.asarray(piece.pos, dtype=np.int32)
    width = 7 * (d + 1)
    raw_diameter = 0
    diameter = np.empty(len(rows), dtype=np.int32)
    time_span = np.empty(len(rows), dtype=np.int32)
    for start in range(0, len(rows), 65536):
        chunk = rows[start : start + 65536]
        ids = np.where(chunk >= 0, chunk, chunk[:, :1])
        sites = pos[ids]
        sites[:, :, 1] = (sites[:, :, 1] - sites[:, :1, 1] + period // 2) % period
        extent = np.ptp(sites, axis=1)
        diameter[start : start + len(chunk)] = extent.max(axis=1)
        time_span[start : start + len(chunk)] = extent[:, 0]
        sites = raw[ids]
        sites[:, :, 1] = (sites[:, :, 1] - sites[:, :1, 1] + width // 2) % width
        raw_diameter = max(raw_diameter, int(np.ptp(sites, axis=1).max()))
    misses = sorted(_exceptions(rows, codes))
    first = [min(piece.pos[i][0] for i in hits) for hits in misses]
    return dict(
        template=name,
        period=period,
        signatures=len(rows),
        arity=np.bincount(sizes, minlength=5)[1:].tolist(),
        diameter=np.bincount(diameter, minlength=4).tolist(),
        max_raw_diameter=raw_diameter,
        max_time_span=int(time_span.max()),
        uncovered_diameter=np.bincount(diameter[codes == 255], minlength=4).tolist(),
        uncovered_at_entry=first.count(0),
        uncovered=misses,
        verified_witnesses=checked,
    )


def main():
    result = dict(stim=stim.__version__, core_side=4, distances={})
    for d in (3, 5, 7):
        rows = [audit(d, name) for name in NAMES]
        count = sum(r["signatures"] for r in rows)
        exceptions = sum(len(r["uncovered"]) for r in rows)
        print(d, count, exceptions, flush=True)
        result["distances"][d] = dict(signatures=count, uncovered=exceptions, templates=rows)
    out = Path(__file__).resolve().parents[1] / "docs" / "walk-pair-cover.json"
    out.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
