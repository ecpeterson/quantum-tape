"""One-pass signed detector decoder for the adaptive double tape.

The shared row between sheets is a single set of physical comparisons.
Live state is two fresh rows, hints, d-2 rows of promotions and two
packet accumulators. Sheet tables are independent of the record.
"""

from collections import Counter, deque
from dataclasses import dataclass
from functools import lru_cache
from math import log

import numpy as np

from .walk_circuit import checks
from .walk_faults import _park, slab
from .walk_noisy import PARK, Machine
from .walk_program import PAIRS, SLOTS, split_action
from .walk_route import MACROS, frame
from .walk_surgery import color, flip
from .walk_syndrome import _plan

WIDTH = 14
MASK = (1 << WIDTH) - 1


def forward(m, op):
    """Conjugate a late output Pauli into the successor's packet."""
    dock, macro = split_action(op)
    if dock and macro:
        # Bit 10 is the dock's ZZ result inside this same lap. Carry it
        # alongside the translated frame until the joint packet commits.
        through = forward(m, dock)
        return (through & 1024) | forward(through & 1023, macro)
    if m & ~0x3FF and not (op in ("S", "DUMP") and m & ~0x23FF == 0):
        raise ValueError("a decision bit missed its deadline")
    if op in MACROS:
        return frame(m & 31, "X") | (frame(m >> 5, "Z") << 5)
    if op in PAIRS:
        a = 1 << int(op[-1])
        b = a << 1
        if op.startswith("SWAP"):
            for _ in range(2):
                if bool(m & a) != bool(m & b):
                    m ^= a | b
                a <<= 5
                b <<= 5
        else:
            c, t = (a, b) if op.startswith("CX") else (b, a)
            if m & c:
                m ^= t
            if m & (t << 5):
                m ^= c << 5
    elif op in ("S", "T", "DUMP"):
        if op != "DUMP" and m & 16:
            m ^= 1 << 10
        if op == "S" and m & (1 << 13):
            m ^= 1 << 9
        m &= ~(1 << 13)
    elif op == "CHECK":
        m = (m & 33) | ((m & 0x3C0) << 4)
    elif op == "REJECT":
        m = (m & 32) << 5
    return m


def _links(circuit):
    """Aggregate component rates only to resolve ambiguous labels.

    Stim's separators define edges for decoding. Physical sampling
    always uses the intact gate channels.
    """
    dem = circuit.detector_error_model(decompose_errors=True)
    labels = {}
    # Read compact flat text to avoid millions of GateTarget objects.
    for line in str(dem).splitlines():
        if not line.startswith("error("):
            if line.startswith(("detector", "logical_observable")):
                continue
            raise ValueError("expected a flat detector model")
        prob, groups = line.split(") ", 1)
        weight = float(prob[6:])
        for group in groups.split(" ^ "):
            a = b = -1
            mask = 0
            for target in group.split():
                if target[0] == "L":
                    mask ^= 1 << int(target[1:])
                elif a == -1:
                    a = int(target[1:])
                elif b == -1:
                    b = int(target[1:])
                else:
                    raise ValueError("non-graphlike component")
            if b != -1 and b < a:
                a, b = b, a
            options = labels.setdefault((a, b), {})
            options[mask] = options.get(mask, 0) + weight
    return labels


@dataclass
class Sheet:
    incoming: tuple
    outgoing: tuple
    pos: list
    cuts: list
    near: list
    bound: dict
    ambiguous: int
    silent: tuple
    arcs: np.ndarray

    @property
    def n(self):
        return self.cuts[-1]

    @property
    def nt(self):
        return len(self.cuts) - 1


@lru_cache(maxsize=36)
def sheet(d, key, receiver_rounds=None):
    """Time is availability, including retirements in the last merge round."""
    if key == PARK:
        circuit = _park(d, 0.001, 0.0001, receiver_rounds)
        incoming, outgoing = tuple(sorted(checks(d))), ()
        rows = [incoming] * ((receiver_rounds or d) + 1)  # scoring row last
    else:
        plan = _plan(d, *key)
        incoming, outgoing = plan.incoming, plan.outgoing
        rows = [[v[2] for v in g.labels] for g in plan.rounds]
        circuit = slab(d, key, 0.001, 0.0001)
    return _sheet_graph(d, key, circuit, incoming, outgoing, rows)


