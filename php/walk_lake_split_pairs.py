"""Pair faults at the forward Bell split.

Run python -m php.walk_lake_split_pairs to check the three consecutive
pitches before, during and after the joint. All other rounds are clean.
"""

from collections import Counter, defaultdict
from copy import deepcopy
from math import comb

from .walk_lake_channel import meter, wire
from .walk_lake_overlap import Decoder
from .walk_lake_rect import _PAULIS, _plan
from .walk_lake_short import Bell, _pack, _product


def _memory(bell, start, end):
    """Project both unjoined patches. Keep the last outgoing comparison."""
    ch, c = bell.ch, bell.c
    sectors, sources, variants = ({}, {}), ({}, {}), []
    for t in range(start, end):
        plan = _plan(ch.cal.d, "single", t % 2, None, None, False, False)
        for i in (c.a, c.b):
            for loc in plan.locations:
                variants.append(len(_PAULIS[loc[1]]))
                for pauli in _PAULIS[loc[1]]:
                    rows = defaultdict(set)
                    ch.truth = 0
                    ch._fault(rows, t, c.stop + ch.h, None, i, plan.fault(loc, pauli), None, None)
                    for k, table in enumerate(sectors):
                        taps = tuple(sorted((u, *q) for u, row in rows.items()
                                            for q in row if q[1] == k))
                        sign = (ch.truth & bell.masks[k]).bit_count() % 2
                        if t < c.start and k == c.axis:
                            # The incoming XX parity cancels against the
                            # opening meter. The pending A strip remains.
                            sign = sum(q[:2] == (c.a, k) for q in rows[c.start]) % 2
                        sources[k].setdefault(taps, (t - c.start, ch.geo.life[i].slot, *loc, pauli))
                        if table.setdefault(taps, sign) != sign:
                            raise AssertionError("ambiguous single fault")
    for table in sectors:
        if table.pop(()) != 0:
            raise AssertionError("undetectable memory fault")
    return sectors, variants, sources


def _group(table):
    groups = defaultdict(list)
    for item in table.items():
        groups[item[0][0][0]].append(item)
    return groups


def _opening(ca, c):
    """Bit-parallel version of FrameDecoder.change(c, True)."""
    bit = ca.output[wire(c.a, c.axis).bit_length() - 1]
    bit ^= ca.output[wire(c.b, c.axis).bit_length() - 1]
    ca.exit(meter(c), bit)
    odd = 0
    for charges, *_ in ca.fields:
        for q, ages in charges.items():
            if q[:2] == (c.a, c.axis):
                for bits in ages.values():
                    odd ^= bits
    ca.exit(wire(c.b, c.axis) ^ meter(c), odd)


def _run(bell, taps, truth, phase, *, active=None, cut=None):
    """Follow the signed clock through the guard on one bit per shot."""
    c, s = bell.c, bell.schedule
    ca = Decoder(s, phase)
    start = ca.t = min(taps)
    last = max(taps)
    snapshot = None
    if start < c.start:
        s.geom.contacts = []
        last = max(last, c.start)
    while ca.t <= last or any(map(any, ca.fields)):
        if ca.t >= c.stop + bell.ch.h:
            raise AssertionError("undrained field at guard deadline")
        if ca.t == c.start and start < c.start:
            s.geom.contacts = [c]
            _opening(ca, c)
        ca.push(taps.get(ca.t, {}))
        if active is not None:
            charges, messages = ca.residual()
            active[start, ca.t] |= charges | messages
            if ca.t == cut:
                snapshot = deepcopy(ca.fields), ca.output.copy(), ca.rejected
    if active is not None and snapshot is None and start < cut:
        # No further input or activity up to the cut.
        snapshot = ca.fields, ca.output, ca.rejected
    residual = list(truth)
    for k, mask in enumerate(bell.masks):
        for i, bits in enumerate(ca.output):
            if mask >> i & 1:
                residual[k] ^= bits
    return *residual, ca.rejected, ca.reached[bell.cut], snapshot


def _singles(bells, sector, groups, cut):
    """Track each singleton's pending input, charge and message bits.

    If the second input first arrives at or after cut, a difference is
    possible only if the first input alone left different states at cut.
    Compare every field there, including messages, even on correct shots.
    """
    active = defaultdict(int)
    for t, items in sorted(groups.items()):
        taps, truth = _pack(((key, 1 << i) for i, key in enumerate(items)), sector)
        for phase in range(3):
            states = []
            for bell in bells:
                z, x, r, _, state = _run(bell, taps, truth, phase, active=active, cut=cut)
                if z or x or r:
                    raise AssertionError("failed singleton")
                states.append(state)
            if states[0] != states[1]:
                raise AssertionError(("singletons differ at cutoff", sector, t, phase))
        for i, (hits, _) in enumerate(items):
            for u in range(t + 1, hits[-1][0] + 1):
                active[t, u] |= 1 << i
    return active


