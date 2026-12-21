"""Isolate the condensing merge timing of Selub, Bhardwaj and Lake §8.2.

Use their full-resolution slices on a moving, rotated ZZ head. The moving
circuit's signs are compiled by walk_surgery. This experiments with a
finite schedule, not the constants or noise model of their proof.
"""

from itertools import accumulate
from types import SimpleNamespace

from .walk_ca import _drift, _step, union
from .walk_head import parity_head
from .walk_surgery import Geometry, flip


class Head(Geometry):
    def __init__(self, d, hold):
        before = after = d
        width = 7 * (2 * d + 2)
        self.ring = SimpleNamespace(before=before, distance=d, width=width)
        self.circuit = parity_head(
            d,
            before=before,
            after=after,
            circumference=width,
            moving=True,
            merge_rounds=hold,
        )
        self.live = self.xx = False
        self.hold = hold
        self.nt = before + hold + after + 1
        self.n = 3
        self.outside = (2, 4)
        self.inner = (1, 0)
        self._compile()

    def _boundary(self, a):
        t, x, _ = self.pos[a]
        if x in (1, 2 * self.ring.distance):
            return self.outside[int(x != 1)]
        return int(t < self.ring.before + self.hold - 1)

    def temporal(self, start, span=3):
        """Straight strings of signed circuit links on existing checks."""
        by_pos = {p: v for v, p in self.pos.items()}
        for u, (t, x, y) in self.pos.items():
            if t != start:
                continue
            v = u
            word = 0
            for at in range(t + 1, t + span + 1):
                w = by_pos.get((at, x, y))
                if w not in self.adj[v]:
                    break
                word ^= self.signatures[min(v, w), max(v, w)]
                v = w
            else:
                yield (u, v), word


def decode(
    head,
    cases,
    *,
    timers=(10, 20, 40),
    multiplier=2,
    phase=0,
    mode="staged",
    trace=None,
):
    """One bit per trial. Update 0 is the first joint extraction round.

    'simultaneous' switches all planes together and leaves the top untimed.
    'staged' also has the finite hovering absorber. 'no_cap' isolates its
    effect with delayed changes of geometry but no final-slice timeout.
    'early_join' has delayed splits, immediate joins and no timeout.
    """
    if mode not in ("simultaneous", "staged", "no_cap", "early_join"):
        raise ValueError(mode)
    if not timers or min(timers) < 1 or multiplier < 1:
        raise ValueError("need positive timers and delay multiplier")
    delta = list(accumulate(timers, initial=0))
    opening = [multiplier * u for u in delta]
    closing = [head.hold + u for u in delta]
    if mode in ("simultaneous", "early_join"):
        opening = [0] * len(delta)
        if mode == "simultaneous":
            closing = [head.hold] * len(delta)
    elif head.hold < opening[-1]:
        raise ValueError("split precedes commitment of the hovering seam")
    fields = [[{} for _ in range(4)] for _ in timers]
    events = [{} for _ in range(head.nt)]
    d = head.ring.distance
    truth = [0] * 3
    result = [0] * 3
    for i, (pair, mask) in enumerate(cases):
        flip(truth, mask, 1 << i)
        for v in pair:
            row = events[head.pos[v][0]]
            row[v] = row.get(v, 0) ^ (1 << i)
    rejected = hover = 0
    for t in range(head.nt + delta[-1] + 30 * d):
        age = t - head.ring.before
        arriving = {}
        if t < len(events):
            for v, bits in events[t].items():
                _, x, y = head.pos[v]
                q = x - int(x > d), y // 2
                arriving[q] = arriving.get(q, 0) ^ bits
                flip(result, head.gauge[v], bits)

        def absorb(bits, k, source, age=age, t=t):
            if not bits:
                return
            if age < closing[k]:
                result[0] ^= bits
            if trace is not None and bits & 1:
                trace.append([t, k, source, "old" if age < closing[k] else "new"])

        for k, layer in enumerate(fields):
            joined = opening[k] <= age < closing[k]
            top = k == len(timers) - 1
            limit = timers[k]
            if top and (mode != "staged" or age < 0 or age >= opening[-1] - 1):
                limit = None
            # The previously untimed top already stores age zero. Resetting
            # its timers at the operation pulse therefore changes no fields.
            if age == closing[k]:
                for n, channel in enumerate(layer):
                    for q in list(channel):
                        if q[0] == d:
                            old = channel.pop(q)
                            if n == 0:
                                absorb(union(old.values()), k, "split")
            if (t + phase) % 10 == 1:
                for (x, _), ages in layer[0].items():
                    if x in (1, 2 * d - 1):
                        result[1 + int(x != 1)] ^= union(ages.values())
                layer, bits = _drift(layer, d, joined)
                absorb(bits, k, "drift")
            layer, arriving, bits = _step(
                layer, arriving, d, joined, limit, False, True
            )
            absorb(bits, k, "arrival")
            for _ in range(2):
                layer, _, bits = _step(layer, {}, d, joined, limit, True, True)
                absorb(bits, k, "move")
            fields[k] = layer
        for (x, _), bits in arriving.items():
            if x == d:
                hover |= bits
                absorb(bits, len(timers), "cap")
            else:
                rejected |= bits
    busy = union(union(a.values()) for layer in fields for a in layer[0].values())
    wrong = union(a ^ b for a, b in zip(result, truth))
    return wrong, busy, rejected, hover
