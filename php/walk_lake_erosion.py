"""Linear erosion on an isolated, timed, unwrapped message slice.

See docs/walking-lake-erosion.md for the pair argument. The timer provides
slack for every age used in that argument. Only the diagnostic calculations
need box sizes or knowledge of the final input. There is no timer oracle in
the decoder. Run with python -m php.walk_lake_erosion.
"""

import json
from itertools import product
from random import Random
from types import SimpleNamespace

from .walk_ca import parity, union
from .walk_lake_overlap import Stage
from .walk_lake_route import Life, update
from .walk_lake_tail import tail_bound


def _drifts(t, period):
    return (t + period - 1) // period


def charge_bound(span, period=2):
    """Full comparisons from the last arrivals to at most one charge.

    span is the sum of coordinate differences of a rectangle containing
    all charges and messages immediately after that comparison. The plot
    of surviving paths can change half at most twice for a selected pair.
    """
    if type(span) is not int or span < 0 or type(period) is not int or period < 2:
        raise ValueError("need nonnegative span and period at least two")
    elapsed = 0
    for factor in (26000, 12, 2400):
        # Both right, straddling the cut, both left. Only the relevant
        # lower envelope of the signals enters the restart width.
        width = span + 2 * _drifts(elapsed, period)
        # Allow a crossing after each of the first two segments. One
        # further tick beyond the last segment contradicts survival.
        elapsed += factor * (width + 1) + 1
    return elapsed


def budget(span, period=2, age=0):
    """Sufficient timed-slice slack for an even, isolated cluster."""
    if type(age) is not int or age < 0:
        raise ValueError("invalid charge age")
    t = charge_bound(span, period)
    tail_span = span + 4 * t + 2 * _drifts(t, period)
    return {"charge": t, "min_timer": age + t + 2, "empty": t + tail_bound(tail_span)}


def _plane(margin):
    geom = SimpleNamespace(d=2 * margin + 1, life=[Life(0, 0)], contacts=[])
    return Stage(geom, 0, 0, 0, 2)


def _positions(x, y, cut):
    return 0, 0, x + cut, y + cut // 2


def _occupation(field, q):
    return union(field.get(q, {}).values())


