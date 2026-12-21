"""Three moving ZZ surgeries with slower, coarser message layers.

The two-tick signed filter and raw parity taps are from walk_carry.
Each bit of a Python integer represents an independent shot. Positions
are co-moving. Physical reports advance on every push, including when
parents skip their update. No hidden input bits enter the decoder.
"""

import argparse
import json
from pathlib import Path

from .walk_ca import _drift, _step, union
from .walk_carry import Carry, CarryGeometry, RegisterGeometry
from .walk_carry_demo import sample
from .walk_carry_meter import CarryMeter, Taps
from .walk_hierarchy import deadline, levels
from .walk_inline import pack
from .walk_sequence import single_station
from .walk_surgery import Front, flip
from .walk_surgery_meter import hidden_inputs


def delays(layout, d):
    """Nominal defect age excluding phase alignment plus the old lip guard."""
    travel = 2
    lags = []
    for level in layout:
        lags.append(travel + min(travel, (d + 1) // 2))
        travel += (level.timer + 2) * level.stride
    return lags


def _xor(dest, q, bits):
    result = dest.get(q, 0) ^ bits
    if result:
        dest[q] = result
    else:
        dest.pop(q, None)


class Strip:
    """Independent registers for each level of the co-moving strip.

    One patch occupies x=1..w. Its optional right seam has x=w+1.
    Two staggered seam columns are folded into this single column only
    after the filter. A promotion never rounds across an interface.
    """

    def __init__(self, g, timer):
        self.g = g
        r = g.ring
        self.layout = levels(r.distance, timer)
        self.lags = delays(self.layout, r.distance)
        self.active = {t + j: p for t, p in zip(r.starts, r.pairs) for j in range(r.distance)}
        self.layers = [[{} for _ in range(4)] for _ in self.layout]
        self.inbox = [{} for _ in self.layout]
        self.pipes = [[{}, {}] for _ in self.layout]
        self.reached = [0] * len(self.layout)
        self.pred = [0] * g.n

    def occupied(self):
        return (
            union(union(a.values()) for fields in self.layers for a in fields[0].values())
            | union(union(b.values()) for b in self.inbox)
            | union(union(p.values()) for pipe in self.pipes for p in pipe)
        )

    def _absorb(self, k, t, i, bits):
        if bits:
            flip(self.pred, self.g.upper(i, t - self.lags[k], t), bits)

    def _receive(self, k, t, x, y, m):
        d = self.layout[k].w + 1
        if x % d == 0 and self.active.get(t - self.lags[k]) != x // d - 1:
            # The arrival sees the current seam even on an idle parent clock.
            self._absorb(k, t, x // d, m)
        else:
            _xor(self.inbox[k], (x, y), m)

    def _fire(self, k, t):
        l = self.layout[k]
        d = l.w + 1
        partner = self.active.get(t - self.lags[k])
        parts = {}
        # Partition by connected physical patches. Purge an expired seam
        # before activating the next partner. Persistent fields survive.
        for f, field in enumerate([*self.layers[k], self.inbox[k]]):
            for (x, y), value in field.items():
                if x % d == 0 and x // d - 1 != partner:
                    if f in (0, 4):
                        self._absorb(k, t, x // d, value if f == 4 else union(value.values()))
                    continue
                p = (x - 1) // d
                if partner is not None and p == partner + 1:
                    p = partner
                if p not in parts:
                    parts[p] = [{}, {}, {}, {}, {}]
                parts[p][f][x - p * d, y] = value
        self.inbox[k] = {}
        placed = [{}, {}, {}, {}]
        up = {}
        for p, (*fields, arrivals) in parts.items():
            joined = partner == p
            self.reached[k] |= union(arrivals.values())
            if (t // l.stride) % 10 == 1:
                for (x, _), ages in fields[0].items():
                    if x == 1:
                        self._absorb(k, t, p, union(ages.values()))
                    if x == 2 * d - 1:
                        self._absorb(k, t, p + 2, union(ages.values()))
                fields, exits = _drift(fields, d, joined)
                self._absorb(k, t, p + 1, exits)
            for sub in range(3):
                fields, leaving, exits = _step(
                    fields,
                    arrivals if not sub else {},
                    d,
                    joined,
                    l.timer or None,
                    bool(sub),
                    True,
                    height=l.h,
                )
                self._absorb(k, t, p + 1, exits)
                for (x, y), bits in leaving.items():
                    up[x + p * d, y] = bits
            for dest, source in zip(placed, fields):
                for (x, y), ages in source.items():
                    dest[x + p * d, y] = ages
        self.layers[k] = placed
        return up

    def push(self, t, promoted):
        for a, bits in promoted.items():
            self._receive(0, t, *self.g.site(a), bits)
        for k, l in enumerate(self.layout):
            if t % l.stride:
                continue
            up = self._fire(k, t)
            if l.timer:
                arrived, other = self.pipes[k]
                self.pipes[k] = [other, up]
                for (x, y), bits in arrived.items():
                    p, col = divmod(x, l.w + 1)
                    # A seam maps to a seam, even for incomplete blocks.
                    xx, yy = l.parent((col, y)) if col else (0, y // 2)
                    self._receive(k + 1, t, p * (self.layout[k + 1].w + 1) + xx, yy, bits)


class Decoder(Carry):
    """Use Carry's launch and emission logic with a coarsened strip."""

    def __init__(self, g, *, reuse=True, timer=10):
        if g.trial != "ZZ":
            raise ValueError("only ZZ on Z inputs")
        self.g = g
        self.t = 0
        self.reuse = reuse
        self.stack = Strip(g, timer)
        self.lag = max(6, self.stack.lags[-1])
        self.compiled = RegisterGeometry(g, self.lag) if reuse else g
        self.front = Front(self.compiled)
        self.stack.g = self.compiled
        self.stack.pred = self.front.pred
        self.frame = self.front.pred
        self.offset = self.compiled.bank if reuse else len(g.ring.pairs)
        self.start = {a: j for j, a in enumerate(g.ring.starts)}
        self.deadline = {t + self.lag - 1: j for t, j in self.start.items()}
        self.up = {}
        self.last = deadline(self.stack.layout, g.nt - 1) + 1
        if g.ring.starts[-1] + g.ring.distance + self.lag > g.nt:
            raise ValueError("allow enough ordinary walking for all delayed splits before readout")

    def drained(self):
        return self.t >= self.last


class Meter(CarryMeter):
    """CarryMeter.clock sees only the current reports and stored history."""

    def __init__(self, g, *, timer=10):
        self.decoder = Decoder(g, timer=timer)
        self.plan = Taps(g)
        self.previous = {}
        self.raw = [0] * self.decoder.compiled.n
        self.closed = False


def geometry(d, gap=None, *, pairs=(0, 1, 0), timer=10):
    lag = delays(levels(d, timer), d)[-1]
    return CarryGeometry(d, pairs=pairs, after=lag + 2, gap=gap)


def replay(g, words, *, timer=10):
    """Uncompressed check. Later absorption and drain must preserve every emission."""
    dec = Decoder(g, reuse=False, timer=timer)
    issued = []
    for row in g.slices:
        out = dec.clock({a: words[a] for a in row.sites if words[a]})
        if out is not None:
            issued.append(out)
    _, out, pending = dec.finish()
    if [v for _, v in issued] + out != dec.frame:
        raise AssertionError("the full-history correction changed after emission")
    return dec.frame, pending


def meter(g, words, *, timer=10, watch=None):
    dev = Meter(g, timer=timer)
    dec = dev.decoder
    issued = []
    active = []
    while not dev.closed:
        t = dec.t
        out = dev.clock([words[q] for q in dev.plan.ids[t]] if t < g.nt else None)
        if out is not None:
            issued.append(out[1])
            active.append(dec.stack.occupied())
        if watch is not None:
            watch(t, dev, out)
    outputs, pending = dev.outputs()
    return issued + outputs, pending, active, dec.stack.reached


def trial(g, p, shots, seed, *, timer=10):
    samples = hidden_inputs(g, p).compile_sampler(seed=seed).sample(shots)
    m = g.circuit.num_measurements
    bits = samples[:, :m].copy()
    end = {s + g.ring.distance - 1: j for j, s in enumerate(g.ring.starts)}
    at_split = []
    changed_late = []

    def monitor(t, dev, out):
        if t in end:
            i = dev.decoder.slot(end[t])
            at_split.append(dev.raw[i] ^ dev.decoder.frame[i])
        if out is not None:
            changed_late.append((at_split[out[0]] ^ out[1]).bit_count())

    result, pending, active, reached = meter(g, pack(bits), timer=timer, watch=monitor)
    hits, raw = g.circuit.compile_m2d_converter().convert(
        measurements=bits, separate_observables=True
    )
    pred, remaining = replay(g, pack(hits), timer=timer)
    if remaining != pending or [a ^ b for a, b in zip(pack(raw), pred, strict=True)] != result:
        raise AssertionError("cyclic raw decoder disagrees with full mask audit")
    inputs = pack(samples[:, m:])
    truth = [inputs[p] ^ inputs[p + 1] for p in g.ring.pairs] + inputs
    errors = [a ^ b for a, b in zip(truth, result, strict=True)]
    return dict(
        shots=shots,
        seed=seed,
        p=p,
        wrong_by_sign=[x.bit_count() for x in errors],
        wrong_zz=union(errors[: len(g.ring.pairs)]).bit_count(),
        wrong_any=union(errors).bit_count(),
        unfinished=pending.bit_count(),
        changed_since_bridge=changed_late,
        active_at_commit=[a.bit_count() for a in active],
        ever_reached=[a.bit_count() for a in reached],
        audit_disagreements=0,
    )


def metadata(g):
    dec = Decoder(g)
    r = g.ring
    return dict(
        d=r.distance,
        starts=r.starts,
        pairs=r.pairs,
        bridge_x=r.bridge_x,
        slots=dec.offset,
        levels=[vars(l) for l in dec.stack.layout],
        lags=dec.stack.lags,
        commits=list(dec.deadline),
        readout=r.steps,
        drain_through=dec.last - 1,
    )


def witness(g):
    """Five injected idles on actual rails. Save live frames before unblinding."""
    words, faults = sample(g)
    log = []
    committed = [None] * len(g.ring.pairs)
    raw = [None] * len(committed)

    def watch(t, dev, out):
        dec = dev.decoder
        stack = dec.stack
        patches = dec.frame[dec.offset :]
        if t in dec.start:
            j = dec.start[t]
            raw[j] = dev.raw[dec.slot(j)]
        if out is not None:
            committed[out[0]] = out[1]
        interim = [
            dec.frame[dec.slot(j)] if t >= s else patches[p] ^ patches[p + 1]
            for j, (p, s) in enumerate(zip(g.ring.pairs, g.ring.starts))
        ]
        log.append(
            dict(
                t=t,
                raw=raw.copy(),
                corrections=interim,
                patches=patches,
                committed=committed.copy(),
                physical=stack.active.get(t),
                front=[g.pos[v] for v in dec.front.q],
                scales=[
                    dict(
                        fire=t % l.stride == 0,
                        joined=stack.active.get(t - stack.lags[k]),
                        charges=sorted(stack.layers[k][0]),
                        waiting=sorted(stack.inbox[k]),
                        flight=[sorted(p) for p in stack.pipes[k]],
                    )
                    for k, l in enumerate(stack.layout)
                ],
            )
        )

    result, pending, active, reached = meter(g, words[:-3], watch=watch)
    a, b, c = map(int, words[-3:])
    truth = [a ^ b, b ^ c, a ^ b, a, b, c]
    if pending or result != truth:
        raise AssertionError("unexpected witness outputs")
    return dict(
        **metadata(g),
        faults=faults,
        truth=truth,
        decoded=result,
        active_at_commit=active,
        ever_reached=reached,
        frames=log,
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--shots", type=int, default=4096)
    p.add_argument("--save", type=Path, default=Path("docs/walk-hierarchy-carry.json"))
    a = p.parse_args()
    results = []
    record = {"runs": results}
    for d, kind, gap in [
        (7, "pitch", None),
        (7, "immediate", 0),
        (7, "station", single_station(7)),
        (9, "pitch", None),
        (13, "pitch", None),
    ]:
        g = geometry(d, gap)
        if not results:
            record["witness"] = witness(g)
        stats = []
        for i, rate in enumerate((0.001, 0.0001)):
            row = trial(g, rate, a.shots, 50100 + len(results) * 10 + i)
            print(d, kind, row, flush=True)
            stats.append(row)
        results.append(dict(**metadata(g), schedule=kind, tests=stats))
        a.save.write_text(json.dumps(record, separators=(",", ":")) + "\n")
        del g


if __name__ == "__main__":
    main()
