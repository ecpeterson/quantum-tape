"""Measure how well the moving head can choose a downstream branch.

    python -m php.walk_inline -d 5 --shots 20000

Test incoming ZZ in the Z-basis truth-table experiment. PyMatching and
the local rules receive exactly the same prefix, ending with a live patch.
Bit k of an integer is shot k. No decoder knows the actual sign error.
"""
import argparse
from collections import defaultdict, deque
import json

import numpy as np

from .walk_ca import Schedule, SeamCA, parity, union
from .walk_decode import Decoder
from .walk_prefix import gauge, prefix
from .walk_ring import Ring


def pack(data):
    """Pack a shot-by-detector bool matrix into one bitset per detector."""
    return [int.from_bytes(row, 'little') for row in np.packbits(data.T, axis=1, bitorder='little')]


class Wiring:
    """Compile fixed local tables, with no dependence on any sampled events."""

    def __init__(self, ring, hold=None, p=.001):
        self.ring = ring
        self.hold = ring.distance if hold is None else hold
        self.dec = Decoder(prefix(ring, self.hold, hold=self.hold), p)
        self.raw, self.selected = gauge(self.dec, ring)
        self.rounds = [[] for _ in range(ring.before + self.hold)]
        self.records = [[] for _ in self.rounds]
        for m, (tick, _, _) in enumerate(self.dec.measurements):
            self.records[tick//6-1].append(m)
        self.loc = {}
        for v, coords in self.dec.circuit.get_detector_coordinates().items():
            x, y, t, b = map(int, coords)
            if b == 0:
                self.loc[v] = ((x-t) % ring.width // 2, (y-t%2)//2, t)
                self.rounds[t].append(v)
        self.neighbors = defaultdict(set)
        self.boundary = {}
        for u, v, _, mask in self.dec.edges:
            if u not in self.loc:
                continue
            marked = mask ^ (u in self.selected) ^ (v in self.selected)
            if v == -1:
                self.boundary[u] = marked
                continue
            du, dv = self.loc[u], self.loc[v]
            if (marked or abs(du[2]-dv[2]) > 1 or
                    abs(du[0]-dv[0]) + abs(du[1]-dv[1]) > 2):
                raise ValueError("nonlocal or sign-changing internal edge")
            self.neighbors[u].add(v)
            self.neighbors[v].add(u)

        # Radius two in the bulk graph. A boundary is a termination,
        # never an instantaneous link along an entire patch edge.
        self.near = {}
        self.second = {}
        for v, nbr in self.neighbors.items():
            self.near[v] = (nbr.union(*(self.neighbors[u] for u in nbr))) - {v}
            ends = {self.boundary[u] for u in nbr if u in self.boundary}
            if len(ends) == 1:
                self.second[v] = ends.pop()

    def singles(self):
        """Distinct nontrivial Z signatures of single channel faults, before decomposition."""
        patterns = {}
        for op in self.dec.noisy.detector_error_model().flattened():
            if op.type != "error":
                continue
            targets = op.targets_copy()
            vs = tuple(n.val for n in targets if n.is_relative_detector_id() and n.val in self.loc)
            bit = any(n.is_logical_observable_id() for n in targets)
            if len(vs) > 2 or (not vs and bit) or patterns.setdefault(vs, bit) != bit:
                raise ValueError("ambiguous or non-graphlike Z signature")
        patterns.pop((), None)
        words = [0] * len(self.dec.checks)
        actual = 0
        for i, (vs, bit) in enumerate(patterns.items()):
            for v in vs:
                words[v] |= 1 << i
            actual |= int(bit) << i
        return words, actual, len(patterns)


class Stream:
    """One bounded-radius pass, optionally followed by the delayed-seam CA.

    A round is a dict {detector: bitset}. Keep the unmodified neighborhood
    of each center. At the open cut, absent rounds are empty. The order
    within one round is immaterial, as every site sees the same old state.
    """
    def __init__(self, wiring, *, radius=4, schedule=None):
        if radius not in (0, 2, 4):
            raise ValueError("choose radius 0, 2 or 4")
        self.w = wiring
        self.t = 0
        self.radius = radius
        self.queue = deque()
        self.live = {}
        self.residual = self.flips = 0
        if schedule and schedule.cuts[-1] < wiring.hold:
            raise ValueError("cut comes after the CA deadline")
        r = wiring.ring
        self.ca = SeamCA(r.distance, r.before, schedule) if schedule else None

    def _isolated(self, v, bits):
        # An isolated pair two edges apart can result from two faults
        # whose middle event cancels. Both ends must see only each other.
        boundary = self.w.boundary
        if self.radius == 4:
            near = self.w.near
            if v not in boundary:
                boundary = self.w.second
            for u in near[v] - self.w.neighbors[v]:
                pair = bits & self.live.get(u, 0)
                if pair:
                    others = (near[v] | near[u]) - {v, u}
                    pair &= ~union(self.live.get(n, 0) for n in others)
                    bits &= ~pair
        return self._terminate(v, bits, boundary)

    def _terminate(self, v, bits, boundary):
        if v not in boundary:
            return bits
        if boundary[v]:
            self.flips ^= bits
        return 0

    def _explain(self, component):
        """Smallest components explainable by at most two channel faults.

        A marked absorption is charged only at its chosen vertex.
        Return None for even pairs, a vertex for a triple, or -1 on failure.
        """
        adj = self.w.neighbors
        if len(component) == 2:
            return None
        a, b, c, *tail = sorted(component)
        for x, y, z in ((a, b, c), (b, c, a), (c, a, b)):
            if z in adj[y]:
                if not tail and x in self.w.boundary:
                    return x
                if tail and tail[0] in adj[x]:
                    return None
        return -1

    def _filtered(self, v):
        bits = self.live[v]
        if not self.radius or not bits:
            return bits
        # Enumerate simultaneous connected hit sets in the fixed ball.
        # Expanding one more edge verifies isolation. Stop at the first
        # excess hit, leaving that whole component for the next stage.
        residual = 0
        stack = [(bits, {v}, set(self.w.neighbors[v]), set())]
        while stack:
            bits, group, todo, absent = stack.pop()
            while bits and todo:
                u = todo.pop()
                hit = bits & self.live.get(u, 0)
                if hit:
                    if len(group) == self.radius:
                        residual |= hit
                    else:
                        grow = todo | (self.w.neighbors[u] - group - absent)
                        stack.append((hit, group | {u}, grow, absent.copy()))
                    bits &= ~hit
                absent.add(u)
            if bits and len(group) == 1:
                residual |= self._isolated(v, bits)
            elif bits:
                endpoint = self._explain(group)
                if endpoint == -1:
                    residual |= bits
                elif endpoint == v and self.w.boundary[v]:
                    self.flips ^= bits
        return residual

    def push(self, events):
        """Push only newly reported Z events. No random access to older data."""
        if self.t >= len(self.w.rounds) + self.radius:
            raise ValueError("stream already ended")
        cols = self.w.rounds[self.t] if self.t < len(self.w.rounds) else ()
        self.live.update({v: events.get(v, 0) for v in cols})
        self.queue.append(cols)
        self.t += 1
        if self.t <= self.radius:
            return
        cells = {}
        d = self.w.ring.distance
        for v in self.queue[-self.radius-1]:
            bits = self._filtered(v)
            if bits:
                self.residual |= bits
                i, j, _ = self.w.loc[v]
                q = i - int(i > d), j//2
                cells[q] = cells.get(q, 0) ^ bits
        if self.ca:
            self.ca.push(cells)
        if len(self.queue) == 2*self.radius+1:
            for v in self.queue.popleft():
                del self.live[v]

    def finish(self):
        if self.t != len(self.w.rounds):
            raise ValueError("incomplete detector stream")
        for _ in range(self.radius):
            self.push({})
        if self.ca:
            # Optional extra classical processing on a frozen prefix.
            # No new detectors, and no claim that the actual two patches
            # remain merged or that a split has been decoded.
            for _ in range(self.ca.cuts[-1] - self.w.hold):
                self.ca.push({})
            return self.flips ^ self.ca.sign, self.ca.reject
        return self.flips, self.residual


class Meter:
    """Raw measurement interface. A result is valid only on unflagged lanes.

    Words may be ordinary zero/one bits for a single run. The scalar XOR
    and OR accumulators model reductions, without charging the wire delay.
    """
    def __init__(self, wiring, **settings):
        self.w = wiring
        self.stream = Stream(wiring, **settings)
        self.raw = 0
        self.previous = {}

    def push(self, bits):
        """Consume one physical round in measurement order."""
        t = self.stream.t
        if t >= len(self.w.records):
            raise ValueError("measurement record complete")
        current = dict(zip(self.w.records[t], map(int, bits), strict=True))
        self.raw ^= parity(b for m, b in current.items() if m in self.w.raw)
        record = self.previous | current
        self.stream.push({v: parity(record[m] for m in self.w.dec.checks[v])
                          for v in self.w.rounds[t]})
        self.previous = current

    def finish(self):
        correction, flags = self.stream.finish()
        return self.raw ^ correction, flags


def local(wiring, words, radius=4, schedule=None):
    """Return the predicted *original* ZZ flip mask and the flag mask."""
    stream = Stream(wiring, radius=radius, schedule=schedule)
    for cols in wiring.rounds:
        stream.push({v: words[v] for v in cols})
    guess, flags = stream.finish()
    return guess ^ parity(words[v] for v in wiring.selected), flags


def metrics(guess, flags, truth):
    return dict(wrong=((guess ^ truth) & ~flags).bit_count(), flagged=flags.bit_count())


def check_pairs(wiring):
    """Exercise every XOR of two distinct Z signatures in packed batches."""
    words, truth, n = wiring.singles()
    low = (1 << n) - 1
    result = dict(pairs=n*(n-1)//2, wrong=0, flagged=0)
    for start in range(0, n, 32):
        # Row i = all single signatures XOR the same fixed signature i.
        indices = range(start, min(start+32, n))
        copy = sum(1 << (n*k) for k in range(len(indices)))
        upper = sum(((low >> (i+1)) << (i+1)) << (n*k) for k, i in enumerate(indices))

        def rows(word):
            flips = sum(1 << (n*k) for k, i in enumerate(indices) if (word >> i) & 1)
            return ((word * copy) ^ (flips * low)) & upper

        guess, flags = local(wiring, [rows(w) for w in words])
        result['wrong'] += ((guess ^ rows(truth)) & ~flags).bit_count()
        result['flagged'] += flags.bit_count()
    return result


def benchmark(d, shots, p=.001, seed=420, schedule=Schedule()):
    """Matched samples at two exit times. Every flag counts against success."""
    if shots < 1 or p <= 0:
        raise ValueError("positive shot count and noise rate required")
    ring = Ring(d)
    for hold in sorted({d, schedule.cuts[-1]}):
        w = Wiring(ring, hold, p)
        dec = w.dec
        methods = dict(filtered=(4, None))
        if hold <= schedule.cuts[-1]:
            methods.update(ca=(0, schedule), hybrid=(4, schedule))
        words, truth, n = w.singles()
        singles = {name: metrics(*local(w, words, *args), truth)
                   for name, args in methods.items()}
        sampler = dec.noisy.compile_detector_sampler(seed=seed)
        stats = {name: dict(wrong=0, flagged=0) for name in [*methods, 'mwpm']}
        fallback = dict.fromkeys(methods, 0)
        for start in range(0, shots, 16384):
            dets, obs = sampler.sample(min(shots-start, 16384), separate_observables=True)
            missed, = pack(dec.matching.decode_batch(dets) ^ obs)
            stats['mwpm']['wrong'] += missed.bit_count()
            words = pack(dets)
            truth, = pack(obs)
            for name, args in methods.items():
                guess, flags = local(w, words, *args)
                result = metrics(guess, flags, truth)
                fallback[name] += result['wrong'] + (flags & missed).bit_count()
                for key, value in result.items():
                    stats[name][key] += value
        yield dict(d=d, hold=hold, before=ring.before, p=p, shots=shots, seed=seed,
                   signatures=n, isolated=singles, sample=stats,
                   wrong_with_matching_on_flags=fallback)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('-d', '--distance', type=int, nargs='+', default=[5])
    parser.add_argument('--shots', type=int, default=10000)
    parser.add_argument('--seed', type=int, default=420)
    parser.add_argument('--p', type=float, default=.001)
    parser.add_argument('--pairs', action='store_true',
                        help='exhaust two-signature combinations for the radius-four pass instead')
    args = parser.parse_args()
    for distance in args.distance:
        if args.pairs:
            print(json.dumps(dict(d=distance, **check_pairs(Wiring(Ring(distance))))), flush=True)
            continue
        for row in benchmark(distance, args.shots, args.p, args.seed):
            print(json.dumps(row), flush=True)


if __name__ == '__main__':
    main()
