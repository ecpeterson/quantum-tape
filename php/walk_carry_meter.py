"""Sliding raw-report taps and cyclic result storage for successive ZZs."""

from .walk_ca import parity
from .walk_carry import Carry
from .walk_surgery_meter import MeasurementPlan


class Taps:
    """Static control tables. No data-dependent routing or sign values."""

    def __init__(self, g):
        plan = MeasurementPlan(g)
        r = g.ring
        m = len(r.pairs)
        self.ids = plan.ids
        self.checks = plan.checks
        signs = [set() for _ in range(g.n)]
        for q, indices in plan.taps.items():
            for i in indices:
                signs[i].add(q)
        self.out = [[] for row in plan.ids]
        self.extra = {}
        for t, row in enumerate(plan.ids):
            self.out[t] = [sorted(s.intersection(row)) for s in signs[m:]]
        for j, (t, p) in enumerate(zip(r.starts, r.pairs)):
            # Raw ZZ = two accumulated incoming frames + a local adjustment
            # using the previous left checks and this round's new seam.
            old = set(range(plan.ids[t][0]))
            extra = signs[j] ^ ((signs[m + p] ^ signs[m + p + 1]) & old)
            available = set(plan.ids[t])
            if t:
                available.update(plan.ids[t - 1])
            if not extra <= available:
                raise ValueError("historical ZZ tap")
            self.extra[t] = sorted(extra)


class CarryMeter:
    """One arrival per physical round. Emitted bits leave this object."""

    def __init__(self, g):
        if g.trial != "ZZ":
            raise ValueError("need a Z measurement stream")
        self.decoder = Carry(g)
        self.plan = Taps(g)
        self.previous = {}
        self.raw = [0] * self.decoder.compiled.n
        self.closed = False

    def clock(self, bits=None):
        dec = self.decoder
        t = dec.t
        if self.closed:
            raise ValueError("past terminal readout")
        if t < dec.g.nt:
            if bits is None:
                raise ValueError("missing physical reports")
            current = dict(zip(self.plan.ids[t], map(int, bits), strict=True))
            records = self.previous | current

            def xor(ms):
                return parity(records[q] for q in ms)

            if t in dec.start:
                j = dec.start[t]
                b = dec.offset + dec.g.ring.pairs[j]
                self.raw[dec.slot(j)] = self.raw[b] ^ self.raw[b + 1] ^ xor(self.plan.extra[t])
            for i, ms in enumerate(self.plan.out[t]):
                self.raw[dec.offset + i] ^= xor(ms)
            hits = {v: xor(self.plan.checks[v]) for v in dec.g.slices[t].sites}
            self.previous = current
        else:
            if bits is not None:
                raise ValueError("past terminal readout")
            hits = {}
        result = dec.clock(hits)
        self.closed = dec.drained()
        if result is not None:
            j, b = result
            return j, b ^ self.raw[dec.slot(j)]
        return None

    def outputs(self):
        if not self.closed:
            raise ValueError("still processing")
        dec = self.decoder
        return [
            a ^ b for a, b in zip(self.raw[dec.offset :], dec.frame[dec.offset :])
        ], dec.stack.occupied()


def read(g, words):
    dev = CarryMeter(g)
    log = []
    for ids in dev.plan.ids:
        result = dev.clock([words[q] for q in ids])
        if result is not None:
            log.append(result)
    while not dev.closed:
        result = dev.clock()
        if result is not None:
            log.append(result)
    out, pending = dev.outputs()
    return [b for _, b in log] + out, pending
