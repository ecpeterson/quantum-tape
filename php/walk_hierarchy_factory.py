"""Continuous binary hierarchies for the signed factory detector graph.

The input filter uses actual detector edges. Surviving charges are projected
onto grids indexed by a difference of two possible output packets. One grid
can represent e.g. a correlated X on target and control. At a handoff the
whole grid acquires a new output mask. It is never drained between gates.
"""

import numpy as np

from .walk_atlas_align import aligned_atlas
from .walk_dual import WIDTH, DualMachine, Rolling, forward
from .walk_dual_live import Live
from .walk_hierarchy import Hierarchy, deadline
from .walk_noisy import PARK
from .walk_program import split_action
from .walk_surgery import flip


# For the distance-seven T+Y experiment only. Last end-of-tick bound over
# all five phases, then capture and apply incoming X4 before dispatch.
T_WITH_Y = ("T", True, "")
T_CAPTURE = 93


def occupied(ca):
    return any(f[0] for f in ca.fields) or any(ca.inbox) or any(a or b for a, b in ca.pipes)


def combine(first, second):
    """Fold equal target masks after a non-injective Clifford handoff.

    One shot per instance. XOR defect and in-transit parity, union
    messages, favoring younger ages on ties between message sources.
    """

    def fold(x, y):
        for k in y:
            if k in x:
                del x[k]
            else:
                x[k] = y[k]

    for a, b in zip(first.fields, second.fields, strict=True):
        fold(a[0], b[0])
        for dest, src in zip(a[1:], b[1:], strict=True):
            for v, age in src.items():
                if v not in dest or min(age) < min(dest[v]):
                    dest[v] = age
    for a, b in zip(first.inbox, second.inbox, strict=True):
        fold(a, b)
    for left, right in zip(first.pipes, second.pipes, strict=True):
        for a, b in zip(left, right):
            fold(a, b)