def _words(base, length):
    """One lane per word, a tuple of disjoint masks per digit."""
    size = base**length
    all_bits = (1 << size) - 1
    for j in range(length):
        stride = base**j
        start = ((1 << stride) - 1) * (all_bits // ((1 << (base * stride)) - 1))
        yield tuple(start << (stride * k) for k in range(base))


def missing_trail(retain):
    """Replay two actual charges with no external signals, away from drift cuts."""
    cut = 32
    plane = _plane(cut)
    p, q = (0, 0, 16, 6), (0, 0, 12, 7)
    fields = [{}, {}, {}, {}]
    for t in range(5):
        for sub in range(3):
            fields, _ = update(
                plane,
                fields,
                {p: 1, q: 1} if not t and not sub else {},
                30,
                bool(sub),
                retain_departures=retain,
            )
            if (t, sub) == (4, 1):
                return {
                    "charges": sorted((x - 16, y - 6) for _, _, x, y in fields[0]),
                    "at_origin": [int(p in f) for f in fields[1:]],
                }


def cone_check(ticks=3, start=0, period=3, phase=0, *, copies=True):
    """Force all stay/west/south histories on a single persistent path.

    Use update as a message-only machine, supplying both ends of the
    selected segment as sources. No other messages are injected. Tests
    the lower bound even on paths where the decoder would choose a
    different move. The forced paths are never passed off as noise trials.
    """
    if not 1 <= ticks <= 3 or abs(start) > 10 or period < 2 or not 0 <= phase < period:
        raise ValueError("invalid cone check")
    cut = 64
    plane = _plane(cut)
    size = 3 ** (3 * ticks)
    mask = (1 << size) - 1
    choices = _words(3, 3 * ticks)
    origin = _positions(start, 0, cut)
    paths = {origin: mask}
    messages = [{origin: {0: mask}} for _ in range(3)]
    for t in range(1, ticks + 1):
        if (t + phase - 1) % period == 0:
            charges, *messages = plane.drift(
                [{q: {0: bits} for q, bits in paths.items()}, *messages],
                None,
                copy_center=copies,
            )
            paths = {q: a[0] for q, a in charges.items()}
            origin = plane.neighbor(origin, -1 if origin[2] <= cut else 1, 0)
        for sub in range(3):
            action = next(choices)
            dest = {}
            for q, bits in paths.items():
                for step, lanes in zip(((0, 0), (-1, 0), (0, -1)), action, strict=True):
                    if take := bits & lanes:
                        h = plane.neighbor(q, *step)
                        dest[h] = dest.get(h, 0) | take
            sources = dict(paths)
            for q, b in dest.items():
                sources[q] = sources.get(q, 0) | b
            (_, *messages), _ = update(
                plane, [{}, *messages], sources, ticks + 2, bool(sub)
            )
            paths = dest
            for field, (dx, dy) in zip(
                messages, ((1, 1), (1, -1), (-1, 1)), strict=True
            ):
                for x in range(t + 1):
                    for y in range(t + 1 - x):
                        q = 0, 0, origin[2] + dx * x, origin[3] + dy * y
                        if _occupation(field, q) != mask:
                            raise AssertionError(
                                ("lost cone", t, sub, start, phase, dx, dy, x, y)
                            )
    return size


def box_check(
    width, height, load, period, phase, offset, *, exhaustive=False, shots=1024, seed=71
):
    """Staggered, age-tagged inputs plus arbitrary initial messages.

    Stop tracking an odd lane once it has one survivor. Keep even lanes
    until all three message fields vanish. Every input is in the box,
    and all masks on the small exhaustive cases are independent.
    """
    if min(width, height, load, shots) < 1 or not 0 <= phase < period:
        raise ValueError("invalid dimensions or phase")
    span = width + height - 2 + 4 * load + 2 * _drifts(load, period)
    bounds = budget(span, period, age=load + 2)
    # No physical side in the support cone, even at the proof deadline.
    cut = 4 * (bounds["empty"] + load + width + height + abs(offset) + 1)
    plane = _plane(cut)
    sites = [
        _positions(x + offset, y, cut) for x, y in product(range(width), range(height))
    ]
    random = Random(seed)
    if exhaustive:
        n = (4 + load) * len(sites)
        if n > 18:
            raise ValueError("too many independent bits")
        shots = 2**n
        words = _words(2, n)

    def sample():
        if exhaustive:
            return next(words)[0]
        return random.getrandbits(shots) & (
            (1 << (shots // 2)) - 1
            | random.getrandbits(shots) & random.getrandbits(shots)
        )

    fields = [{q: {random.randrange(3): sample()} for q in sites} for _ in range(4)]
    expected = parity(union(a.values()) for a in fields[0].values())
    active = (1 << shots) - 1
    timer = bounds["min_timer"]
    last_multiple = last_tail = 0
    for t in range(1, load + bounds["empty"] + 1):
        arrivals = {q: sample() for q in sites} if t <= load else {}
        expected ^= parity(arrivals.values())
        if (t + phase - 1) % period == 0:
            fields = plane.drift(fields, None, copy_center=True)
        for sub in range(3):
            fields, up = update(
                plane,
                fields,
                arrivals if not sub else {},
                timer,
                bool(sub),
                retain_departures=True,
            )
            if up:
                raise AssertionError(("premature promotion", t))
        if t < load:
            continue
        seen = multiple = actual = 0
        for ages in fields[0].values():
            bits = union(ages.values())
            multiple |= seen & bits
            seen |= bits
            actual ^= bits
        if actual != (expected & active):
            raise AssertionError(("lost parity", t))
        if multiple:
            last_multiple = t - load + 1
            if t - load >= bounds["charge"]:
                raise AssertionError(("late pair", t))
        # No new injections, so a settled odd lane can never acquire
        # another charge. Its persistent signals have a different contract.
        active &= multiple | ~expected
        if any(
            bits & active & ~expected
            for f in fields[1:]
            for a in f.values()
            for bits in a.values()
        ):
            last_tail = t - load + 1
        fields = [
            {
                q: {age: b & active for age, b in a.items() if b & active}
                for q, a in f.items()
                if union(a.values()) & active
            }
            for f in fields
        ]
        if not any(fields):
            break
    if any(fields):
        raise AssertionError("failed cleanout")
    return {
        "width": width,
        "height": height,
        "load": load,
        "offset": offset,
        "period": period,
        "phase": phase,
        "seed": seed,
        "exhaustive": exhaustive,
        "shots": shots,
        "odd": expected.bit_count(),
        "charge_ticks": last_multiple,
        "even_tail_ticks": last_tail,
        "bounds": bounds,
    }


def experiment():
    cones = 0
    boxes = []
    for p in (2, 3, 4):
        for phase in range(p):
            for offset in range(-2, 4):
                cones += cone_check(start=offset, period=p, phase=phase)
            for w, h in ((3, 1), (1, 3)):
                boxes.append(box_check(w, h, 2, p, phase, -1, exhaustive=True))
            for s in (2, 4, 6, 9):
                for offset in (-s, 1 - s // 2, 1):
                    boxes.append(box_check(s, s, 4, p, phase, offset, seed=315 * s + p))
    return {
        "trails": {"original": missing_trail(False), "retained": missing_trail(True)},
        "cone_paths": cones,
        "trials": sum(r["shots"] for r in boxes),
        "boxes": boxes,
    }


if __name__ == "__main__":
    print(json.dumps(experiment(), indent=2))
