"""Fault probes for a one-pitch XX measurement and its delayed decoder.

Run python -m php.walk_lake_short --check to reproduce all studies.
The noise trials use physical circuit faults. The pairs study counts
distinct signed detector effects per sector, not raw probabilities.
"""

from collections import Counter, defaultdict
from itertools import combinations
from math import comb

from .walk_lake_channel import Channel, Contact, OnlinePlanes, meter, wire
from .walk_lake_overlap import Decoder
from .walk_lake_rect import _PAULIS, _plan


class _Forced(OnlinePlanes):
    """Diagnostic only. Give skipped stored levels a full delayed opening.

    Equal delays for join and split on those planes. Leave the physical
    joint, lower levels, lip epochs, transverse links and receiver alone.
    """

    def __getitem__(self, t):
        planes = super().__getitem__(t)
        (c,) = self.sched.geom.contacts
        for delta, p in zip(self.sched.delta, planes):
            if delta >= c.stop - c.start and c.start <= t - delta < c.stop:
                p.seams[c.a, c.axis] = c.b
                p.back[c.b, c.axis] = c.a
        return planes


class Bell:
    """Clean Z inputs. Faults in the physical joint. Drain on split patches."""

    def __init__(self, d, control=_Forced):
        ch = self.ch = Channel(d)
        a, b = (ch.prep(slot, "Z") for slot in ("W5", "D5"))
        ch.span(ch.h, prep={"W5": "Z", "D5": "Z"})
        length = 2 * d + 2
        c = self.c = Contact(ch.t, ch.t + length, a, b, 1)
        ch.geo.contacts = [c]
        ch.change(True)
        self.masks = (wire(a, 0) ^ wire(b, 0), wire(a, 1) ^ wire(b, 1) ^ meter(c))
        self.schedule = ch.ca.schedule
        self.cut = next(k for k, dt in enumerate(self.schedule.delta[:-1]) if dt >= length)
        self.skipped_only = control is _Forced
        self.planes = (self.schedule.planes, control(self.schedule))

    def plan(self, tick):
        c = self.c
        return _plan(self.ch.cal.d, "vertical", tick % 2, None, None,
                     tick == c.start, tick + 1 == c.stop)

    def effect(self, faults):
        """Canonical comparison set and two truth bits, before entry taps."""
        ch, c = self.ch, self.c
        ch.truth = 0
        rows = defaultdict(set)
        for t, f in faults:
            ch._fault(rows, t, c.stop, c, c.a, f, None, None)
        return (tuple(sorted((t, *q) for t, row in rows.items() for q in row)),
                tuple((ch.truth & mask).bit_count() % 2 for mask in self.masks))

    def decode(self, hits, truth, phase, force=False):
        """One bit per shot. Count arrivals even when immediately absorbed."""
        s = self.schedule
        s.planes = self.planes[force]
        ca = Decoder(s, phase)
        ca.t = min(hits, default=self.c.start)
        last = max(hits, default=ca.t)
        while ca.t <= last or any(map(any, ca.fields)):
            if ca.t >= self.c.stop + self.ch.h:
                raise AssertionError("guard exhausted")
            ca.push(hits.get(ca.t, {}))
        if any(ca.residual()):
            raise AssertionError("undrained field")
        # No preexisting word, open chain at the chart changes or pending
        # measurement after the guard. FrameDecoder.change adds zero here.
        residual = list(truth)
        for k, mask in enumerate(self.masks):
            for i, bits in enumerate(ca.output):
                if mask >> i & 1:
                    residual[k] ^= bits
        return (*residual, ca.rejected, ca.reached[self.cut], ca.t)

    def projected(self):
        """Deduplicate one-location responses separately in each CSS sector."""
        c = self.c
        sectors = ({}, {})
        self.witnesses = ({}, {})
        variants = []
        for t in range(c.start, c.stop):
            plan = self.plan(t)
            for loc in plan.locations:
                variants.append(len(_PAULIS[loc[1]]))
                for pauli in _PAULIS[loc[1]]:
                    taps, truth = self.effect([(t, plan.fault(loc, pauli))])
                    for k, table in enumerate(sectors):
                        row = tuple(q for q in taps if q[2] == k)
                        self.witnesses[k].setdefault(row, (t - c.start, *loc, pauli))
                        if table.setdefault(row, truth[k]) != truth[k]:
                            raise AssertionError("indistinguishable single faults")
        for table in sectors:
            if table.pop(()) != 0:
                raise AssertionError("undetectable single fault")
        return sectors, variants


