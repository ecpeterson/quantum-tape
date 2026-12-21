"""The Z-check stream at one moving ZZ head.

Finite version of Selub, Bhardwaj & Lake, arXiv:2609.11457, §§6, 8.2.3.
Uncompressed slices, the numerical q=1 clock, left priority as in Alg. 5,
extra movement passes, and a programmable schedule for the absorbing seam.
Only calculate the correction of the incoming parity. The model stops when
this sign freezes. It has no split, output frames, or readout cleanout.

A machine word here is a Python int. Its bits run independent shots in
parallel, not a nonlocal encoding of the state of one CA. Each field maps
(x, y) to {age: bitset}. Only one age at a site is occupied per shot.
"""
from dataclasses import dataclass
from functools import reduce
from itertools import accumulate
from operator import or_, xor


def union(masks):
    return reduce(or_, masks, 0)


def parity(masks):
    return reduce(xor, masks, 0)


@dataclass(frozen=True)
class Schedule:
    # Default finite trial. These are engineering choices, not theorem constants.
    timers: tuple = (2, 4)
    delay: int = 2
    split_period: int = 10
    extra_moves: int = 2
    # The published numerical implementation splits after loading phi[0]
    # and prefers the younger attraction in timed slices. The original
    # surgery experiments keep Algorithm 5 priority and the old phase.
    split_phase: int = 0
    prefer_young: bool = False

    def __post_init__(self):
        if not self.timers or min(self.timers) < 1 or min(self.delay, self.split_period) < 1:
            raise ValueError("positive timers, seam delay and split period required")
        if self.extra_moves < 0:
            raise ValueError("negative substep count")
        if not 0 <= self.split_phase < self.split_period:
            raise ValueError("split phase must be in the clock period")

    def splitting(self, t):
        return t % self.split_period == self.split_phase

    @property
    def cuts(self):
        return tuple(accumulate((self.delay * n for n in self.timers), initial=0))


def _put(field, q, age, bits):
    if bits:
        ages = field.setdefault(q, {})
        ages[age] = ages.get(age, 0) | bits


def _minimum(field, odd=None):
    """Keep youngest arrival. Defect parity was computed before merging ages."""
    out = {}
    for q, ages in field.items():
        allowed = -1 if odd is None else odd[q]
        for age in sorted(ages):
            _put(out, q, age, ages[age] & allowed)
            allowed &= ~ages[age]
    return out


def _occupied(field):
    return {q: union(ages.values()) for q, ages in field.items()}