class StreamRow(Rolling):
    promote_second = True

    def __init__(self, g, engine):
        super().__init__(g, engine.stats)
        self.engine = engine
        self.charts = {}
        self.clock = 0
        self.log = engine.log

    def _emit(self, kind, **fields):
        if self.log is not None:
            self.log.append(dict(t=self.clock, kind=kind, **fields))

    def _transfer(self, key):
        """The first promoted successor row switches the frame convention."""
        moved = {}
        for m, ca in self.charts.items():
            # CHECK's last result and the dedicated Y sign share bit 13.
            # Only the latter can survive the handoff to S or DUMP.
            if m & ~1023 and not (m == 8192 and split_action(key[0])[0] in ("S", "DUMP")):
                if occupied(ca):
                    raise ValueError(f"live decision mask {m} survived until {key}")
                continue
            tag = forward(m, key[0])
            if occupied(ca):
                self.stats["chart_transfers"] += 1
                if tag != m:
                    self.stats["retagged"] += 1
                self._emit("transfer", old=m, new=tag, op=key[0])
            if not tag:
                continue
            if tag in moved:
                combine(moved[tag], ca)
                self.stats["merged_charts"] += 1
            else:
                moved[tag] = ca
        self.charts = moved

    def _step(self, inputs, bank):
        for m in inputs:
            if m not in self.charts:
                self.charts[m] = Hierarchy(self.g.d)
        keep = {}
        for m, ca in self.charts.items():
            ca.t = self.clock
            ca.cut = 0
            ca.reached = [0] * len(ca.layout)
            busy = ca.advance(inputs.get(m, {}))
            for k, reached in enumerate(ca.reached):
                if reached:
                    self.stats[f"entered_{k}"] += 1
                    if k:
                        self._emit("parent", mask=m, level=k)
            if ca.cut:
                flip(self.pred, m << bank, 1)
                self.stats["right_exits"] += 1
                if m & 1024:
                    self.stats["parity_exits"] += 1
                self._emit("exit", mask=m, bank=bank // WIDTH, op=self.g.key[0])
            if busy or any(any(f) for f in ca.fields):
                keep[m] = ca
        self.charts = keep

    def push(self, hits):
        g = self.g
        t = self.t
        if hits:
            if any(not g.cuts[t] <= v < g.cuts[t + 1] or b != 1 for v, b in hits.items()):
                raise ValueError("expected one physical row in a single lane")
            self.stats["hits"] += len(hits)
            self.q.update(hits)
        r = t - self.front_delay
        if self.q and r >= 0:
            self._front(r)
        if r == g.a.nt and g.following is not None:
            self._transfer(g.following)
        bank = WIDTH if r >= g.a.nt and g.following is not None else 0
        inputs = {}
        if self.up:
            which = g.following if bank else g.key
            atlas = aligned_atlas(
                g.d, which, self.engine.receiver_rounds if which == PARK else None
            )
            for v, bit in self.up.items():
                assert bit == 1 and r == g.pos[v][0]
                base, m, q = atlas.entries[v - g.n if bank else v]
                flip(self.pred, base << bank, 1)
                self._emit(
                    "input",
                    op=which[0],
                    row=r - g.a.nt if bank else r,
                    vertex=v - g.n if bank else v,
                    base=base,
                    mask=m,
                    site=q,
                )
                if m:
                    cells = inputs.setdefault(m, {})
                    if q in cells:
                        del cells[q]
                    else:
                        cells[q] = 1
                else:
                    self.stats["unique"] += 1
            self.up = {}
        if self.charts or inputs:
            self._step(inputs, bank)
        self.clock += 1
        self.t += 1


class FactoryStream(Live):
    def __init__(self, engine):
        self.engine = engine
        self.line = None

    def issue_clock(self):
        if self.engine.d == 7 and self.line.g.key == T_WITH_Y:
            return T_CAPTURE + 2
        return super().issue_clock()

    def issue(self, key):
        if self.line is None:
            if key[0] != "INIT":
                raise ValueError("expected INIT")
            self.line = StreamRow(self.engine.make_decoder(key, ...), self.engine)
        else:
            super().issue(key)

    def retire(self, key):
        line = self.line
        word = super().retire(key)
        pending = [m for m, ca in line.charts.items() if occupied(ca)]
        if pending:
            self.engine.stats["live_at_commit"] += 1
        line._emit("commit", op=key[0], word=word, pending=pending)
        if key[0] == "REJECT" and pending:
            raise ValueError("live rejection")
        return word

    def score(self):
        """Only the simulation may supply the receiver's final perfect row."""
        line = self.line
        if line.g.key != PARK or line.t != line.g.a.nt:
            raise ValueError("missing receiver close")
        end = deadline(Hierarchy(self.engine.d).layout, line.clock - 1)
        while line.clock <= end:
            line.push({})
        if line.q or line.up or any(occupied(c) for c in line.charts.values()):
            raise ValueError("incomplete receiver drain")
        return sum(b << i for i, b in enumerate(line.pred[:WIDTH]))


class FactoryHierarchy(DualMachine):
    decoder_name = "hierarchy"

    def __init__(self, *args, record=False, **opts):
        super().__init__(*args, **opts)
        self.log = [] if record else None

    def stream(self):
        return FactoryStream(self)

    def early_t(self, events, ids):
        """Read only bit 10. Leave the live grids and both banks in place."""
        if self.d != 7:
            raise ValueError("early T timing has only been budgeted at d=7")
        corrections = np.empty(len(ids), dtype=np.uint8)
        for j, i in enumerate(ids):
            live = self.live[int(i)]
            line = live.line
            g = line.g
            if g.key != T_WITH_Y or g.following is not ... or line.t != self.d:
                raise ValueError("expected a fresh T+Y with no successor")
            for t in range(line.t, T_CAPTURE):
                live.push(events[j, g.cuts[t] : g.cuts[t + 1]])
            corrections[j] = line.pred[10]
        return corrections

    def decode_rows(self, key, following, events, out, ids):
        g = self.make_decoder(key, following)
        if events.shape != (len(ids), g.end) or out != len(g.a.outgoing):
            raise ValueError("wrong signed interface")
        pred = np.zeros((len(ids), WIDTH + out), np.uint8)
        for j, i in enumerate(ids):
            if key[0] == "INIT":
                live = self.stream()
                live.issue(key)
            else:
                live = self.live.pop(int(i))
            line = live.line
            if line.g.key != key:
                raise ValueError("wrong branch")
            start = line.t
            # No host-only outgoing correction. At a join the first d
            # comparisons have already arrived and are never used again.
            stop = g.a.nt + (self.d if following else 0)
            nz = events[j, g.cuts[start] : g.cuts[stop]].nonzero()[0] + g.cuts[start]
            rows = {}
            for v in nz:
                rows.setdefault(g.pos[v][0], {})[int(v)] = 1
            for t in range(start, stop):
                if line.g.following is ... and t == live.issue_clock():
                    live.issue(following)
                line.push(rows.get(t, {}))
            self.stats["rows"] += stop - start
            word = live.score() if key == PARK else live.retire(key)
            pred[j, :WIDTH] = (word >> np.arange(WIDTH)) & 1
            if following is not None:
                self.live[int(i)] = live
        return pred
