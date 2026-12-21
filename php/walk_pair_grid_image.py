"""Build one read-only local geometry image for all two-ring schedules.

Each address selects a 128-bit little-endian word. Word zero is padding.
Template codes and local vertex IDs start at one. The directory and all
page pointers use absolute word addresses. This compiler takes a distance
and circuit templates only. The RTL binds local IDs to the current job.
"""

from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

from .walk_pair_cover import NAMES
from .walk_pair_parts import _path, part

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build" / "pair" / "grid"
WORD = 16


def _words(count):
    return np.zeros((count, 2), dtype="<u8")


def _write_page(stream, records, lane, counts, rows):
    """Each detector has one position word, four 32-bit pointers and four 16-bit lengths."""
    base = stream.tell() // WORD
    if len(rows) != counts.sum() or len(counts) != len(records):
        raise ValueError("inconsistent geometry page")
    if counts.max() >= 1 << 16 or base + len(rows) >= 1 << 32:
        raise ValueError("geometry page overflow")
    offsets = base + np.cumsum(counts, dtype=np.uint64) - counts.astype(np.uint64)
    records[:, 1, lane // 2] |= offsets << (32 * (lane % 2))
    records[:, 2, 0] |= counts.astype(np.uint64) << (16 * lane)
    rows.tofile(stream)


def _channels(stream, records, piece, times):
    book = piece.pages
    n = len(records)
    counts = np.diff(np.asarray(book.offsets, dtype=np.int64)) // book.entry.size
    raw = np.frombuffer(book.data, dtype="<u2").reshape(-1, 4)
    anchors = np.repeat(np.arange(1, n + 1, dtype=np.uint32), counts)
    if np.any(raw[:, :3] >= anchors[:, None]) or np.any(raw[:, 3] >= 1 << 14):
        raise ValueError("invalid physical row")
    # Restore the ordered tuple, with the anchor immediately after the
    # nonzero backward differences and zero fill through field four.
    support = np.zeros((len(raw), 4), dtype=np.uint32)
    support[:, :3] = np.where(raw[:, :3], anchors[:, None] - raw[:, :3], 0)
    support[np.arange(len(raw)), np.count_nonzero(raw[:, :3], axis=1)] = anchors
    rows = _words(len(raw))
    for i in range(4):
        rows[:, 0] |= support[:, i].astype(np.uint64) << (20 * i)
    rows[:, 1] = (support[:, 3] >> 4) | (raw[:, 3].astype(np.uint64) << 16)
    rows[:, 1] |= times[anchors - 1] << 30
    _write_page(stream, records, 0, counts, rows)

    # Stable endpoint order preserves the physical tie order of the
    # original book even when the same support has different labels.
    index, column = np.nonzero(support)
    endpoints = support[index, column]
    permutation = np.argsort(endpoints, kind="stable")
    index = index[permutation]
    endpoints = endpoints[permutation]
    del permutation, column
    counts = np.bincount(endpoints, minlength=n + 1)[1:]
    _write_page(stream, records, 1, counts, rows[index])
    del rows

    # For every vertex list the union of supports containing it, plus
    # itself. Group batches on vertex boundaries to limit temporary space.
    offsets = np.r_[0, np.cumsum(counts)]
    groups = []
    for a in range(0, n, 4096):
        b = min(n, a + 4096)
        span = slice(offsets[a], offsets[b])
        u = endpoints[span].astype(np.uint64)
        keys = (u[:, None] << 20) | support[index[span]]
        singleton = np.arange(a + 1, b + 1, dtype=np.uint64)
        pairs = np.unique(np.r_[keys.ravel(), (singleton << 20) | singleton])
        groups.append(pairs[(pairs & 0xFFFFF) != 0])
    pairs = np.concatenate(groups)
    counts = np.bincount((pairs >> 20).astype(np.int64), minlength=n + 1)[1:]
    possible = _words(len(pairs))
    possible[:, 0] = pairs & 0xFFFFF
    _write_page(stream, records, 2, counts, possible)


def _template(stream, piece):
    n = len(piece.pos)
    rows = piece.rows
    t, x, y = np.asarray(piece.pos, dtype=np.uint64).T
    inc, out = len(piece.inputs), len(piece.outputs)
    if not (0 < n < (1 << 20) - 1 and max(inc, out, rows) < 65536):
        raise ValueError("template dimensions")
    if np.any(t[1:] < t[:-1]) or t[-1] > rows or max(x.max(), y.max()) >= 1024:
        raise ValueError("unsupported time order or coordinate range")
    time_base = stream.tell() // WORD
    if time_base >= 1 << 28:
        raise ValueError("time index overflow")
    times = _words(rows + 2)
    times[:, 0] = 1 + np.searchsorted(t, np.arange(rows + 2, dtype=np.uint64))
    times.tofile(stream)

    base = stream.tell() // WORD
    records = np.zeros((n, 3, 2), dtype="<u8")
    records[:, 0, 0] = t | x << 16 | y << 26
    for start, centers in ((0, piece.inputs), (n - out, piece.outputs)):
        if centers:
            xx, yy = np.asarray(centers, dtype=np.uint64).T
            if max(xx.max(), yy.max()) >= 1024:
                raise ValueError("port coordinate overflow")
            records[start : start + len(centers), 0, 0] |= xx << 36 | yy << 46
    stream.seek((base + n * 3) * WORD)
    _channels(stream, records, piece, t)

    # Preserve local order including repeated edges and open endpoints.
    adj = [piece.adj.get(i, ()) for i in range(n)]
    counts = np.fromiter(map(len, adj), dtype=np.int64, count=n)
    labels = [e.label << 20 for e in piece.edges]
    if labels and not (0 <= min(labels) and max(labels) < 1 << 34):
        raise ValueError("elementary label overflow")
    arcs = _words(counts.sum())
    arcs[:, 0] = np.fromiter(
        (labels[e] | (v + 1 if v is not None else 0) for group in adj for v, e in group),
        dtype=np.uint64,
        count=len(arcs),
    )
    _write_page(stream, records, 3, counts, arcs)
    stop = stream.tell()
    stream.seek(base * WORD)
    records.tofile(stream)
    stream.seek(stop)
    return base | n << 32 | rows << 52 | inc << 68 | out << 84 | time_base << 100


def compile_image(path, pieces):
    """Write the directory followed by each piece's separate static tables."""
    with Path(path).open("wb") as stream:
        stream.seek((1 + len(pieces)) * WORD)
        header = [0]
        for piece in pieces:
            header.append(_template(stream, piece))
        stream.seek(0)
        for word in header:
            stream.write(word.to_bytes(WORD, "little"))


@lru_cache(maxsize=4)
def image(d):
    """Cache by the circuit compiler inputs and the image format."""
    digest = sha256(Path(__file__).read_bytes())
    digest.update(repr(NAMES).encode())
    for path in sorted(Path(__file__).parent.glob("walk_teleport*.py")):
        digest.update(path.read_bytes())
    for name in ("PORT", "CX", "FIX0", "FIX1"):
        digest.update(_path(d, name).name.encode())
    path = BUILD / f"grid-{d}-{digest.hexdigest()[:16]}.bin"
    if not path.exists():
        BUILD.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=BUILD) as tmp:
            target = Path(tmp) / path.name
            compile_image(target, [part(d, name) for name in NAMES])
            target.replace(path)
    return path


@lru_cache(maxsize=1)
def plugin():
    """Icarus wrapper for a flat 128-bit memory backed by a mapped file."""
    source = ROOT / "tests" / "walk_pair_grid_rom.c"
    digest = sha256(source.read_bytes()).hexdigest()[:16]
    dest = BUILD / digest / (source.stem + ".vpi")
    if not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=dest.parent) as tmp:
            subprocess.run(
                ["iverilog-vpi", str(source)], cwd=tmp, stdout=subprocess.PIPE, check=True
            )
            (Path(tmp) / dest.name).replace(dest)
    return dest


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-d", type=int, default=7)
    args = parser.parse_args()
    rom = image(args.d)
    print(rom, rom.stat().st_size, "bytes")
