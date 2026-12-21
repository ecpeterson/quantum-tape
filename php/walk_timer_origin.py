"""Separate coarsening, timer phase, filtering and motion on one error family.

    python -m php.walk_timer_origin > docs/walk-timer-origin.json

The stationary unrotated lattice has (d-1) by d checks in one sector. All
addresses below are (one-based column, zero-based row). No other input
arrives after the two endpoints. The selected sign is the right cut.
"""

import json
from dataclasses import replace

import numpy as np
import stim

from .walk_bridge import bridge
from .walk_faults import _wire
from .walk_hierarchy import Hierarchy, Level, deadline
from .walk_hierarchy_probe import phase_probe
from .walk_lake import differences
from .walk_reconsider_range import _cut, _inject
from .walk_stream_fast import decode


def unrotated(d, n, t):
    """Independent stationary gate simulation, n data Xs from each end."""
    c = stim.Circuit.generated(
        "surface_code:unrotated_memory_z", distance=d, rounds=t + 1
    ).flattened()
    ids = {tuple(v): i for i, v in c.get_final_qubit_coordinates().items()}
    sites = [(0, 2 * i) for i in (*range(n), *range(d - n, d))]
    cut = [i for i, op in enumerate(c) if op.name == "MR"][t - 1] + 1
    events, obs = _inject((c[:cut], c[cut:]), [ids[q] for q in sites])
    coords = c.get_detector_coordinates(only=np.flatnonzero(events[0]).tolist())
    # In Stim's orientation the measured Z representative is the top row.
    # Reflect Stim y so the corresponding cut lies on decoder right.
    hits = sorted((int(s), (2 * d - 1 - int(y)) // 2, int(x) // 2) for x, y, s in coords.values())
    assert obs[0, 0] and hits == [(t, n, 0), (t, d - n, 0)]
    return dict(data=sites, hits=hits, truth=int(obs[0, 0]))


def rotated(d, walking):
    """Force the same four end faults at occupied idles, changing only gait."""
    t = 4
    e = bridge(d, t + 1, 0.001, walking=walking, noise="circuit")
    c = e.circuit
    cut = _cut(c, t)
    sites = [(2 * j + 1 + (t if walking else 0), 1) for j in (0, 1, d - 2, d - 1)]
    wires = [_wire(d, q) for q in sites]
    idle = next(
        op for op in reversed(list(c[:cut])) if op.name not in ("DETECTOR", "OBSERVABLE_INCLUDE")
    )
    assert idle.name == "DEPOLARIZE1" and set(wires) <= {v.value for v in idle.targets_copy()}
    events, obs = _inject((c[:cut].without_noise(), c[cut:].without_noise()), wires)
    hits = [(s, x + 1, y) for s, x, y in np.argwhere(events.reshape(e.shape)).tolist()]
    assert obs[0, 0] and hits == [(t, 2, 0), (t, d - 2, 0)]
    return dict(data=sites, hits=hits, truth=int(obs[0, 0]))


class RepeatedGrid(Level):
    """A timing control with identical stride and timer but no spatial contraction."""

    def parent(self, q):
        return q


def direct(d, n, tick, timer, *, square=True, shrink=True):
    """Feed hits directly into spatial level 0, bypassing the entire filter."""
    ca = Hierarchy(d, timer=timer)
    if square:
        ca.layout = [replace(l, h=(d + l.stride - 1) // l.stride) for l in ca.layout]
    stop = deadline(ca.layout, tick)
    if not shrink:
        ca.layout = [RepeatedGrid(d - 1, d, l.stride, l.timer) for l in ca.layout]
        # The last level has >2 columns, invalidating deadline(). Give
        # this control a longer finite horizon and record any timeout.
        stop = 60 * d
    arrivals = []
    for t in range(stop + 1):
        events = {(n, 0): 1, (d - n, 0): 1} if t == tick else {}
        busy, frame = ca.advance(events, hits=[])
        for l, s in zip(ca.layout, frame["levels"]):
            if s["incoming"]:
                arrivals.append([l.w, t, t // l.stride])
        if t >= tick and not busy:
            return dict(landings=arrivals, finish=t, prediction=ca.cut)
    return dict(landings=arrivals, finish=None, prediction=None)


def filtered(d, exit_width, timer):
    """Clock the original two-tick walking front on this specific four-fault input."""
    ca = Hierarchy(d, timer=timer, exit_width=exit_width)
    for t in range(7):
        bits = [int(t == 4 and x in (2, d - 2) and y == 0) for x, y in ca.layout[0].sites]
        up, change = ca.bottom.push(t, bits)
        if t < 6:
            assert not up and not change
    assert not any(ca.bottom.q)
    if exit_width == 2:
        assert not up and change == 1
        return dict(landings=[], finish=6, prediction=change)
    assert up == {(2, 0): 1, (d - 2, 0): 1} and not change
    return direct(d, 2, 6, timer, square=False)


def full_resolution(d):
    """The published numerical clock on the stationary unrotated lattice."""
    x = np.zeros((20, 11, d, d), bool)
    for t in range(10):
        x[t, t, [0, -1], 0] = True
        x[t + 10, t, [0, 1, -2, -1], 0] = True
    phi, truth = differences(
        x, np.zeros((20, 11, d - 1, d - 1), bool), np.zeros((20, 10, d - 1, d), bool)
    )
    assert truth.all()
    prediction, busy = decode(phi)
    out = {}
    for name, start in [("two", 0), ("four", 10)]:
        s = slice(start, start + 10)
        out[name] = dict(
            wrong_times=np.flatnonzero(~prediction[s] & ~busy[s]).tolist(),
            unfinished_times=np.flatnonzero(busy[s]).tolist(),
        )
    return out


def report():
    trials = []
    for d in (9, 17, 33):
        sources = dict(
            stationary_two=unrotated(d, 1, 6),
            stationary_four=unrotated(d, 2, 4),
            rotated_still=rotated(d, False),
            rotated_moving=rotated(d, True),
        )
        assert sources["stationary_four"]["hits"] == sources["rotated_still"]["hits"]
        assert sources["stationary_four"]["hits"] == sources["rotated_moving"]["hits"]
        tests = []
        for timer in (4, 10, 20):
            upper = direct(d, 2, 6, timer)
            front = filtered(d, 1, timer)
            assert upper == front
            tests.append(
                dict(
                    timer=timer,
                    bare_two=direct(d, 1, 6, timer),
                    bare_four=direct(d, 2, 4, timer),
                    delayed_four=upper,
                    phases=phase_probe(d, timer),
                    walking_four_one_column=front,
                    walking_four_two_columns=filtered(d, 2, timer),
                )
            )
        no_shrink = dict(
            bare_two=direct(d, 1, 6, 4, shrink=False), bare_four=direct(d, 2, 4, 4, shrink=False)
        )
        trials.append(dict(d=d, injections=sources, results=tests, no_shrink_timer_four=no_shrink))
    return dict(
        coordinates="Hits are [tick, one-based column, zero-based row]. Data are lab coordinates. Landings are [width, tick, local tick].",
        controls=trials,
        full_resolution={d: full_resolution(d) for d in (9, 13, 17, 19, 25, 31)},
    )


if __name__ == "__main__":
    print(json.dumps(report(), indent=2))
