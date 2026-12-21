"""Reconsider recent pairs until the oldest row must retire.

Use the local offers arithmetic on a rolling d+1-row detector buffer.
No exit or pair is committed unless a retiring endpoint participates.
The stored state at a packet shift is just the unresolved prefix and
an XOR already charged to the successor packet.
"""

import ctypes as ct
from collections import Counter
from functools import lru_cache

import numpy as np

from .walk_dual import MASK, WIDTH, forward, sheet
from .walk_noisy import PARK, Machine
from .walk_offers import _native


def _arcs(d, key, receiver_rounds):
    g = sheet(d, key, receiver_rounds if key == PARK else None)
    # Discard duplicate cut-only edges. They are described in the next
    # chart with the label conjugated through the next instruction.
    edges = g.arcs[g.arcs[:, 0] < g.n]
    if key[0] in ("S", "DUMP"):
        # The mixed source can supply additional edges entirely on the
        # entering row. Represent its Y sign as a Z on the consumed wire.
        src = sheet(d, ("WAIT", True, "T"))
        extra = []
        for u, v, w, m in src.arcs[src.arcs[:, 0] >= src.n].tolist():
            u -= src.n
            if v >= 0:
                v -= src.n
            if (v < 0 and u not in g.bound) or (v >= 0 and v not in g.near[u]):
                extra.append((u, v, w, forward(m, key[0])))
        if extra:
            edges = np.vstack((edges, np.array(extra, np.int32)))
    return g, edges


@lru_cache(maxsize=2)
def _library(ports):
    fn = _native(ports)
    i, p = ct.c_int, ct.c_void_p
    fn.slide.argtypes = [p, i, p, p, i, i, i, p, p, p, p, i, i, i]
    fn.slide.restype = None
    fn.retire_hits.argtypes = [p, i, p, i, i, i, i, i, p, p]
    fn.retire_hits.restype = i
    fn.enable_six.argtypes = [p]
    fn.enable_six.restype = None
    return fn


