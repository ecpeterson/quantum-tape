"""One detector graph over simultaneous circuits, retries and changing ports.

A detector address is (piece index, local ID). At a common check identify
the incoming ID with its predecessor. Physical proposals and elementary
edges on both sides use that same canonical address. No dense global graph
is built. Space wraps in x only. Time never wraps and never restarts.
"""

from dataclasses import dataclass

from .walk_box_decoder import Boxes
from .walk_stream_channels import select
from .walk_pair_filter import isolated, paired
from .walk_stream_check import Edge
from .walk_teleport_noise import levels, delays


class Lookup:
    def __init__(self, read):
        self.read = read

    def __getitem__(self, i):
        return self.read(i)


@dataclass
class Block:
    piece: object
    start: int
    dy: int
    ids: tuple
    hits: tuple
    word: int


@dataclass
class Result:
    word: int
    pending: int
    hits: int
    filters: int
    stages: tuple
    history: dict
    forwarded: int
    replacements: int


def field(word, index):
    return (word >> (14 * index)) & 16383


def timed_levels(d, filter_delay):
    """Keep a growing dyadic hierarchy within the earliest decision window.

    The last factory T selector endpoint is at d+2. Leave the two-bin
    incidence neighborhood inside the common lap as well. This checks
    lookahead only. Wire/logic time and a proof-specific cap are separate.
    """
    radii = levels(d)
    last = d + 2 + filter_delay + 2
    return tuple(r for r, lag in zip(radii, delays(radii)) if last + lag < 14 * (d + 1))


