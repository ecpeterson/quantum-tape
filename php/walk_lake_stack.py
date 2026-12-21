"""Finite-depth controls for the asymptotic clock test on a timed stack.

The input already consists of comoving detection events. Every test uses
an even number of events per lane and no physical wall. A promotion past
the last timed slice counts as overflow, irrespective of event parity.
"""

import json
from fractions import Fraction
from itertools import accumulate
from random import Random
from types import SimpleNamespace

from .walk_ca import parity, union
from .walk_lake_erosion import _plane, _words
from .walk_lake_overlap import Stage
from .walk_lake_route import Contact, Life, update


def margins(period, growth):
    """Leading-order margins of the three survivor cases, as exact rationals.

    The normalized same-half and mixed drops are lower bounds on the
    decrements times growth before o(1) terms. Applicable on the strictly
    positive side. See docs/walking-lake-balance.md.
    """
    g = Fraction(growth)
    if type(period) is not int or period < 2 or g <= 1:
        raise ValueError("period >= 2 and growth > 1 required")
    v = Fraction(1, period)
    alpha = v / (g - 1)
    critical = (1 + v) / (1 - v)
    c = Fraction(11, 10)
    return {
        "critical": critical,
        "balance": (g - 1) / (critical - 1),
        "contact": 1 - (critical + 1) * alpha,
        "same": c - 2 * v + min(0, (g - 1 - c) * alpha),
        "mixed": 3 * (1 - critical * alpha) - v + min(0, (g - 4) * alpha),
    }


def simulate(
    events, timers, period, phase, *, charges_only=False, transverse=None, grace=True
):
    """Advance real full-resolution layers until all fields drain or overflow.

    Address the split by signed integers (0 | 1). Vertical boundaries are
    insulated. The three channel orientations ensure signals beyond the
    initial row range can never pull charges back from outside that range.
    Timers, drift and promotion order follow overlap.Decoder.push.
    For long continuations one can stop when charges are gone, ignoring
    any surviving signals. Such a run provides no drainage measurement.
    A transverse contact (join, split) links the two halves of an even
    height input box. Its clocks are relative to the first timed level.
    """
    if not timers or min(timers) < 2 or period < 2 or not 0 <= phase < period:
        raise ValueError("invalid clock")
    if (
        not events
        or min(events) < 0
        or parity(bits for row in events.values() for bits in row.values())
    ):
        raise ValueError("need an even input in each lane")
    end = max(events) + sum(timers)
    sites = [q for row in events.values() for q in row]
    cut = 4 * (end + max(abs(x) for x, y in sites) + 2)
    plane = _plane(cut)
    lo = min(y for x, y in sites)
    plane.h = max(y for x, y in sites) - lo + 1
    height = plane.h
    if transverse is not None:
        if height % 2 or transverse[0] >= transverse[1]:
            raise ValueError("need two equal patches and a nonempty contact")
        height //= 2
        geom = SimpleNamespace(
            d=2 * cut + 1,
            life=[Life(0, 0), Life(1, 0)],
            contacts=[Contact(*transverse, 0, 1, 1)],
        )
        delays = list(accumulate(timers, initial=0))
    stack = [[{} for _ in range(4)] for _ in timers]
    reached = [0] * len(stack)
    overflow = 0
    last = 0
    for t in range(end + 1):
        arrivals = {
            ((y - lo) // height, 0, x + cut, (y - lo) % height): bits
            for (x, y), bits in events.get(t, {}).items()
            if bits
        }
        for i, timer in enumerate(timers):
            fields = stack[i]
            if not arrivals and not any(fields):
                continue
            if transverse is not None:
                plane = Stage(geom, t, delays[i], timer if grace else 0, 2)
                plane.h = height
            reached[i] |= union(arrivals.values())
            if (t + phase - 1) % period == 0:
                fields = plane.drift(fields, None)
            fields, arrivals = update(plane, fields, arrivals, timer, False)
            for _ in range(2):
                fields, up = update(
                    plane, fields, {}, timer, True, retain_departures=True
                )
                if up:
                    raise AssertionError("promotion on extra")
            stack[i] = fields
            if fields[0]:
                last = t + 1
        overflow |= union(arrivals.values())
        if charges_only and t >= max(events) and not any(f[0] for f in stack):
            break
        if t >= max(events) and not any(any(f) for f in stack):
            break
    if not charges_only and any(any(f) for f in stack):
        raise AssertionError("timer bound violated")
    return {
        "reached": [b.bit_count() for b in reached],
        "overflow": overflow.bit_count(),
        "charge_ticks": last,
        "drained_by": None if charges_only else t,
    }


def inputs(width, height, rows, *, seed=81793, exhaustive=False, shots=2048):
    """All even histories for a small box, or a reproducible sparse/dense mix."""
    n = width * height * rows - 1
    if min(width, height, rows) < 1 or not n or (exhaustive and n > 17):
        raise ValueError("invalid box")
    if exhaustive:
        words = _words(2, n)
        shots = 1 << n
    rng = Random(seed)
    events = {}
    odd = 0
    for t in range(rows):
        row = events[t] = {}
        for i in range(width * height):
            if t + 1 == rows and i == width * height - 1:
                bits = odd
            elif exhaustive:
                bits = next(words)[0]
            else:
                bits = rng.getrandbits(shots) & (
                    (1 << (shots // 2)) - 1
                    | rng.getrandbits(shots)
                    & rng.getrandbits(shots)
                    & rng.getrandbits(shots)
                    & rng.getrandbits(shots)
                )
            odd ^= bits
            row[i % width - (width - 1) // 2, i // width] = bits
    return events, shots


def continuation(period, growth, phase, depth):
    """Replay the largest staggered ensemble with additional timed layers."""
    events, shots = inputs(10, 6, 5)
    timers = [6 * growth**i for i in range(depth)]
    return {
        "period": period,
        "growth": growth,
        "phase": phase,
        "shots": shots,
        "timers": timers,
        **simulate(events, timers, period, phase, charges_only=True),
    }


def experiment():
    runs = []
    for w, h, rows, full in ((3, 2, 3, True), (5, 4, 4, False), (10, 6, 5, False)):
        events, shots = inputs(w, h, rows, exhaustive=full)
        for p, g in ((2, 2), (2, 3), (2, 4), (3, 2), (3, 3), (4, 2)):
            timers = [6 * g**i for i in range(4)]
            for phase in range(p):
                runs.append(
                    dict(
                        box=[w, h, rows],
                        shots=shots,
                        exhaustive=full,
                        period=p,
                        growth=g,
                        phase=phase,
                        timers=timers,
                        **simulate(events, timers, p, phase),
                    )
                )
    # Recheck each strictly positive choice which overflowed at depth four.
    # Level five's input should be exactly the previous overflow set in count.
    extended = []
    for row in runs:
        p, g, phase = row["period"], row["growth"], row["phase"]
        if row["box"] != [10, 6, 5] or margins(p, g)["balance"] <= 1:
            continue
        if row["overflow"]:
            replay = continuation(p, g, phase, 5 if g == 4 else 7)
            if replay["reached"][:5] != [*row["reached"], row["overflow"]]:
                raise AssertionError("changed prefix on adding layers")
            extended.append(replay)
    return {
        "trials": sum(r["shots"] for r in runs),
        "cases": runs,
        "continuations": extended,
    }


if __name__ == "__main__":
    print(json.dumps(experiment(), indent=2))