def _sheet_graph(d, key, circuit, incoming, outgoing, rows):
    """Attach a signed detector graph to its time-ordered physical positions."""
    width = SLOTS * (2 * d + 2)
    pos, cuts = [], [0]
    for t, row in enumerate(rows):
        for x, y in row:
            k = 0 if key == PARK else t + ((x - t) & 1)
            pos.append((t, (x - k) % width // 2, (y - k % 2) // 2))
        cuts.append(len(pos))
    pos += [(len(rows), x // 2, y // 2) for x, y in outgoing]
    if len(pos) != circuit.num_detectors:
        raise ValueError("missing detector")
    near, bound = [{} for _ in pos], {}
    labels = _links(circuit)
    silent = tuple(sorted(labels.pop((-1, -1), {})))
    ambiguous = 0
    arcs = np.empty((len(labels), 4), np.int32)
    for i, ((a, b), options) in enumerate(labels.items()):
        ambiguous += len(options) > 1
        mask = min(options, key=lambda m: (-options[m], m))
        p = options[mask]
        arcs[i] = a, b, round(32 * log((1 - p) / p)), mask
        if b == -1:
            bound[a] = mask
        else:
            if pos[b][0] - pos[a][0] > (2 if key[1] else 1):
                raise ValueError("unexpected temporal link")
            near[a][b] = near[b][a] = mask
    return Sheet(incoming, outgoing, pos, cuts, near, bound, ambiguous, silent, arcs)


class Join:
    """Two adjacent sheets share one row. Bits 14..27 address the next bank."""

    def __init__(self, d, key, following, receiver_rounds=None):
        def get(k):
            return sheet(d, k, receiver_rounds if k == PARK else None)

        a = self.a = get(key)
        self.key, self.following, self.d = key, following, d
        n = self.n = a.n
        self.end = n
        self.cuts = a.cuts + [n] * d
        self.pos, self.near, self.bound = a.pos[:n], a.near[:n], a.bound.copy()
        if following is ...:
            # The master has not issued a successor. Until that point
            # the rolling stencil lies strictly inside this sheet.
            return
        if following is None:
            if a.outgoing:
                raise ValueError("open port without next template")
            return
        b = get(following)
        if a.outgoing != b.incoming or not b.incoming:
            raise ValueError("incompatible sheets")
        self.cuts = a.cuts + [n + k for k in b.cuts[1 : d + 1]]
        self.end = self.cuts[-1]
        # Static routes may refer to later geometry, never to later hits.
        for i in range(b.cuts[min(b.nt, 2 * d + 2)]):
            t, x, y = b.pos[i]
            self.pos.append((t + a.nt, x, y))
            links = a.near[n + i].copy() if i < len(b.incoming) else {}
            # Prefer the incoming convention on shared edges. Keep
            # edges unique to the departing mixed Y source.
            links.update({n + v: m << WIDTH for v, m in b.near[i].items()})
            self.near.append(links)
            if i in b.bound:
                self.bound[n + i] = b.bound[i] << WIDTH

    def routes(self, a, distance):
        """First-arrival XOR messages over sorted ports. Never relay via a boundary."""
        lower = self.n if a >= self.n else 0
        seen = {a}
        todo = deque([(a, 0, 0)])
        while todo:
            v, m, r = todo.popleft()
            yield v, m, r
            if r == distance:
                continue
            for w, tag in sorted(self.near[v].items()):
                if w not in seen and lower <= w < len(self.pos):
                    seen.add(w)
                    todo.append((w, m ^ tag, r + 1))


class Rolling:
    """Signed version of walk_surgery.Front followed by expanding waves."""

    front_delay = 2
    guard_double = False
    promote_second = False
    trace = None

    def __init__(self, g, stats):
        self.g, self.stats = g, stats
        self.q, self.hints, self.up = {}, {}, {}
        self.pred = [0] * (2 * WIDTH)
        self.t = 0

    def _hint(self, v, m, bits):
        if bits:
            table = self.hints.setdefault(v, {})
            table[m] = table.get(m, 0) | bits

    def _assign(self, kind, a, b, mask, bits):
        if bits:
            flip(self.pred, mask, bits)
            if self.trace is not None:
                self.trace(kind, a, b, mask, bits)

    def _front(self, r):
        q, g = self.q, self.g
        pos, near, bound = g.pos, g.near, g.bound
        old = sorted(v for v in q if pos[v][0] == r)
        if not old:
            return
        unit, double, exits = [], [], {}
        for a in old:
            floor = g.n if a >= g.n else 0
            if a in bound:
                exits[a] = bound[a]
            two = {}
            for v, m in near[a].items():
                if v < floor:
                    continue
                if v in q and (pos[a], a) < (pos[v], v) and q[a] & q[v]:
                    unit.append((color(pos[a], pos[v]) if pos[a] != pos[v] else (0,) * 4, a, v, m))
                if not self.promote_second and v in bound and a not in bound:
                    h = m ^ bound[v]
                    exits[a] = min(h, exits.get(a, h))
                for b, s in near[v].items():
                    if b in q and b not in near[a] and (pos[a], a) < (pos[b], b) and q[a] & q[b]:
                        two[b] = min(m ^ s, two.get(b, m ^ s))
            double += [
                (color(pos[a], pos[b]) if pos[a] != pos[b] else (0,) * 4, a, b, m)
                for b, m in two.items()
            ]
        if unit:
            counts = {}
            for v in {v for _, a, b, _ in unit for v in (a, b)}:
                one = two = three = 0
                for w in near[v]:
                    bits = q.get(w, 0)
                    three |= two & bits
                    two |= one & bits
                    one |= bits
                counts[v] = (two, three)
            unit.sort()
            for i in range(3):
                for _, a, b, m in unit:
                    take = q[a] & q[b]
                    if i < 2:
                        take &= ~(counts[a][i] & counts[b][i])
                    if not take:
                        continue
                    q[a] ^= take
                    q[b] ^= take
                    self._assign("unit", a, b, m, take)
                    if a < g.n <= b:
                        self.stats["straddling_pairs"] += take.bit_count()
                    for u, v in ((a, b), (b, a)):
                        if u in bound:
                            for w, s in near[v].items():
                                self._hint(w, bound[u] ^ m ^ s, take & q.get(w, 0))
        for _, a, b, m in sorted(double):
            take = q[a] & q[b]
            if take and self.guard_double and pos[b][0] > r:
                for v in near[b]:
                    take &= ~q.get(v, 0)
            if not take:
                continue
            if a in bound and pos[b][0] != r:
                self._hint(b, bound[a] ^ m, take)
                continue
            q[a] ^= take
            q[b] ^= take
            self._assign("double", a, b, m, take)
            if a < g.n <= b:
                self.stats["straddling_pairs"] += take.bit_count()
        for a in old:
            bits = q.pop(a)
            for m, h in sorted(self.hints.pop(a, {}).items()):
                self._assign("hint", a, -1, m, bits & h)
                bits &= ~h
            if a in exits:
                self._assign("exit", a, -1, exits[a], bits)
            elif bits:
                self.up[a] = bits
                self.stats["promotions"] += bits.bit_count()
        self.q = {v: b for v, b in q.items() if b}
        self.hints = {v: h for v, h in self.hints.items() if v in self.q}

    def _waves(self, r):
        g, up = self.g, self.up
        for a in sorted(v for v in up if g.pos[v][0] == r):
            bits = up.pop(a)
            if not bits:
                continue
            # A front retirement at s is visible by s+2. The wave from
            # the older charge can meet promotions through r+d-2.
            exit_mask = None
            for b, m, k in g.routes(a, g.d - 2):
                if b in g.bound and exit_mask is None and k + 1 <= g.d - 2:
                    exit_mask = m ^ g.bound[b]
                take = bits & up.get(b, 0)
                if take:
                    bits ^= take
                    up[b] ^= take
                    self._assign("wave", a, b, m, take)
                    self.stats["wave_pairs"] += take.bit_count()
                    if a < g.n <= b:
                        self.stats["straddling_wave_pairs"] += take.bit_count()
                    if not bits:
                        break
            if bits:
                if exit_mask is None:
                    # The fixed exit through empty sites is a ROM operation.
                    for v, m, k in g.routes(a, None):
                        if v in g.bound:
                            exit_mask = m ^ g.bound[v]
                            break
                if exit_mask is None:
                    raise ValueError("no absorbing boundary")
                self._assign("wide_exit", a, -1, exit_mask, bits)
                self.stats["wave_exits"] += bits.bit_count()
        self.up = {v: b for v, b in up.items() if b}

    def push(self, hits):
        t, g = self.t, self.g
        if any(not g.cuts[t] <= v < g.cuts[t + 1] for v in hits):
            raise ValueError("wrong detector row")
        if hits:
            self.stats["hits"] += sum(b.bit_count() for b in hits.values())
            self.q.update(hits)
        if self.q and t >= self.front_delay:
            self._front(t - self.front_delay)
        if self.up and t >= g.d:
            self._waves(t - g.d)
        self.t += 1

    def advance(self, hits):
        """Read the unseen suffix plus the new head."""
        g = self.g
        start = g.cuts[self.t]
        if any(not 0 <= v < g.end - start for v in hits):
            raise ValueError("wrong suffix")
        rows = {}
        for v, bits in hits.items():
            a = start + v
            rows.setdefault(g.pos[a][0], {})[a] = bits
        for t in range(self.t, g.a.nt + g.d):
            self.push(rows.get(t, {}))
        if any(v < g.n for v in self.q.keys() | self.up.keys()):
            raise ValueError("missed packet deadline")
        return self.pred[:WIDTH]


def _packed(events):
    """Sparse simulation of parallel input wires, one bit per shot."""
    out = {}
    if events.shape[0] < 16:
        for i, v in zip(*events.nonzero()):
            v = int(v)
            out[v] = out.get(v, 0) | (1 << int(i))
    else:
        for v in np.flatnonzero(events.any(axis=0)):
            out[int(v)] = int.from_bytes(np.packbits(events[:, v], bitorder="little"), "little")
    return out


def _unpack(words, count):
    buf = b"".join(w.to_bytes((count + 7) // 8, "little") for w in words)
    padded = np.frombuffer(buf, dtype=np.uint8).reshape(len(words), -1)
    return np.unpackbits(padded, axis=1, count=count, bitorder="little").T


class DualMachine(Machine):
    """Keep a separate live register file for each independently branching shot."""

    decoder_name = "dual"
    rolling = Rolling

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.d < 3 or self.d % 2 == 0:
            raise ValueError("need odd d >= 3")
        self.live = {}
        self.stats = Counter()

    def resources(self):
        return dict(self.stats)

    def make_decoder(self, key, following):
        if (key, following) not in self.decoders:
            self.decoders[key, following] = Join(self.d, key, following, self.receiver_rounds)
        return self.decoders[key, following]

    def decode(self, key, following, events, out):
        return self.decode_rows(key, following, events, out, np.arange(len(events)))

    def decode_rows(self, key, following, events, out, ids):
        g = self.make_decoder(key, following)
        if events.shape != (len(ids), g.end) or out != len(g.a.outgoing):
            raise ValueError("wrong decoder geometry")
        line = self.rolling(g, self.stats)
        if key[0] != "INIT":
            line.t = self.d
            for lane, i in enumerate(ids):
                k, charges, hints, up, packet = self.live.pop(int(i))
                if k != key:
                    raise ValueError("stale branch")
                bit = 1 << lane
                for v in charges:
                    line.q[v] = line.q.get(v, 0) | bit
                for v, m in hints:
                    line._hint(v, m, bit)
                for v in up:
                    line.up[v] = line.up.get(v, 0) | bit
                flip(line.pred, packet, bit)
        elif any(int(i) in self.live for i in ids):
            raise ValueError("unfinished stream")
        # No outgoing-probe correction and no second pass over the prefix.
        start = g.cuts[line.t]
        self.stats["rows"] += (g.a.nt - line.t + (self.d if following else 0)) * len(ids)
        result = line.advance(_packed(events[:, start:]))
        pred = np.zeros((len(ids), WIDTH + out), np.uint8)
        pred[:, :WIDTH] = _unpack(result, len(ids))
        self.stats["packets"] += len(ids)
        if following is not None:
            packets = _unpack(line.pred[WIDTH:], len(ids)) @ (1 << np.arange(WIDTH))
            self.stats["pending_packets"] += int(np.count_nonzero(packets))
            for lane, i in enumerate(ids):
                bit = 1 << lane
                charges = [v - g.n for v, b in line.q.items() if b & bit]
                hints = [
                    (v - g.n, (m >> WIDTH) ^ forward(m & MASK, following[0]))
                    for v, h in line.hints.items()
                    for m, b in h.items()
                    if b & bit & line.q[v]
                ]
                up = [v - g.n for v, b in line.up.items() if b & bit]
                self.stats["live_hits"] += len(charges)
                self.stats["live_promotions"] += len(up)
                self.live[int(i)] = (following, charges, hints, up, int(packets[lane]))
        elif line.up or line.q or any(line.pred[WIDTH:]):
            raise ValueError("unclosed stream")
        return pred
