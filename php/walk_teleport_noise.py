"""Physical fault sampling and signed decoding geometry for the Bell receiver."""

from dataclasses import dataclass
from functools import lru_cache
from itertools import accumulate

import stim

from .walk_box_decoder import Boxes
from .walk_incidence import ordered_signatures
from .walk_stream_check import Edge
from .walk_stream_inputs import InputSlab, _samples
from .walk_teleport_circuit import SELECT, compile_receiver


def elementary(model):
    """Probe individual data components and measurement flips for the graph.

    Use walking cuts and the actual ten-layer source clock. Physical samples
    use the original gate-level noise in Circuit.annotated instead.
    """
    d, pitch = model.d, model.pitch
    active = {model.ids[q] for _, sites in model.inputs.values() for q in sites}
    y_end = 72 * pitch
    cuts = {y_end - 13 - 10 * i for i in range(d // 2 + 1)}
    out = stim.Circuit()
    tick = 0

    def close():
        if not tick or (tick % 6 and tick not in cuts):
            return
        sites = []
        for q in active:
            row, col = divmod(q, model.period)
            y = (
                model.install is not None
                and y_end - 6 * pitch < tick <= y_end
                and row < pitch
                and 5 * pitch <= 2 * col < 6 * pitch
            )
            if (tick in cuts or tick == y_end) if y else tick % 6 == 0:
                sites.append(q)
        if sites:
            for axis in "XZ":
                out.append(axis + "_ERROR", sorted(sites), 0.001)

    closed = False
    for op in model.annotated().without_noise():
        if op.name == "TICK":
            if not closed:
                close()
            tick += 1
            closed = False
        elif tick and not closed and op.name == "OBSERVABLE_INCLUDE":
            # At the R selector cut, insert the error *before* the tap.
            close()
            closed = True
        if op.name in ("RX", "R"):
            active.update(q.value for q in op.targets_copy())
        if op.name in ("M", "MX"):
            targets = op.targets_copy()
            active.difference_update(q.value for q in targets)
            out.append(op.name, targets, 0.001)
        else:
            out.append(op)
    if tick != 6 * len(model.frames) or not closed:
        raise ValueError("missing last probe cut")
    return out


def levels(d):
    """Nested half widths on a circumference of 7(d+1) bins.

    A non-dyadic circumference needs a padded coordinate map above the
    largest aligned level. Keep the physical seven-pitch geometry intact.
    """
    period = 7 * (d + 1)
    levels = []
    t = 2
    while 4 * t <= period and t <= 2 * (d + 1):
        levels.append(t)
        t *= 2
    return tuple(levels)


def delays(scales):
    """Conservative cumulative lookahead in comparison periods, no gate delay."""
    return list(accumulate(7 * (r // 2) + 2 * (r // 8) for r in scales))


@dataclass
class Model:
    circuit: object
    pos: list
    edges: list
    decoder: Boxes
    scales: tuple
    last: int
    silent: list

    @property
    def ready(self):
        return self.last + delays(self.scales)[-1]

    def slab(self, hits, physical):
        return InputSlab(
            "RECEIVER", self.pos, self.edges, len(self.circuit.frames), 0, tuple(hits), physical
        )

    def samples(self, p, seed, shots):
        return _samples(self.circuit.annotated(p), seed, shots)

    def report(self, t, x, y):
        """Independently inject one measurement flip, by physical location."""
        idx = self.circuit.records.index((t, x, y))
        hits = tuple(i for i, s in enumerate(self.circuit.detectors) if idx in s)
        mask = sum(bit for bit, ms in self.circuit.signs.items() if idx in ms)
        return hits, mask


@lru_cache(maxsize=4)
def model(d, install, links=2, reference="tape"):
    c = compile_receiver(d, install, links=links, reference=reference)
    pos = c.pos
    edges, silent = [], []
    for hits, mask in ordered_signatures(elementary(c)):
        if hits:
            edges.append(Edge(hits, mask))
        else:
            silent.append(mask)
    scales = levels(d)
    # Empty spatial bins if the upper stage does not align to 7(d+1).
    # Keep comparisons distinct, including coincident reset and retirement.
    b = scales[-1] // 2
    period = (c.period + b - 1) // b * b
    if period != c.period:
        pos = [(t, x * period // c.period, y) for t, x, y in pos]
    last = max((pos[i][0] for e in edges if e.label & SELECT for i in e.detectors), default=0)
    return Model(c, pos, edges, Boxes(pos, edges, period=period, trace=True), scales, last, silent)


@lru_cache(maxsize=4)
def physical_book(d, install, links, reference):
    """Compile the same intact-fault proposal pages as the streaming filter.

    No comparison is discarded. Every unclaimed hit reaches the boxes.
    """
    from .walk_stream_channels import Book, _ordered

    m = model(d, install, links, reference)
    c = m.circuit.annotated(0.001)
    rows = _ordered(c)

    for hits, label in rows:
        times = [m.pos[u][0] for u in hits]
        if max(times) - min(times) > 2:
            raise ValueError("physical channel outside two-row guard")
    return Book(len(m.pos), rows)


def physical_filter(m, hits):
    from .walk_stream_channels import select

    c = m.circuit
    pages = physical_book(c.d, c.install, c.links, c.reference)
    word, live, wins = select(hits, pages, isolate=m.pos, period=m.decoder.period)
    groups = []
    for ids in wins:
        label = next(label for group, label in pages[ids[-1]] if group == ids)
        groups.append((ids, label))
    return word, live, groups


def filter_prefix(slabs, period, receiver=None):
    """Joint physical proposals on every internal factory port.

    Eliminate each shared probe by XOR *before* matching physical faults.
    At a port, both adjacent slabs contribute candidate gate faults. The
    receiver can be truncated to the available comparison prefix.
    """
    from bisect import bisect_right
    from dataclasses import replace
    from .walk_stream_channels import Pages, select
    from .walk_teleport_factory import cached_book

    class Lookup(Pages):
        def __getitem__(self, v):
            items = []
            for i in range(bisect_right(self.ends, v), bisect_right(self.bases, v)):
                start = self.bases[i]
                if self.names[i] == "RECEIVER":
                    c = receiver.circuit
                    table = physical_book(c.d, c.install, c.links, c.reference)
                else:
                    table = cached_book(self.d, self.names[i])
                for ids, mask in table[v - start]:
                    items.append((tuple(start + u for u in ids), mask << (14 * i)))
            items.sort(key=lambda a: (-len(a[0]), a[0]))
            return items

    d = slabs[0].rows // 14 - 1
    pages = Lookup(d, slabs)
    hits = set()
    pos = {}
    for i, s in enumerate(slabs):
        for u in s.hits:
            v = pages.bases[i] + u
            t, x, y = s.pos[u]
            pos[v] = (t + i * slabs[0].rows, x, y)
            hits.symmetric_difference_update((v,))
    word, rest, wins = select(hits, pages, isolate=pos, period=period)
    live = [[] for _ in slabs]
    for u in rest:
        i = bisect_right(pages.bases, u) - 1
        live[i].append(u - pages.bases[i])
    data = tuple(replace(s, hits=tuple(row)) for s, row in zip(slabs, live, strict=True))
    groups = []
    if receiver is not None:
        offset = pages.bases[-1]
        for ids in wins:
            if ids[-1] >= offset:
                mask = next(label for group, label in pages[ids[-1]] if group == ids)
                groups.append(
                    (tuple(u - offset for u in ids if u >= offset), mask >> (14 * (len(slabs) - 1)))
                )
    return data, word, groups, dict(hits=len(hits), wins=len(wins))
