"""Timing of communication across the split of one timed memory plane.

All offsets are in the comoving decoder chart, with the split between
0 and 1. Trail copies persist at the split. No final no-copy layer, lips
or surgery in these trials. Run with python -m php.walk_lake_balance.
"""

import json
from itertools import product

from .walk_lake_erosion import _plane
from .walk_lake_route import update


def first_pull(period, phase, a, b, rise=0):
    """Free-flight time from (-a,0) to a charge initially at (1+b,rise).

    Both were just loaded. The upper-right charge is too high to pull
    the lower-left one south, and neither charge starts on the divider.
    This returns a tick, even if the actual timer would fire first.
    """
    if not all(type(k) is int for k in (period, phase, a, b, rise)) or (
        period < 2 or not 0 <= phase < period or min(a, b) < 1 or rise < 0
    ):
        raise ValueError(
            "expected period >= 2, valid phase, positive offsets and nonnegative rise"
        )
    delta = (phase - 1) % period
    return a + b + rise + (a - 1 + delta) // (period - 1) + (a + delta) // (period - 1)


def check_pull(period, phase, a, b, rise):
    predicted = first_pull(period, phase, a, b, rise)
    cut = 4 * (predicted + 2)
    plane = _plane(cut)
    fields = [{}, {}, {}, {}]
    source, target = (0, 0, cut - a, cut // 2), (0, 0, cut + 1 + b, cut // 2 + rise)
    for j in range(predicted + 1):
        if (j + phase - 1) % period == 0:
            fields = plane.drift(fields, None)
        for sub in range(3):
            before = set(fields[0])
            fields, up = update(
                plane,
                fields,
                {source: 1, target: 1} if j == sub == 0 else {},
                predicted + 3,
                bool(sub),
                retain_departures=True,
            )
            if up:
                raise AssertionError("unexpected promotion")
            if j and before != set(fields[0]):
                if (j, sub) != (predicted, 1):
                    raise AssertionError(
                        (
                            "incorrect first pull",
                            period,
                            phase,
                            a,
                            b,
                            rise,
                            j,
                            sub,
                            predicted,
                        )
                    )
                return predicted
    raise AssertionError("no contact at prediction")


def row_trace(period, phase, growth, *, first=6, levels=4, a=2):
    """Run the real update on the invariant source row until collision or truncation.

    A point is [left, right, front] after a comparison. The third entry
    is the end of the east field connected to the left charge, clipped at
    the right charge. The final equal positions mark a collision. A layer
    change discards the signals and includes that tick's drift exactly once.
    """
    if any(type(z) is not int for z in (period, phase, growth, first, levels, a)) or (
        min(period, growth, first) < 2 or min(levels, a) < 1 or not 0 <= phase < period
    ):
        raise ValueError("invalid clocks or starting offset")
    timers = [first * growth**i for i in range(levels)]
    cut = sum(timers) + a + 3
    plane = _plane(cut)
    plane.h = 1
    arrivals = {(0, 0, cut - a, 0): 1, (0, 0, cut + 1 + a, 0): 1}
    layers = []
    now = 0
    result = {
        "period": period,
        "phase": phase,
        "growth": growth,
        "first": first,
        "a": a,
        "balance": (growth - 1) * (period - 1) / 2,
        "layers": layers,
        "first_pull": None,
        "collision": None,
    }
    for timer in timers:
        fields = [{}, {}, {}, {}]
        layer = {"start": now, "timer": timer, "points": []}
        layers.append(layer)
        for j in range(timer + 1):
            if j and (now + phase - 1) % period == 0:
                fields = plane.drift(fields, None)
            for sub in range(3):
                before = set(fields[0])
                fields, up = update(
                    plane, fields, arrivals, timer, bool(sub), retain_departures=True
                )
                arrivals = up
                if up:
                    if j != timer or sub or len(up) != 2:
                        raise AssertionError("unexpected promotion")
                    break
                if before and before != set(fields[0]) and result["first_pull"] is None:
                    result["first_pull"] = now
                if not fields[0]:
                    x = min(q[2] for q in before) - cut
                    layer["points"].append([x, x, x])
                    result["collision"] = now
                    return result
            if arrivals:
                break
            x, y = sorted(q[2] for q in fields[0])
            front = x
            while front < y and (0, 0, front + 1, 0) in fields[1]:
                front += 1
            layer["points"].append([x - cut, y - cut, front - cut])
            now += 1
    return result


def experiment():
    counts = {}
    for p in (2, 3, 4, 5):
        times = [
            check_pull(p, phase, a, b, rise)
            for phase, a, b, rise in product(
                range(p), range(1, 5), range(1, 4), (0, 1, 3)
            )
        ]
        counts[p] = {"trials": len(times), "max_tick": max(times)}
    traces = [
        row_trace(p, phase, g)
        for p in (2, 3, 4, 5)
        for phase in range(p)
        for g in (2, 3, 4, 5)
    ]
    return {"first_pull_checks": counts, "traces": traces}


if __name__ == "__main__":
    print(json.dumps(experiment(), separators=(",", ":")))