class LocalTable:
    def __init__(self, d, key, following, receiver_rounds, radius, ports, weighted):
        a, edges = _arcs(d, key, receiver_rounds)
        self.nt, self.n = a.nt, a.n
        self.begin = a.cuts[d]
        self.cuts = np.array(a.cuts + [a.n] * d, np.int32)
        n = a.n
        if following is ...:
            # No successor has been issued. Bulk transfers before
            # dispatch can only reach the current geometry.
            edges = edges[edges[:, 1] < n]
        elif following:
            b, more = _arcs(d, following, receiver_rounds)
            if a.outgoing != b.incoming:
                raise ValueError("mismatched transition")
            # Path geometry can extend beyond visible data. No hits from
            # this static continuation enter the decoder.
            end = b.cuts[min(2 * d + 2, b.nt)]
            more = more[(more[:, 0] < end) & (more[:, 1] < end)]
            more[:, 0] += n
            more[more[:, 1] >= 0, 1] += n
            more[:, 3] <<= WIDTH
            edges = np.vstack((edges, more))
            self.cuts[a.nt + 1 :] = np.asarray(b.cuts[1 : d + 1]) + n
            n += end
        elif a.outgoing:
            raise ValueError("need the outgoing template")
        self.end = int(self.cuts[-1])
        self.size = n  # includes the static continuation used to compile boundary routes
        if edges[:, :2].max() >= n or edges[:, 0].min() < 0 or edges[:, 1].min() < -1:
            raise ValueError("edge outside decoder geometry")
        if edges[:, 2].min() < 1 or edges[:, 2].max() > 4095:
            raise ValueError("invalid fixed-point costs")
        if weighted == "bounded":
            # At d=7 every three-link correction beats every four-link
            # correction, even at opposite ends of the allowed range.
            edges[:, 2] = 160 + np.minimum(edges[:, 2] // 6, 52)
        elif not weighted:
            edges[:, 2] = 160
        tags, idx = np.unique(edges[:, 3], return_inverse=True)
        if tags[0] != 0:
            raise ValueError("no zero tag")
        edges[:, 3] = idx
        masks = np.zeros((len(tags), 5), np.uint64)
        masks[:, 0] = tags
        self.fn = _library(ports)
        summary = np.zeros(4, np.int64)
        self.ptr = self.fn.make_net(
            n,
            len(edges),
            edges.ctypes.data,
            len(tags),
            masks.ctypes.data,
            radius,
            1,
            summary.ctypes.data,
        )
        self.depth, self.fan, self.gain, self.links = map(int, summary)
        if self.depth < 0 or self.gain > 4095:
            raise ValueError("table cost out of bounds")

    def __del__(self):
        if getattr(self, "ptr", None):
            self.fn.free_net(self.ptr)


class Reconsider(Machine):
    decoder_name = "reconsider"

    @staticmethod
    def settings(report):
        args = ("radius", "steps", "passes", "refine", "stride", "ports", "weighted", "six")
        return {k: v for k, v in report.get("resources", {}).items() if k in args}

    def stream(self):
        return Stream(self)

    def __init__(
        self,
        *args,
        radius=3,
        steps=8,
        passes=3,
        refine=2,
        stride=1,
        ports=8,
        weighted=True,
        six=False,
        **kw,
    ):
        super().__init__(*args, **kw)
        if (
            not 1 <= radius <= 6
            or not 1 <= stride <= self.d + 1
            or steps < 0
            or passes < 1
            or refine < 0
            or weighted not in (True, False, "bounded")
        ):
            raise ValueError("invalid rolling local settings")
        self.radius, self.ports, self.stride, self.weighted = radius, ports, stride, weighted
        self.steps, self.passes, self.refine = steps, passes, refine
        self.six = six
        self.live = {}
        self.stats = Counter()
        self.service = np.zeros(16, np.int64)

    def make_decoder(self, key, following):
        if (key, following) not in self.decoders:
            self.decoders[key, following] = LocalTable(
                self.d, key, following, self.receiver_rounds, self.radius, self.ports, self.weighted
            )
            if self.six:
                table = self.decoders[key, following]
                table.fn.enable_six(table.ptr)
        return self.decoders[key, following]

    def decode(self, key, following, events, out):
        return self.decode_rows(key, following, events, out, np.arange(len(events)))

    def decode_rows(self, key, following, events, out, ids):
        g = self.make_decoder(key, following)
        if events.shape != (len(ids), g.end) or out != self.geometry(key)[1]:
            raise ValueError("wrong input shape")
        initial = key[0] == "INIT"
        start = 0 if initial else g.begin
        rows, cols = events[:, start:].nonzero()
        self.stats["hits"] += len(cols)
        self.stats["rows"] += (
            g.nt + (self.d if following else 0) - (0 if initial else self.d)
        ) * len(ids)
        self.stats["packets"] += len(ids)
        offsets = np.zeros(len(ids) + 1, np.int32)
        np.cumsum(np.bincount(rows, minlength=len(ids)), out=offsets[1:])
        prior = np.zeros(len(ids), np.uint64)
        hits = (cols + start).astype(np.int32)
        if not initial:
            chunks = []
            for lane, i in enumerate(ids):
                k, old, prior[lane] = self.live.pop(int(i))
                if k != key:
                    raise ValueError("changed branch")
                chunks.extend([old, hits[offsets[lane] : offsets[lane + 1]]])
            hits = np.concatenate(chunks)
            offsets[1:] += np.cumsum([len(v) for v in chunks[::2]])
        elif self.live:
            raise ValueError("unfinished stream")
        kept = np.empty(len(hits) + len(ids), np.int32)
        answer = np.zeros((len(ids), 5), np.uint64)
        g.fn.slide(
            g.ptr,
            len(ids),
            offsets.ctypes.data,
            hits.ctypes.data,
            self.steps,
            self.passes,
            self.refine,
            answer.ctypes.data,
            self.service.ctypes.data,
            kept.ctypes.data,
            g.cuts.ctypes.data,
            g.nt,
            self.d,
            self.stride,
        )
        words = answer[:, 0] ^ prior
        future = words >> WIDTH
        self.stats["pending_packets"] += int(np.count_nonzero(future))
        for lane, i in enumerate(ids):
            j = int(offsets[lane]) + lane
            count = int(kept[j])
            self.stats["live_hits"] += count
            if following:
                left = kept[j + 1 : j + 1 + count] - g.n
                if count and left[0] < 0:
                    raise ValueError("stale detection")
                self.live[int(i)] = (following, left, int(future[lane]))
            elif count or future[lane]:
                raise ValueError("unclosed stream")
        result = np.zeros((len(ids), WIDTH + out), np.uint8)
        result[:, :WIDTH] = ((words[:, None] & MASK) >> np.arange(WIDTH, dtype=np.uint64)) & 1
        return result

    def resources(self):
        tables = self.decoders.values()
        return dict(
            self.stats,
            **({"six": True} if self.six else {}),
            radius=self.radius,
            ports=self.ports,
            stride=self.stride,
            weighted=self.weighted,
            steps=self.steps,
            passes=self.passes,
            refine=self.refine,
            straddling_pairs=int(self.service[15]),
            visited=int(self.service[0]),
            overflow=int(self.service[1]),
            max_depth=max(g.depth for g in tables),
            max_fan=max(g.fan for g in tables),
            links=sum(g.links for g in tables),
        )


class Stream:
    """Single-shot fast-clock model driven solely by issue and comparison rows.

    During the first half of the lap, even the successor geometry is
    unavailable. The unsupported suffix of an open sheet is never used.
    """

    def __init__(self, engine):
        if engine.live or engine.stats:
            raise ValueError("stream requires a fresh engine")
        self.e = engine
        self.key = None
        self.t = 0
        self.buffer = np.empty(0, np.int32)
        self.banks = np.zeros(5, np.uint64)

    def _select(self, key, following):
        self.key, self.following = key, following
        self.g = self.e.make_decoder(key, following)

    def issue(self, key):
        if self.key is None:
            if key[0] != "INIT":
                raise ValueError("start with INIT")
            self._select(key, ...)
        else:
            if self.following is not ... or self.t != self.g.nt // 2 - 6:
                raise ValueError("invalid issue clock")
            self._select(self.key, key)

    def push(self, bits):
        e, t, g = self.e, self.t, self.g
        if self.following is ... and t >= g.nt // 2 - 6:
            raise ValueError("missing successor")
        if t >= g.nt + e.d or len(bits) != g.cuts[t + 1] - g.cuts[t]:
            raise ValueError("wrong detector row")
        hits = np.flatnonzero(bits).astype(np.int32) + g.cuts[t]
        if len(hits):
            self.buffer = np.concatenate((self.buffer, hits))
        e.stats["hits"] += len(hits)
        if t < g.nt or self.following is not None:
            e.stats["rows"] += 1
        r = t - e.d
        if r >= 0 and r % e.stride == 0:
            end = int(g.cuts[min(r + e.stride, g.nt)])
            n = g.fn.retire_hits(
                g.ptr,
                len(self.buffer),
                self.buffer.ctypes.data,
                end,
                g.n,
                e.steps,
                e.passes,
                e.refine,
                self.banks.ctypes.data,
                e.service.ctypes.data,
            )
            self.buffer = self.buffer[:n]
        self.t += 1

    def retire(self, key):
        e, g = self.e, self.g
        if key != self.key or self.following is ...:
            raise ValueError("wrong packet")
        if self.following is None:
            if self.t != g.nt:
                raise ValueError("wrong termination")
            for _ in range(e.d):
                self.push(np.empty(0, np.uint8))
        if self.t != g.nt + e.d or (len(self.buffer) and self.buffer[0] < g.n):
            raise ValueError("missed packet deadline")
        answer = int(self.banks[0]) & MASK
        self.banks[0] = int(self.banks[0]) >> WIDTH
        self.buffer -= g.n
        e.stats["packets"] += 1
        e.stats["live_hits"] += len(self.buffer)
        e.stats["pending_packets"] += int(bool(self.banks[0]))
        if self.following is None:
            if self.banks[0] or len(self.buffer):
                raise ValueError("unclosed decoder")
        else:
            self.t = e.d
            op = self.following[0]
            self._select(
                self.following, {"ACCEPT": PARK, "REJECT": None, PARK[0]: None}.get(op, ...)
            )
        return answer