def _drift(fields, d, joined):
    """Shift each half toward its own lip, copying messages at the cuts."""
    cuts = (d//2, d + d//2)
    out = [{} for _ in fields]
    absorbed = 0
    for k, field in enumerate(fields):
        for (x, y), ages in field.items():
            dx = 0 if x == d else (-1 if x <= cuts[0] or d < x <= cuts[1] else 1)
            if k and x in (cuts[0], cuts[0]+1, cuts[1], cuts[1]+1):
                out[k][x, y] = ages
            u = x + dx
            if u == d and not joined:
                if not k:
                    absorbed ^= union(ages.values())
            elif 0 < u < 2*d:
                for age, bits in ages.items():
                    _put(out[k], (u, y), age, bits)
    # Once joined, three columns may land on the center. Use XOR for
    # charges (OR for messages) even when candidate ages coincide.
    if joined:
        odd = _occupied(out[0])
        for q in out[0]:
            if q[0] == d:
                odd[q] = parity(union(fields[0].get((u, q[1]), {}).values())
                                for u in (d-1, d, d+1))
        out = [_minimum(out[0], odd)] + [_minimum(f) for f in out[1:]]
    return out, absorbed


def _younger_down(messages, left, down, tied):
    """Packed lanes where a downward attraction is strictly younger."""
    a, b, c = messages
    l1, l2 = a.get(left, {}), b.get(left, {})
    d1, d2 = a.get(down, {}), c.get(down, {})
    choose_down = 0
    for age in sorted(l1.keys() | l2.keys() | d1.keys() | d2.keys()):
        tied &= ~(l1.get(age, 0) | l2.get(age, 0))
        choose_down |= tied & (d1.get(age, 0) | d2.get(age, 0))
        if not tied:
            break
    return choose_down


def _step(fields, incoming, d, joined, limit, extra, prefer_young=False, *, height=None):
    """One synchronous layer. incoming maps sites to shots of age zero."""
    if height is None:
        height = d//2 + 1
    old, *messages = fields
    m = list(map(_occupied, messages))
    inc = int(not extra)
    candidates, odd, up = {}, {}, {}
    absorbed = 0

    def arrive(q, age, bits):
        nonlocal absorbed
        if not bits:
            return
        if q[0] == d and not joined:
            absorbed ^= bits
        else:
            odd[q] = odd.get(q, 0) ^ bits
            _put(candidates, q, age, bits)

    for q, bits in incoming.items():
        arrive(q, 0, bits)
    sources = {}
    for (x, y), ages in old.items():
        left, down = (x-1, y), (x, y-1)
        l = m[0].get(left, 0) | m[1].get(left, 0)
        b = m[0].get(down, 0) | m[2].get(down, 0)
        if prefer_young and limit and l & b:
            l &= ~_younger_down(messages, left, down, l & b)
        for age, bits in ages.items():
            a = age + inc if limit else 0
            if limit and a >= limit:
                up[x, y] = bits
                continue
            arrive(left, a, bits & l)
            arrive(down, a, bits & ~l & b)
            arrive((x, y), a, bits & ~(l | b))
            if not extra:
                _put(sources, (x, y), a, bits)
    defects = _minimum(candidates, odd)
    for q, ages in defects.items():
        for age, bits in ages.items():
            _put(sources, q, age, bits)

    # Three oriented channels. A present message passes the Toom vote
    # when *either* of its other two voters is present.
    updated = [defects]
    coupling = {}
    for k, (dx, dy) in enumerate(((1, 1), (1, -1), (-1, 1))):
        new = {q: ages.copy() for q, ages in sources.items()}
        for (x, y), ages in messages[k].items():
            votes = m[k].get((x-dx, y), 0) | m[k].get((x, y-dy), 0)
            if k == 0:
                coupling[x, y] = votes & m[0][x, y]
            for age, bits in ages.items():
                a = age + inc if limit else 0
                if limit and age+1 >= limit:
                    continue
                _put(new, (x, y), a, bits & (votes | coupling.get((x, y), 0)))
                if not extra:
                    if 0 < x+dx < 2*d and (joined or x+dx != d):
                        _put(new, (x+dx, y), a, bits)
                    if 0 <= y+dy < height:
                        _put(new, (x, y+dy), a, bits)
        updated.append(_minimum(new))
    return updated, up, absorbed


class SeamCA:
    """Consume one round at a time. One bit of sign per shot, in the lip gauge."""

    def __init__(self, d, before, schedule=Schedule()):
        self.d = d
        self.before = before
        self.schedule = schedule
        self.cuts = schedule.cuts
        self.layers = [[{}, {}, {}, {}] for _ in schedule.timers]
        self.t = self.sign = self.reject = 0

    def push(self, events):
        """Input keyed by rectangular site, with the two seam checks XORed."""
        age = self.t - self.before
        if age >= self.cuts[-1]:
            raise ValueError("seam sign already committed")
        for substep in range(1 + self.schedule.extra_moves):
            arriving = events if substep == 0 else {}
            for k, fields in enumerate(self.layers):
                joined = age >= self.cuts[k]
                if not substep and self.schedule.splitting(self.t):
                    fields, flips = _drift(fields, self.d, joined)
                    self.sign ^= flips
                limit = self.schedule.timers[k]
                if k == len(self.layers)-1 and not (0 <= age < self.cuts[-1]-1):
                    limit = None
                fields, arriving, flips = _step(fields, arriving, self.d, joined,
                                                limit, bool(substep), self.schedule.prefer_young)
                self.layers[k] = fields
                self.sign ^= flips
            for (x, _), bits in arriving.items():
                if x == self.d:
                    self.sign ^= bits
                else:
                    self.reject |= bits
        self.t += 1

    def snapshot(self):
        """Sparse defects and channels 00, 01, 10 for the first shot."""
        return [[[list(q) for q, mask in sorted(_occupied(field).items()) if mask & 1]
                 for field in layer] for layer in self.layers]
