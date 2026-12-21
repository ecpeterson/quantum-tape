"""Optional C++17 backend for the two-ring solver's count-arbitrated boxes.

Graph vertices use the tape's (block, local) order. Each shared check keeps
the earlier address. Only incidence and geometry enter the backend.
"""

import ctypes as ct
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

# Ordered, nonnegative 32-bit addresses. Reserve -1 for free ends.
# Keep in sync with the constants at the top of walk_pair_fast.cpp.
_SHIFT = 20


class _Block(ct.Structure):
    _fields_ = [(s, ct.c_int) for s in ("start", "dy", "size", "inputs", "outputs")] + [
        (s, ct.c_void_p) for s in ("pos", "offsets", "arcs", "prev", "next")
    ]


@lru_cache(maxsize=1)
def _library():
    cpp = Path(__file__).with_suffix(".cpp")
    root = cpp.parents[1] / "build" / "pair"
    root.mkdir(parents=True, exist_ok=True)
    path = root / f"fast-{sha256(cpp.read_bytes()).hexdigest()[:16]}.so"
    if not path.exists():
        with TemporaryDirectory(dir=root) as temp:
            out = Path(temp) / path.name
            subprocess.run(
                ["c++", "-std=c++17", "-O3", "-fPIC", "-shared", str(cpp), "-o", str(out)],
                check=True,
            )
            out.replace(path)
    solve = ct.CDLL(str(path)).solve
    num, ptr = ct.c_int, ct.c_void_p
    solve.argtypes = [ct.POINTER(_Block), num, num, num, ptr, num, ptr, num, ptr, ptr]
    solve.restype = num
    return solve


def _geometry(piece, width, period):
    """Immutable CSR lists in the same order as Boxes.adj, cached per template."""
    cached = getattr(piece, "_fast_geometry", None)
    if cached is not None and cached[0] == (width, period):
        return cached[1]
    size = len(piece.pos)
    if size > 1 << _SHIFT or len(piece.inputs) + len(piece.outputs) > size:
        raise ValueError("unsupported template size")
    pos = np.array(piece.pos, dtype=np.int32)
    if pos.shape != (size, 3):
        raise ValueError("invalid template coordinates")
    pos[:, 1] = pos[:, 1] * period // width
    if pos.min() < 0 or pos[:, 1].max() >= period:
        raise ValueError("invalid fast decoder coordinates")
    degree = np.fromiter((len(piece.adj.get(i, ())) for i in range(size)), np.int32, count=size)
    offsets = np.empty(size + 1, dtype=np.int32)
    offsets[0] = 0
    degree.cumsum(out=offsets[1:])
    arcs = np.fromiter(
        (
            (-1 if u is None else u, piece.edges[k].label)
            for i in range(size)
            for u, k in piece.adj.get(i, ())
        ),
        dtype=(np.int32, 2),
        count=int(offsets[-1]),
    )
    if arcs.size and (arcs[:, 0].min() < -1 or arcs[:, 0].max() >= size):
        raise ValueError("invalid incidence")
    result = (pos, offsets, arcs)
    piece._fast_geometry = (width, period), result
    return result


def _pack(v):
    return (v[0] << _SHIFT) + v[1]


def decode(tape, remaining, through=None):
    """Solve a filtered prefix, returning (repair word, pending cells, win counts).

    Input hits are already canonicalized and truncated by Tape.solve.
    The reachability searches apply the same cutoff to graph edges.
    """
    previous = 1
    for radius in tape.scales:
        b = radius // 2
        if b < 1 or radius % 2 or b % previous or tape.period % b or tape.period < 4 * radius:
            raise ValueError("invalid box scale")
        previous = b
    hits = set(remaining)
    if not hits:
        return 0, 0, (0,)
    n = len(tape.blocks)
    if n > 1 << (31 - _SHIFT):
        raise ValueError("too many blocks")
    cut = (1 << 31) - 1 if through is None else int(through)
    for b, i in hits:
        if not (0 <= b < n and 0 <= i < len(tape.blocks[b].piece.pos)) or tape.raw((b, i))[0] > cut:
            raise ValueError("hit outside decoder prefix")
    blocks = (_Block * n)()
    arrays = []  # Keep the buffers passed by address alive through the native call.
    for b, entry in enumerate(tape.blocks):
        p = entry.piece
        pos, off, arcs = _geometry(p, tape.width, tape.period)
        prev = np.fromiter(map(_pack, entry.ids), np.int32, count=len(p.inputs))
        stop = len(pos)
        nxt = np.fromiter(
            (
                _pack(tape.next[b, i]) if (b, i) in tape.next else -1
                for i in range(stop - len(p.outputs), stop)
            ),
            np.int32,
            count=len(p.outputs),
        )
        arrays.extend((pos, off, arcs, prev, nxt))
        blocks[b] = _Block(
            entry.start,
            entry.dy,
            stop,
            len(prev),
            len(nxt),
            pos.ctypes.data,
            off.ctypes.data,
            arcs.ctypes.data,
            prev.ctypes.data,
            nxt.ctypes.data,
        )
    raw = np.fromiter(map(_pack, hits), np.int32, count=len(hits))
    scales = np.array(tape.scales, dtype=np.int32)
    words = np.zeros(n, dtype=np.int32)
    winners = np.full(len(scales), -1, dtype=np.int32)
    pending = _library()(
        blocks,
        n,
        tape.period,
        cut,
        raw.ctypes.data,
        len(raw),
        scales.ctypes.data,
        len(scales),
        words.ctypes.data,
        winners.ctypes.data,
    )
    if pending < 0:
        raise RuntimeError("box solver failed")
    return (
        sum(int(w) << (14 * i) for i, w in enumerate(words)),
        pending,
        tuple(int(k) for k in winners if k >= 0),
    )