def _pack(items, sector):
    taps = defaultdict(dict)
    truth = [0, 0]
    for (site, sign), word in items:
        for v in site:
            row = taps[v[0]]
            row[v] = row.get(v, 0) ^ word
        if sign:
            truth[sector] ^= word
    return taps, truth


def _product(left, right):
    """A bit per Cartesian product element. Equal items cancel on the diagonal."""
    n, m = len(left), len(right)
    low = (1 << m) - 1
    stripe = ((1 << (n * m)) - 1) // low
    for i, key in enumerate(left):
        yield key, low << (m * i)
    for j, key in enumerate(right):
        yield key, stripe << j


def pairs(d=7):
    """Exhaust every pair, including multi-Pauli CX faults, in the joint."""
    bell = Bell(d)
    sectors, variants = bell.projected()
    total = sum(variants)
    report = dict(d=d, locations=len(variants), singles=total,
                  pairs=(total**2 - sum(n * n for n in variants)) // 2, sectors=[])
    for sector, table in enumerate(sectors):
        groups = defaultdict(list)
        for key in table.items():
            groups[key[0][0][0]].append(key)
        expiry = {}
        counts = Counter()
        examples = {}
        for t, items in sorted(groups.items()):
            taps, truth = _pack(((key, 1 << i) for i, key in enumerate(items)), sector)
            expiry[t] = 0
            for phase in range(3):
                z, x, reject, reached, end = bell.decode(taps, truth, phase)
                if z | x | reject | reached:
                    raise AssertionError("single fault nontrivial at cutoff")
                expiry[t] = max(expiry[t], end)
        for t, left in sorted(groups.items()):
            for u, right in sorted(groups.items()):
                # If the later input is at or after complete single-shot
                # clearance, the two runs just concatenate. No sign latch
                # influences motion. Raw event cancellation is impossible.
                if u < t or u >= expiry[t]:
                    continue
                counts["overlapping"] += comb(len(left), 2) if u == t else len(left) * len(right)
                taps, truth = _pack(_product(left, right), sector)
                for phase in range(3):
                    stats, flags = _compare(bell, taps, truth, 0, phase)
                    for key, bits in flags.items():
                        if not bits or key in examples:
                            continue
                        i, j = divmod((bits & -bits).bit_length() - 1, len(right))
                        examples[key] = [phase, bell.witnesses[sector][left[i][0]],
                                         bell.witnesses[sector][right[j][0]]]
                    for key, n in stats.items():
                        if u == t and n % 2:
                            raise AssertionError("asymmetric product")
                        if key != "shots":
                            counts[key] += n // 2 if u == t else n
        report["sectors"].append(dict(effects=len(table), **counts, examples=examples))
    return report


def _compare(bell, taps, truth, shots, phase):
    """Compare two decoder calendars on exactly the same physical faults."""
    z, x, reject, reach, _ = bell.decode(taps, truth, phase)
    fail = z | x | reject
    if reach or not bell.skipped_only:
        z1, x1, r1, hit, _ = bell.decode(taps, truth, phase, True)
    else:
        z1, x1, r1, hit = z, x, reject, reach
    changed = (((z ^ z1) | (x ^ x1)) & ~(reject | r1)) | (reject ^ r1)
    if bell.skipped_only and (reach != hit or changed & ~reach):
        raise AssertionError("a skipped plane affected a shot without an arrival")
    fail1 = z1 | x1 | r1
    counts = Counter(shots=shots, reach=reach.bit_count(), wrong=((x | z) & ~reject).bit_count(),
                     reject=reject.bit_count(), fail=fail.bit_count(), changed=changed.bit_count(),
                     rescued=(fail & ~fail1).bit_count(), harmed=(fail1 & ~fail).bit_count(),
                     fail_below=(fail & ~reach).bit_count())
    flags = dict(reach=reach, fail=fail, changed=changed, rescued=fail & ~fail1,
                 harmed=fail1 & ~fail)
    if not bell.skipped_only:
        counts.update(after=fail1.bit_count(), after_wrong=((x1 | z1) & ~r1).bit_count(),
                      after_reject=r1.bit_count(), after_reach=hit.bit_count())
        flags["after"] = fail1
    return counts, flags


def _row(bell, t):
    """Physical Z idles cutting vertically across the complete XX rectangle."""
    plan = bell.plan(t)
    locations = set(plan.locations)
    for i in range(2 * bell.ch.cal.d + 1):
        if i == bell.ch.cal.d:
            continue  # bridge reset on opening, folded null Z effect otherwise
        loc = 0, "I", ((5, 2 * i + 1),)
        if loc not in locations:
            raise AssertionError("not an occupied idle")
        taps, (z, x) = bell.effect([(t, plan.fault(loc, "Z"))])
        if z or any(v[2] != 1 for v in taps):
            raise AssertionError("not a pure X-check fault")
        yield taps, x


def rows(d, *, exhaustive=False, control=_Forced):
    """All chains along one line, including chains from edges and across the seam."""
    bell = Bell(d, control)
    width = 2 * d
    if exhaustive and d != 7:
        raise ValueError("full powerset only for distance seven")
    offsets = range(2 * d + 2) if exhaustive else (0, 1, d + 1, 2 * d + 1)
    if exhaustive:
        shots = 1 << width
        ones = (1 << shots) - 1
        words = [ones // ((1 << (1 << j)) + 1) << (1 << j) for j in range(width)]
        pattern = int
    else:
        chains = [((1 << (r - l)) - 1) << l for l, r in combinations(range(width + 1), 2)]
        shots = len(chains)
        words = [sum(1 << i for i, mask in enumerate(chains) if (mask >> j) & 1)
                 for j in range(width)]
        pattern = chains.__getitem__
    counts, witnesses = Counter(), {}
    for offset in offsets:
        taps, truth = _pack(zip(_row(bell, bell.c.start + offset), words, strict=True), 1)
        for phase in range(3):
            stats, flags = _compare(bell, taps, truth, shots, phase)
            counts.update(stats)
            for kind, bits in flags.items():
                while bits:
                    low = bits & -bits
                    mask = pattern(low.bit_length() - 1)
                    cand = (mask.bit_count(), offset, phase, mask)
                    witnesses[kind] = min(cand, witnesses.get(kind, cand))
                    bits ^= low
    return dict(d=d, delta=bell.schedule.delta[bell.cut], **counts, examples=witnesses)


def live(d, p, n, seed, *, resident=False, outcomes=None):
    """Full noisy Z preparation, contact and guard in the live channel."""
    from .walk_lake_rect import Sampler

    sampler = Sampler(d, p, seed=seed)
    counts = Counter(shots=n, faults=0, fail=0, wrong=0, reject=0, reach=0, fail_below=0)
    for shot in range(n):
        ch = Channel(d, sampler=sampler, phase=shot % 3, resident=resident)
        a, b = (ch.prep(slot, "Z") for slot in ("W5", "D5"))
        ch.span(ch.h, prep={"W5": "Z", "D5": "Z"})
        duration = 2 * d + 2
        c = Contact(ch.t, ch.t + duration, a, b, 1)
        ch.geo.contacts = [c]
        ch.change(True)
        ch.span(duration, joined=True)
        ch.span(ch.h)
        ch.change(False)
        ch.geo.contacts = []
        # Capture the meter at its deadline. Keep both patches through
        # the final ideal probe. A later wire toggle cannot edit the meter.
        raw, fix = ch.readings([meter(c)])
        ch.clear([meter(c)])
        ch.finish()
        truth, corrected = ch.readings([wire(a, 0) ^ wire(b, 0), wire(a, 1) ^ wire(b, 1)])
        truth[1] ^= raw[0]
        corrected[1] ^= fix[0]
        cut = next(k for k, dt in enumerate(ch.ca.schedule.delta[:-1]) if dt >= duration)
        reached = ch.ca.reached[cut]
        rejected = ch.ca.rejected
        failed = bool(rejected or truth != corrected)
        if outcomes is not None:
            outcomes.append((failed, rejected, ch.faults))
        counts.update(faults=ch.faults, reject=rejected, wrong=int(failed and not rejected),
                      fail=int(failed), reach=reached, fail_below=int(failed and not reached))
    return dict(d=d, p=p, seed=seed, **counts)


def joint(d, p, n, seed, batch=2048, *, control=_Forced):
    """Independent sampled gate faults only in the joint. One drift phase per batch."""
    from .walk_lake_rect import Sampler

    bell = Bell(d, control)
    sampler = Sampler(d, p, seed=seed)
    c = bell.c
    counts = Counter()
    for start in range(0, n, batch):
        size = min(n - start, batch)
        taps = defaultdict(dict)
        truth = [0, 0]
        for i in range(size):
            faults = sampler.batch(c.start, c.stop - c.start, "vertical", join=True, split=True)
            row, signs = bell.effect(faults)
            for v in row:
                line = taps[v[0]]
                line[v] = line.get(v, 0) | (1 << i)
            for j in (0, 1):
                truth[j] |= signs[j] << i
        stats, _ = _compare(bell, taps, truth, size, (start // batch) % 3)
        counts.update(stats)
    return dict(d=d, p=p, seed=seed, batch=batch, faults=bell.ch.faults, **counts)


def noise_jobs(kind):
    if kind == "live":
        for p, sizes in [(3e-5, [2049, 1026, 513, 129, 129]), (3e-4, [513, 513, 129])]:
            for d, n in zip((7, 9, 17, 25, 27), sizes):
                yield live(d, p, n, 84100 + d + int(p * 1e6))
    elif kind == "joint":
        for p, sizes in [(3e-5, [16, 8, 2, 1, 1]), (3e-4, [16, 8, 2, 1, 1]),
                         (1e-3, [4, 4, 1])]:
            for d, size in zip((7, 9, 17, 25, 27), sizes):
                yield joint(d, p, size * 3 * 2048, 54030 + d + int(p * 1e6))


def experiment(part):
    if part == "pairs":
        return pairs()
    if part == "chains":
        return [rows(d) for d in (7, 9, 11, 15, 17, 19, 25, 27, 35)]
    if part == "subsets":
        return rows(7, exhaustive=True)
    if part in ("joint", "live"):
        return list(noise_jobs(part))
    raise ValueError(part)


def main():
    import argparse
    import json
    from pathlib import Path

    parts = ("pairs", "chains", "subsets", "joint", "live")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--part", choices=parts, help="rerun only one study")
    parser.add_argument("--check", action="store_true", help="compare to the saved results")
    args = parser.parse_args()
    chosen = (args.part,) if args.part else parts
    report = {k: experiment(k) for k in chosen}
    text = json.dumps(report, indent=2, sort_keys=True)
    if args.check:
        path = Path(__file__).resolve().parents[1] / "docs" / "walk-lake-short.json"
        saved = json.loads(path.read_text())
        if json.loads(text) != {k: saved[k] for k in chosen}:
            raise SystemExit("Short-contact results changed")
        print("Reproduced", *chosen)
    else:
        print(text)


if __name__ == "__main__":
    main()