class Tape:
    def __init__(self, d, *, policy="guard", fast=False):
        self.d = d
        self.policy = policy
        self.fast = fast
        self.record_packets = False
        self.blocks = []
        self.next = {}
        self.ports = {}
        self.faults = 0
        # The one-fault time span is at most two comparisons. Test for
        # outside hits up to the isolation radius past the latest member.
        delay = {"guard": 4, "bare": 0, "isolated": 5, "pairs": 12, "defer": 12}[policy]
        self.scales = timed_levels(d, delay)
        self.delays = [delay, *[delay + v for v in delays(self.scales)]]
        self.width = 7 * (d + 1)
        b = self.scales[-1] // 2
        self.period = (self.width + b - 1) // b * b
        self.hits = set()

    def add(self, part, start, draw, compute=False):
        """Add a disjoint physical circuit region in chronological order."""
        block = len(self.blocks)
        dy = (2 * self.d + 2) if compute else 0
        inputs = []
        for i, (x, y) in enumerate(part.inputs):
            key = start, x, y + 2 * dy
            if start:
                if key not in self.ports:
                    raise ValueError(f"unconnected input of {part.name} at {key}")
                previous = self.ports.pop(key)
                self.next[previous] = (block, i)
                inputs.append(previous)
            else:
                inputs.append((block, i))
        for i, (x, y) in enumerate(part.outputs, len(part.pos) - len(part.outputs)):
            key = start + part.rows, x, y + 2 * dy
            if key in self.ports:
                raise ValueError("multiple check producers")
            self.ports[key] = (block, i)
        hits, word = draw
        self.blocks.append(Block(part, start, dy, tuple(inputs), hits, word))
        self.faults |= word << (14 * block)
        self.hits.symmetric_difference_update(self.address(block, i) for i in hits)
        return block

    def address(self, b, i):
        ids = self.blocks[b].ids
        return ids[i] if i < len(ids) else (b, i)

    def raw(self, v):
        b, i = v
        entry = self.blocks[b]
        t, x, y = entry.piece.pos[i]
        return entry.start + t, x, y + entry.dy

    def position(self, v):
        t, x, y = self.raw(v)
        return t, x * self.period // self.width, y

    def neighbors(self, v, through):
        for b, i in (v, self.next[v]) if v in self.next else (v,):
            block = self.blocks[b]
            for u, edge in block.piece.adj.get(i, ()):
                w = None if u is None else self.address(b, u)
                if w is None or through is None or self.raw(w)[0] <= through:
                    yield w, (b, edge)

    def column(self, key):
        b, k = key
        edge = self.blocks[b].piece.edges[k]
        return Edge(tuple(self.address(b, i) for i in edge.detectors), edge.label << (14 * b))

    def pages(self, v, certified=False):
        offers = []
        for b, i in (v, self.next[v]) if v in self.next else (v,):
            if certified:
                from .walk_pair_cover import uncovered

                omitted = uncovered(self.d, self.blocks[b].piece)
            for ids, label in self.blocks[b].piece.pages[i]:
                if certified and ids in omitted:
                    continue
                offers.append((tuple(self.address(b, u) for u in ids), label << (14 * b)))
        offers.sort(key=lambda p: (-len(p[0]), p[0]))
        return offers

    def solve(self, through=None, record=False, selector=None):
        """Truncate to available measurements *before* filtering or lifting."""
        hits = self.hits if through is None else {v for v in self.hits if self.raw(v)[0] <= through}
        pos = Lookup(self.position)
        pages = Lookup(lambda v: self.pages(v, self.policy == "isolated"))
        overrides = {}
        if self.policy in ("guard", "pairs", "defer"):
            fix, remaining, wins = select(hits, pages, isolate=pos, period=self.period)
            if self.policy != "guard":
                fix, remaining, grouped = paired(
                    self,
                    hits,
                    Lookup(self.raw),
                    (fix, remaining, wins),
                    through,
                    defer=self.policy == "defer",
                )
                wins = [g for g, c in grouped]
                overrides = {g: c for g, c in grouped if c is not None}
        elif self.policy == "isolated":
            fix, remaining, wins = isolated(hits, pages, pos, self.period)
        else:
            fix, remaining, wins = 0, hits, []
        if self.fast and not record:
            from .walk_pair_fast import decode

            word, pending, stages = decode(self, remaining, through)
            return Result(
                word ^ fix,
                pending,
                len(hits),
                len(wins),
                stages,
                {},
                len(remaining),
                len(overrides),
            )
        solver = Boxes([], [], period=self.period, trace=record)
        solver.pos = pos
        solver.adj = Lookup(lambda v: tuple(self.neighbors(v, through)))
        solver.columns = Lookup(self.column)
        commits = []

        def commit(r, center, lift):
            commits.append((r, center, lift.label))

        word, left, logs = solver.decode(
            remaining, self.scales, prefer_count=True, on_commit=commit if record else None
        )
        history = {}
        if record:
            history = self.history(
                hits, remaining, wins, commits, overrides, selector or (lambda word: 0)
            )
        return Result(
            word ^ fix,
            len(left),
            len(hits),
            len(wins),
            tuple(len(s["winners"]) for s in logs),
            history,
            len(remaining),
            len(overrides),
        )

    def history(self, hits, remaining, wins, commits, overrides, selector):
        if self.record_packets:
            from .walk_pair_cosim import fragments

        ordered = sorted(hits, key=lambda v: (self.raw(v), v))
        ids = {v: i for i, v in enumerate(ordered)}
        events = []

        def add(group, center, r, delay, word):
            t, x, y = center
            times = [self.raw(v)[0] for v in group]
            at = min(times) + delay
            if at < max(times):
                raise ValueError("decoder used a future report")
            events.append(
                dict(
                    t=t,
                    x=2 * x,
                    y=2 * y,
                    r=r,
                    at=at,
                    hits=sorted(ids[v] for v in group),
                    selector=selector(word),
                )
            )

            if self.record_packets:
                events[-1]["packets"] = list(fragments(word))

        for group in wins:
            mask = 0
            if group in overrides:
                parity = set()
                for support, w in overrides[group]:
                    parity.symmetric_difference_update(support)
                    mask ^= w
                if parity != set(group):
                    raise ValueError("wrong physical lift")
            else:
                mask = next(
                    w for g, w in self.pages(group[-1], self.policy == "isolated") if group == g
                )
            add(group, self.raw(group[0]), 0, self.delays[0], mask)
            if self.record_packets and group in overrides:
                cover = overrides[group]
                hidden = sorted({v for support, _ in cover for v in support if v not in group})
                events[-1].update(
                    cover=[
                        dict(
                            hits=sorted(ids[v] for v in support if v in group),
                            packets=list(fragments(label)),
                        )
                        for support, label in cover
                    ],
                    hidden=[[t, 2*x, 2*y] for t,x,y in map(self.raw,hidden)],
                )
        live = set(remaining)
        for r, center, label in commits:
            t, x, y = center

            def inside(v):
                z, u, w = self.position(v)
                return -r <= z - t < r and -r <= w - y < r and (u - x + r) % self.period < 2 * r

            group = [v for v in live if inside(v)]
            live.difference_update(group)
            add(
                group,
                (t, x * self.width // self.period, y),
                r,
                self.delays[1 + self.scales.index(r)],
                label,
            )
        return dict(
            hits=[[t, 2 * x, 2 * y] for t, x, y in map(self.raw, ordered)],
            boxes=sorted(events, key=lambda e: e["at"]),
            delays=self.delays,
        )