def _pairs(bells, sector, first, second, origins, same, cut):
    active = _singles(bells, sector, first, cut)
    if not same:
        _singles(bells, sector, second, cut)
    counts = Counter(overlapping=0, old_fail=0, new_fail=0, old_reject=0, new_reject=0,
                     fixed=0, harmed=0, old_reach=0, new_reach=0)
    examples = {}
    for t, items in sorted(first.items()):
        for u, right in sorted(second.items()):
            if u < t:
                continue
            left = items if t == u else [
                item for i, item in enumerate(items) if (active[t, u] >> i) & 1
            ]
            if not left:
                continue
            symmetric = same and t == u
            counts["overlapping"] += comb(len(left), 2) if symmetric else len(left) * len(right)
            taps, truth = _pack(_product(left, right), sector)
            for phase in range(3):
                (z, x, r, reach, _), (z1, x1, r1, reach1, _) = [
                    _run(bell, taps, truth, phase) for bell in bells
                ]
                fail = z | x | r
                fail1 = z1 | x1 | r1
                for key, bits in dict(old_fail=fail, new_fail=fail1, old_reject=r, new_reject=r1,
                                      fixed=fail & ~fail1, harmed=fail1 & ~fail,
                                      old_reach=reach, new_reach=reach1).items():
                    if not bits:
                        continue
                    n = bits.bit_count()
                    if symmetric and n % 2:
                        raise AssertionError("asymmetric product")
                    counts[key] += n // 2 if symmetric else n
                    if key not in examples:
                        i, j = divmod((bits & -bits).bit_length() - 1, len(right))
                        examples[key] = [phase, origins[0][left[i][0]], origins[1][right[j][0]]]
    return dict(**counts, examples=examples)


PARTS = {
    "before": ("pre", "pre"),
    "opening": ("pre", "joint"),
    "outside": ("pre", "post"),
    "joint": ("joint", "joint"),
    "cross": ("joint", "post"),
    "memory": ("post", "post"),
}


def study(part, d=7, *, resident=True):
    """Count effects times phases. The raw pair count is before projection."""
    if part not in PARTS:
        raise ValueError(part)
    bells = Bell(d), Bell(d)
    base, trial = bells
    base.schedule.geom.resident = False
    trial.schedule.geom.resident = resident
    if not resident:
        from .walk_lake_seam_time import Extended
        trial.schedule.planes = Extended(trial.schedule)
    c = base.c
    pitch = c.stop - c.start
    cut = c.stop + pitch
    first_region, last_region = PARTS[part]
    same = first_region == last_region
    extra = {}

    def region(name):
        if name == "joint":
            joint, variants = base.projected()
            return joint, variants, base.witnesses
        start = c.start - pitch if name == "pre" else c.stop
        mem, variants, sources = _memory(base, start, start + pitch)
        extra.update(memory_rounds=pitch, memory_locations=len(variants),
                     memory_variants=sum(variants))
        return mem, variants, sources

    pre, variants, pre_sources = region(first_region)
    if same:
        post, post_sources = pre, pre_sources
        total = (sum(variants)**2 - sum(n * n for n in variants)) // 2
    else:
        post, other, post_sources = region(last_region)
        total = sum(variants) * sum(other)
    if not resident:
        extra["floor"] = 28
    sectors = []
    for k in (0, 1):
        first, second = _group(pre[k]), _group(post[k])
        origins = pre_sources[k], post_sources[k]
        sectors.append(dict(first=len(pre[k]), second=len(post[k]),
                            **_pairs(bells, k, first, second, origins, same, cut)))
    return dict(d=d, part=part, pairs=total, sectors=sectors, **extra)


if __name__ == "__main__":
    import argparse
    import json

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--part", choices=PARTS)
    parser.add_argument("--distance", type=int, default=7)
    parser.add_argument("--flat", action="store_true", help="compare the flat extension instead")
    args = parser.parse_args()
    parts = (args.part,) if args.part else PARTS
    report = {part: study(part, args.distance, resident=not args.flat) for part in parts}
    print(json.dumps(report, sort_keys=True, indent=2))
