"""Source-free message extinction on an upper Lake slice.

Count from the end of the last comparison that may emit messages.
There must be no remaining charges and no further arrivals. A single
unwrapped chart must work throughout, with every active link a signed
unit step. Removing links or erasing cells is allowed.

Run python -m php.walk_lake_tail for the full-box checks and wrap control.
"""

import json
from itertools import product
from types import SimpleNamespace


def tail_bound(span):
    """Upper bound in full comparisons for at most one drift per two ticks.

    span = (u_max - u_min) + (v_max - v_min) over all initial messages.
    In particular, a single occupied site has span zero.

    For channel (dx, dy) use the rank dx*u + dy*v. Without coupling,
    the ordinary update increases the minimum rank by at least one
    and the maximum by at most one. A stationary survivor needs a
    predecessor one rank lower. Each of the two extra updates also
    increases the minimum by at least one and cannot raise the maximum.
    Drift, including a stationary center copy, adds at most two to the
    rank span. So every pair of comparisons cuts the span by at least
    two. A negative bound on span means the channel must be empty.

    The ++ channel is autonomous and vanishes in N comparisons. The
    other two can hold cells using ++ votes. While ++ is present their
    spans grow by at most one per comparison plus two per drift, hence
    at most 2*N in total. From span <= span_initial + 2*N they need
    at most another 3*N comparisons by the uncoupled argument.
    """
    if type(span) is not int or span < 0:
        raise ValueError("span must be a nonnegative integer")
    n = 2 * (span // 2 + 1)
    return 4 * n


def _plane(w, h, *, cut=False, wrap=False):
    from .walk_lake_route import Life, Plane

    geom = SimpleNamespace(life=[Life(0, 0)], contacts=[])
    plane = Plane(geom, SimpleNamespace(w=w, h=h), 0, 0)
    if cut:
        # A moving line of absorbing sites. The box has spare room on
        # every side so only these artificial cuts can be encountered.
        def wall(q):
            _, _, x, y = q
            if (x - w // 2 + 3 * (y - h // 2) + plane.t) % 17 == 0:
                return 0

        plane.wall = wall
    if wrap:
        plane.links = {(0, 0, sign): 0 for sign in (-1, 1)}
    return plane


def _step(plane, fields, drift, limit):
    """One full comparison in the same order as overlap.Decoder.push."""
    from .walk_lake_route import update

    plane.clean(fields, {}, None)
    if drift:
        fields = plane.drift(fields, None, copy_center=True)
    for extra in (False, True, True):
        fields, up = update(plane, fields, {}, limit, extra)
        if fields[0] or up:
            raise AssertionError("messages generated a charge")
    return fields


def _spans(fields):
    for channel, (dx, dy) in zip(fields[1:], ((1, 1), (1, -1), (-1, 1)), strict=True):
        ranks = [dx * x + dy * y for _, _, x, y in channel]
        yield max(ranks) - min(ranks) if ranks else None


def box_trial(width, height, offset, period, phase, *, cut=False, limit=0, age=0):
    """Return comparisons to clearance of ++ and of all three channels.

    Width and height count sites. Offset is the left edge relative to the
    left center column. Fill all three channels. Without a timer the
    Boolean rules are monotone in their input supports, so no subset of
    this box can live longer on the same chart.
    """
    if width < 1 or height < 1 or period < 2 or not 0 <= phase < period:
        raise ValueError("invalid box or drift clock")
    if not (0 <= age < limit or age == limit == 0):
        raise ValueError("invalid initial message age")
    bound = tail_bound(width + height - 2)
    # A message can move at most two sites per comparison including drift.
    margin = 2 * bound + max(width + abs(offset), height) + 1
    plane = _plane(2 * margin, 2 * margin, cut=cut)
    box = [
        (0, 0, margin + offset + x, margin + y)
        for x, y in product(range(width), range(height))
    ]
    fields = [{}] + [{q: {age: 1} for q in box} for _ in range(3)]
    spans = tuple(_spans(fields))
    primary = None
    # Each extra pass checks age+1 against the timer without incrementing.
    stop = min(bound, max(1, limit - 1 - age)) if limit else bound
    for t in range(stop):
        plane.t = t
        drift = (t + phase - 1) % period == 0
        fields = _step(plane, fields, drift, limit)
        old, spans = spans, tuple(_spans(fields))
        for k, (before, after) in enumerate(zip(old, spans, strict=True)):
            coupled = k != 0 and old[0] is not None
            change = 2 * drift + (1 if coupled else -2)
            if after is not None and (before is None or after > before + change):
                raise AssertionError(("rank span", t, k, before, after, change))
        if primary is None and spans[0] is None:
            primary = t + 1
        if primary is None and t + 1 >= bound // 4:
            raise AssertionError("primary exceeded its erosion bound")
        if not any(fields):
            return primary, t + 1
    raise AssertionError(("tail exceeded bound", width, height, offset, period, phase))


def wrap_control():
    """A transverse cycle invalidates the required global rank.

    Both columns are central. They retain drift copies and each site has
    a transverse predecessor. A fixed point of both comparison types
    certifies indefinite persistence, regardless of drift phase.
    """
    plane = _plane(2, 6, wrap=True)
    column = {(0, 0, x, y): {0: 1} for x, y in product((1, 2), range(6))}
    state = [{}, column, {}, {}]
    for drift in (False, True):
        if _step(plane, state, drift, 0) != state:
            raise AssertionError("wrapped field was not stationary")
    fields = state
    for t in range(5):
        fields = _step(plane, fields, t % 2 == 0, 6)
        if any(fields) != (t < 4):
            raise AssertionError("incorrect clearance by timer")
    return {"untimed_fixed_point": True, "timer_6_clearance": 5}


def experiment(max_side=8):
    """Check every dimension, central alignment, clock phase and cut mode."""
    if max_side < 1:
        raise ValueError("empty dimension range")
    sides = range(1, max_side + 1)
    rows = []
    for period in (2, 3):
        for phase, cut in product(range(period), (False, True)):
            count = max_primary = max_tail = 0
            for width, height in product(sides, repeat=2):
                for offset in range(1 - width, 3):
                    primary, tail = box_trial(
                        width, height, offset, period, phase, cut=cut
                    )
                    count += 1
                    max_primary = max(max_primary, primary)
                    if tail > max_tail:
                        max_tail = tail
                        witness = {
                            "width": width,
                            "height": height,
                            "offset": offset,
                            "bound": tail_bound(width + height - 2),
                        }
            rows.append(
                {
                    "period": period,
                    "phase": phase,
                    "moving_cuts": cut,
                    "boxes": count,
                    "max_primary": max_primary,
                    "max_tail": max_tail,
                    "tail_witness": witness,
                }
            )
    return {
        "max_side": max_side,
        "boxes": sum(r["boxes"] for r in rows),
        "untimed": rows,
        "timer_6_clearance_by_age": [
            box_trial(8, 8, -3, 2, 1, limit=6, age=a)[1] for a in range(6)
        ],
        "wrapped_control": wrap_control(),
    }


if __name__ == "__main__":
    print(json.dumps(experiment(), indent=2))
