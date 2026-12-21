"""A bounded-range auction between nearby detection events.

The costs below come from a compiled detector graph. Neither the reference
matcher nor the simulator's error labels participate in the run-time rule.
"""

import ctypes as ct
import subprocess
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from .walk_graph import SeedOverride
from .walk_noisy import Machine


@lru_cache(maxsize=2)
def _native(ports=8):
    if ports not in (8, 16):
        raise ValueError("choose eight or sixteen ports")
    # The shared library is an acceleration of finite cell operations,
    # built once in a process-private directory. It stores no shots.
    src = Path(__file__).with_suffix(".cpp")
    with TemporaryDirectory() as tmp:
        lib = Path(tmp) / "offers.so"
        subprocess.run(
            [
                "c++",
                "-std=c++17",
                f"-DOFFER_PORTS={ports}",
                "-O3",
                "-shared",
                "-fPIC",
                str(src),
                "-o",
                str(lib),
            ],
            check=True,
        )
        n = ct.CDLL(str(lib))
    i, p = ct.c_int, ct.c_void_p
    n.make_net.argtypes = [i, i, p, i, p, i, i, p]
    n.make_net.restype = p
    n.offers.argtypes = [p, i, p, p, i, i, i, p, p, p]
    n.arcs.argtypes = [p, p]
    n.arcs.restype = i
    n.masks.argtypes = [p, p, p]
    n.masks.restype = None
    n.routes.argtypes = [p, p]
    n.routes.restype = None
    n.free_net.argtypes = [p]
    n.free_net.restype = n.offers.restype = None
    return n


class Offers:
    def __init__(self, g, radius=3, steps=8, passes=3, refine=0, near=False, ports=8):
        if not 0 <= refine <= 32:
            raise ValueError("use 0 to 32 repair sweeps")
        self.near = near
        self.refine = refine
        self.num_detectors = g.num_detectors
        self.num_fault_ids = g.num_fault_ids
        if not (0 <= self.num_fault_ids <= 320 and 1 <= radius <= 6 and steps >= 0 and passes >= 1):
            raise ValueError("unsupported decoder parameters")
        self.radius, self.steps, self.passes = radius, steps, passes
        tags = {0: 0}
        edges = []
        for u, v, e in g.edges():
            label = sum(1 << int(b) for b in e["fault_ids"])
            w = round(e["weight"] * 32)
            if not 1 <= w <= 4095:
                raise ValueError("expected positive edge costs")
            edges.append((u, -1 if v is None else v, w, tags.setdefault(label, len(tags))))
        data = np.array(edges, dtype=np.int32)
        masks = np.frombuffer(b"".join(x.to_bytes(40, "little") for x in tags), dtype=np.uint64)
        self.fn = _native(ports)
        summary = np.zeros(4, np.int64)
        self.ptr = self.fn.make_net(
            g.num_detectors,
            len(data),
            data.ctypes.data,
            len(tags),
            masks.ctypes.data,
            radius,
            int(near),
            summary.ctypes.data,
        )
        self.depth, self.fan, self.gain, self.links = map(int, summary)
        if self.depth < 0 or self.gain > 4095:
            raise ValueError(f"unavailable boundary or gain overflow {summary}")
        self.stats = np.zeros(15, np.int64)

    def __del__(self):
        if getattr(self, "ptr", None):
            self.fn.free_net(self.ptr)

    def arcs(self):
        data = np.empty((self.links, 5), np.int32)
        self.nlabels = self.fn.arcs(self.ptr, data.ctypes.data)
        return data

    def _labels(self):
        if not hasattr(self, "nlabels"):
            self.arcs()
        data = np.empty((self.nlabels, 5), np.uint64)
        roots = np.empty(self.num_detectors, np.int32)
        self.fn.masks(self.ptr, data.ctypes.data, roots.ctypes.data)
        return data, roots

    def labels(self):
        return [int.from_bytes(row.tobytes(), "little") for row in self._labels()[0]]

    def terminations(self):
        return self._labels()[1].tolist()

    def routes(self):
        data = np.empty((self.links, 2), np.int32)
        self.fn.routes(self.ptr, data.ctypes.data)
        return data

    def decode_batch(self, events, trace=False):
        if events.size > 2**31 - 1:
            raise ValueError("split large batches before decoding")
        if events.ndim != 2 or events.shape[1] != self.num_detectors:
            raise ValueError("bad window width")
        rows, cols = events.nonzero()
        hits = cols.astype(np.int32)
        sizes = np.bincount(rows, minlength=len(events))
        offsets = np.zeros(len(events) + 1, np.int32)
        np.cumsum(sizes, out=offsets[1:])
        words = np.zeros((len(events), 5), np.uint64)
        chosen = np.full(len(hits), -1, np.int32) if trace else None
        self.fn.offers(
            self.ptr,
            len(events),
            offsets.ctypes.data,
            hits.ctypes.data,
            self.steps,
            self.passes,
            self.refine,
            words.ctypes.data,
            self.stats.ctypes.data,
            chosen.ctypes.data if trace else None,
        )
        out = np.unpackbits(
            words.view(np.uint8), axis=1, count=self.num_fault_ids, bitorder="little"
        )
        if trace:
            return out, [
                [
                    (int(hits[j]), int(hits[i + chosen[j]]) if chosen[j] >= 0 else None)
                    for j in range(i, k)
                ]
                for i, k in zip(offsets, offsets[1:])
            ]
        return out


class LocalMachine(Machine):
    decoder_name = "offers"

    def __init__(self, *args, radius=3, steps=8, passes=3, refine=2, near=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.radius, self.steps, self.passes = radius, steps, passes
        self.near = near
        self.refine = refine

    def make_decoder(self, key, following):
        if (key, following) not in self.decoders:
            self.decoders[key, following] = Offers(
                super().make_decoder(key, following),
                self.radius,
                self.steps,
                self.passes,
                self.refine,
                self.near,
            )
        return self.decoders[key, following]

    def resources(self):
        tables = list(self.decoders.values())
        stats = sum((t.stats for t in tables), np.zeros(15, np.int64)).tolist()
        return dict(
            radius=self.radius,
            steps=self.steps,
            passes=self.passes,
            depth=max((t.depth for t in tables), default=0),
            fan=max((t.fan for t in tables), default=0),
            gain=max((t.gain for t in tables), default=0),
            links=sum(t.links for t in tables),
            hits=stats[0],
            overflow=stats[1],
            first_pairs=stats[2],
            later_pairs=stats[3],
            degree=stats[4:13],
            unsettled=stats[13],
            refine=self.refine,
            near=self.near,
            exchanges=stats[14],
        )


class LocalWalkingMachine(SeedOverride, LocalMachine):
    """Use the original walking T head, with local offers on every window."""

    decoder_name = "local-walk"
