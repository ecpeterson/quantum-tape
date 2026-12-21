"""Packed native simulation of the Selub–Bhardwaj–Lake memory experiment.

The C++ kernel uses the split phase and younger-signal priority of
https://github.com/a7b/local-decoders/blob/main/phenomenological/surface_ca.py.
Width is d-1. A variable second axis permits an otherwise unchanged rule
on the rectangular check grid of a rotated patch.
"""

import ctypes as ct
import subprocess
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np


@lru_cache(maxsize=1)
def _native():
    with TemporaryDirectory() as temp:
        lib = Path(temp) / "stream.so"
        subprocess.run(
            [
                "c++",
                "-std=c++17",
                "-O3",
                "-shared",
                "-fPIC",
                "-pthread",
                str(Path(__file__).with_suffix(".cpp")),
                "-o",
                str(lib),
            ],
            check=True,
        )
        launch = ct.CDLL(str(lib)).stream_memory
    launch.argtypes = [ct.c_int] * 8 + [ct.c_void_p] * 2
    launch.restype = None
    return launch


def decode(phi, K=None, cleanout=None, *, threads=1, bottom="lake", gait="walk"):
    """Return (right_cut_parity, any_remaining_charge), both bool[shots].

    phi is binary [shots, rounds + 1, d - 1, height]. The last slice in
    time is the perfect closing comparison. It is supplied by the caller.

    bottom="lake" is the unmodified reference. "axes" changes the bottom
    stencil. "rotated" also drops the two duplicate signals at drift, and
    "clear" drops just those copies on a rectangular grid. "reports" and
    "spacetime" replace the two-tick layer with local cancellation on
    straight or physical temporal edges, respectively. For "spacetime",
    gait="walk" uses alternating Z taps starting down, "static" always
    down, and "cross" always up (walking X with reflected rows).
    """
    a = np.asarray(phi)
    if a.ndim != 4 or min(a.shape) < 1:
        raise ValueError("need a nonempty [shots,time,width,height] array")
    n, t, w, h = a.shape
    if w < 2 or w % 2:
        raise ValueError("need a positive even width d-1")
    if a.dtype.kind not in "biu" or (a.dtype.kind != "b" and (a.min() < 0 or a.max() > 1)):
        raise ValueError("detectors must be bits")
    if K is None:
        if w > 30:
            raise ValueError("specify K explicitly beyond d=31")
        K = 5 if w <= 24 else 6
    for v in (K, threads, cleanout if cleanout is not None else 0):
        if isinstance(v, (bool, np.bool_)) or not isinstance(v, (int, np.integer)):
            raise TypeError("K, cleanout, threads must be integers")
    if not 1 <= K <= 6 or not 1 <= threads <= 256:
        raise ValueError("K must be 1..6 and threads 1..256")
    if cleanout is None:
        cleanout = (1 << int(K)) - 2 + 30 * (w + 1)
    if cleanout < 0 or t + int(cleanout) >= 2**31 or (w + 2) * (h + 2) >= 2**31:
        raise ValueError("unsupported simulation dimensions")
    if gait not in ("static", "walk", "cross"):
        raise ValueError("unknown gait")
    modes = {
        "clear": -1,
        "lake": 0,
        "axes": 1,
        "rotated": 2,
        "reports": 3,
        "spacetime": 4 + ("static", "walk", "cross").index(gait),
    }
    if bottom not in modes:
        raise ValueError(f"unknown bottom rule {bottom!r}")
    if bottom != "lake" and (K < 2 or h != w // 2 + 1):
        raise ValueError("rotated rules need K>=2 and (d+1)/2 rows")
    if bottom in ("reports", "spacetime") and w < 4:
        raise ValueError("two-hop bottom requires d>=5")
    if bottom in ("reports", "spacetime") and w * h >= 2**31 // 5:
        raise ValueError("bottom-layer indices out of range")
    blocks = (n + 63) // 64
    bits = np.empty((blocks, t, w, h, 8), np.uint8)
    whole = n // 64
    if whole:
        b = a[: 64 * whole].reshape(whole, 64, t, w, h)
        bits[:whole] = np.packbits(b, axis=1, bitorder="little").transpose(0, 2, 3, 4, 1)
    if n % 64:
        tail = np.packbits(a[64 * whole :], axis=0, bitorder="little")
        bits[-1] = 0
        bits[-1, :, :, :, : len(tail)] = tail.transpose(1, 2, 3, 0)
    if not np.little_endian:
        bits.view(np.uint64).byteswap(inplace=True)
    out = np.empty((blocks, 2), dtype=np.uint64)
    _native()(
        w,
        h,
        K,
        modes[bottom],
        t,
        cleanout,
        blocks,
        min(threads, blocks),
        bits.ctypes.data,
        out.ctypes.data,
    )
    if not np.little_endian:
        out.byteswap(inplace=True)
    result = np.unpackbits(out.view(np.uint8).reshape(blocks, 2, 8), axis=2, bitorder="little")
    return tuple(result[:, i].reshape(-1)[:n].view(bool) for i in range(2))
