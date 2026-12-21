"""Check a timed condensing seam with arbitrary initial charges and messages.

Run with python -m php.walk_lake_squeeze. Use actual Stage and update,
but isolate one contact and label the two absorbing epochs separately.
This tests the squeeze and parity bounds, not a circuit noise model.
"""

import json
from random import Random
from types import SimpleNamespace

from .walk_ca import parity, union
from .walk_lake_overlap import Stage
from .walk_lake_route import Contact, Life, update


def audit(
    radius=2,
    height=4,
    load=3,
    *,
    period=2,
    phase=0,
    transition="open",
    retain_departures=True,
    seed=0,
    shots=1024,
    exhaustive=False,
):
    """Initial support and every arrival lie in [-R,R] × [0,H].

    Each initial field has ages 0..2 with slack to the first expiry.
    Bit lanes are independent trials. In exhaustive mode enumerate all
    occupancies at fixed ages, including all staggered arrival sets.
    """
    if (
        any(type(v) is not int for v in (radius, height, load, period, phase, shots))
        or min(radius, height) < 0
        or min(load, shots) < 1
        or period < 2
        or not 0 <= phase < period
    ):
        raise ValueError("invalid box or drift clock")
    if transition not in ("open", "join", "split"):
        raise ValueError("unknown transition")
    squeeze = load + radius * period
    settle = squeeze + (2 * height if retain_departures else 4 * height + 2)
    timer = settle + 4  # Initial age ≤ 2. Extra passes can erase one tick early.
    end = timer + load
    d = 2 * (radius + end + height + 2) + 1  # No other divider in the cone.
    switch = load + radius * period // 2
    start = switch if transition == "join" else 0
    stop = switch if transition == "split" else end + 1

    def lip(i, s, side, t):
        if side != (1 if i == 0 else -1):
            raise AssertionError("remote lip")
        return 1 if t < stop else 2

    geom = SimpleNamespace(
        d=d,
        contacts=[Contact(start, stop, 0, 1, 0)],
        life=[Life(0, 0), Life(1, 0)],
        lip=lip,
    )

    def site(x, y):
        return (0, 0, d + x, y) if x <= 0 else (1, 0, x, y)

    def column(q):
        return q[2] if q[0] else q[2] - d

    box = [site(x, y) for x in range(-radius, radius + 1) for y in range(height + 1)]
    rng = Random(seed)
    if exhaustive:
        n = len(box) * (4 + load)
        if n > 16:
            raise ValueError("too many exhaustive inputs")
        shots = 1 << n
        masks = iter(((1 << shots) - 1) // ((1 << (1 << j)) + 1) for j in range(n))

    def sample():
        if exhaustive:
            return next(masks)
        # Mix dense inputs and sparse ones in the same run.
        dense = (1 << (shots // 2)) - 1
        return rng.getrandbits(shots) & (
            dense | (rng.getrandbits(shots) & rng.getrandbits(shots))
        )

    fields = [{q: {rng.randrange(3): sample()} for q in box} for _ in range(4)]
    source = parity(union(a.values()) for a in fields[0].values())
    expected = 2 if transition == "split" else 1
    exits = 0
    parent = 0
    last_off = last_multiple = 0

    def pay(label, bits):
        nonlocal exits
        if bits and label != expected:
            raise AssertionError(("wrong epoch", label))
        exits ^= bits

    for t in range(1, end + 1):
        plane = Stage(geom, t, 0, timer, 2)
        arrivals = {q: sample() for q in box} if t <= load else {}
        source ^= parity(arrivals.values())
        plane.clean(fields, arrivals, pay)
        if (t + phase - 1) % period == 0:
            fields = plane.drift(fields, pay)
        for extra in (False, True, True):
            fields, up = update(
                plane,
                fields,
                {} if extra else arrivals,
                timer,
                extra,
                retain_departures=retain_departures,
            )
            if up:
                if t <= settle or transition == "split" or any(map(column, up)):
                    raise AssertionError(("premature or off-seam expiry", t))
                for bits in up.values():
                    if parent & bits:
                        raise AssertionError("multiple promotions")
                    parent |= bits
                receiver = Stage(geom, t, timer, timer, 2)
                receiver.clean([{}, {}, {}, {}], up, pay)
                if up:
                    raise AssertionError(("live parent arrival", t))
        r = max(0, radius - max(0, t - load) // period)
        if (
            any(abs(column(q)) > r for q in fields[0])
            or any(column(q) < -r for f in fields[1:3] for q in f)
            or any(column(q) > r for q in fields[3])
        ):
            raise AssertionError(("squeeze bound", t, r))
        if any(map(column, fields[0])):
            last_off = t
        if t >= squeeze and transition == "split" and fields[0]:
            raise AssertionError(("split residue", t))
        seen = 0
        for ages in fields[0].values():
            bits = union(ages.values())
            if seen & bits:
                last_multiple = t
            seen |= bits
        if last_multiple >= settle:
            raise AssertionError(("vertical contraction", t))
    if any(fields) or exits != source:
        raise AssertionError("wrong parity or residue")
    return {
        "radius": radius,
        "height": height,
        "load": load,
        "period": period,
        "phase": phase,
        "transition": transition,
        "retain_departures": retain_departures,
        "seed": seed,
        "shots": shots,
        "exhaustive": exhaustive,
        "squeeze": squeeze,
        "settle": settle,
        "last_off": last_off,
        "last_multiple": last_multiple,
        "odd": source.bit_count(),
        "parent": parent.bit_count(),
    }


def run():
    cases = []
    for keep in (True, False):
        for phase in range(2):
            for r, h in ((0, 2), (1, 0)):
                cases.append(
                    audit(r, h, 1, phase=phase, exhaustive=True, retain_departures=keep)
                )
        for p in (2, 3, 4):
            for phase in range(p):
                for transition in ("open", "join", "split"):
                    cases.append(
                        audit(
                            period=p,
                            phase=phase,
                            seed=100 * p + phase,
                            transition=transition,
                            retain_departures=keep,
                        )
                    )
    return {"shots": sum(c["shots"] for c in cases), "cases": cases}


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
