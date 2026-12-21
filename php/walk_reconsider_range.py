"""Physical finite-radius counterexamples in the ordinary walking output lap.

    python -m php.walk_reconsider_range > docs/walk-reconsider-range.json

Use the resident WAIT_OUT to ACCEPT transition. Only D0 remains occupied.
The data move exactly as in an unconstrained WAIT. No Y source or larger
factory is needed to test this part of the circuit at d > 7.
"""

import json
from collections import deque

import numpy as np
import pymatching
import stim

from .walk_circuit import data_sites, walking_memory
from .walk_dual import sheet
from .walk_failure_records import _offers
from .walk_faults import _wire, augmented
from .walk_reconsider import Reconsider

WAIT_OUT = ("WAIT", False, "CHECK")
ACCEPT = ("ACCEPT", False, "")


def _cut(c, t):
    return [i for i, op in enumerate(c) if op.name == "TICK"][6 * t]


def _inject(parts, wires):
    # X is a possible outcome on each independent occupied idle location.
    error = stim.Circuit()
    error.append("X_ERROR", wires, 1)
    forced = parts[0] + error + parts[1]
    return forced.compile_detector_sampler(seed=7).sample(1, separate_observables=True)


def _destructive(d, width, t, sites):
    """Check the physical endpoints independently with Z preparation and readout."""
    c = walking_memory(d, width, basis="Z", circumference=width)
    ids = {tuple(q): i for i, q in c.get_final_qubit_coordinates().items()}
    cut = _cut(c, t)
    events, truth = _inject((c[:cut], c[cut:]), [ids[q] for q in sites])
    positions = []
    for coords in c.get_detector_coordinates(only=np.flatnonzero(events[0]).tolist()).values():
        x, y, step, axis = map(int, coords)
        if axis or step != t:
            raise ValueError("unexpected physical detection")
        positions.append((step, (x - t) % width // 2, (y - t % 2) // 2))
    return sorted(positions), int(truth[0, 0])


def _distances(g, a, b):
    """Hop distances on the compiled detector graph, with absorbing boundaries."""
    seen = {a}
    queue = deque([(a, 0)])
    exit_length = pair_length = None
    while queue:
        v, depth = queue.popleft()
        if exit_length is None and v in g.bound:
            exit_length = depth + 1
        if v == b:
            pair_length = depth
        if pair_length is not None and exit_length is not None:
            return pair_length, exit_length
        for w in g.near[v]:
            if w not in seen:
                seen.add(w)
                queue.append((w, depth + 1))
    raise ValueError("unreachable target in WAIT_OUT")


def _pattern(d, g, c, t, count):
    # Number the top row of data sites from zero. Straddle the midpoint.
    left = (d - count) // 2
    sites = [(t + 2 * j + 1, 1) for j in range(left, left + count)]
    ids = [_wire(d, q) for q in sites]
    cut = _cut(c, t)
    idle = c[cut - 1]
    if (
        t % 2
        or not set(sites) <= data_sites(d, t)
        or idle.name != "DEPOLARIZE1"
        or not set(ids) <= {q.value for q in idle.targets_copy()}
    ):
        raise ValueError("expected occupied idle sites")
    parts = c[:cut].without_noise(), c[cut:].without_noise()
    events = np.zeros((1 << count, c.num_detectors), np.uint8)
    singles = []
    for j, q in enumerate(ids):
        dets, obs = _inject(parts, [q])
        if obs.any() or dets.sum() != 2:
            raise ValueError("expected an interior single edge")
        singles.append(np.flatnonzero(dets[0]).tolist())
        n = 1 << j
        events[n : 2 * n] = events[:n] ^ dets
    dets, obs = _inject(parts, ids)
    if obs.any() or not np.array_equal(dets[0], events[-1]):
        raise ValueError("simultaneous fault signs disagree with single injections")
    a, b = np.flatnonzero(dets[0]).tolist()
    positions = sorted([g.pos[a], g.pos[b]])
    checked, sign = _destructive(d, g.nt, t, sites)
    if sign or checked != positions:
        raise ValueError("open and destructive signatures disagree")
    dist, ea = _distances(g, a, b)
    _, eb = _distances(g, b, a)
    if dist != count or ea + eb != d - count:
        raise ValueError("expected a shortest spatial string")
    row = dict(
        faults=count,
        sites=sites,
        wires=ids,
        single_hits=singles,
        hits=[a, b],
        positions=positions,
        pair_distance=dist,
        boundary_distances=[ea, eb],
        true_x0=sign,
        radii={},
    )
    return events, row


def _reconsider(engine, g, events, hits):
    # A quiet prefix of d rows would have been consumed by the preceding
    # packet. The complete FIFO state at this boundary is empty.
    if events[:, : g.cuts[engine.d]].any():
        raise ValueError("nonempty prefix")
    ids = np.arange(len(events))
    engine.live = {int(i): (WAIT_OUT, np.empty(0, np.int32), 0) for i in ids}
    before = engine.service.copy()
    word = engine.decode_rows(WAIT_OUT, ACCEPT, events, len(g.outgoing), ids)
    if any(len(v) or p for _, v, p in engine.live.values()) or word[:, 1:].any():
        raise ValueError("unexpected frame or handoff")
    service = engine.service - before
    if service[1]:
        raise ValueError("port truncation")
    # Both full-pattern hits have exactly the same age. Every proposed
    # match therefore commits on their shared retirement clock.
    choices = _offers(engine, engine.make_decoder(WAIT_OUT, ACCEPT), hits)
    return dict(
        chosen=choices,
        predicted_x0=int(word[-1, 0]),
        wrong_proper_subsets=int(word[:-1, 0].sum()),
    )


def witness(d):
    if d < 9 or d % 2 == 0:
        raise ValueError("expected odd d >= 9")
    t = 2 * d
    g = sheet(d, WAIT_OUT)
    c = augmented(d, WAIT_OUT, ACCEPT, 0.001, 0.0001, d)
    tests = [_pattern(d, g, c, t, n) for n in (4, 5) if 2 * n < d]
    matcher = pymatching.Matching.from_detector_error_model(
        c.detector_error_model(decompose_errors=True)
    )
    for events, row in tests:
        matched = matcher.decode_batch(events)
        if matched.any():
            raise ValueError("unexpected matching failure")
        row["matching_x0"] = int(matched[-1, 0])
    del matcher, c
    for radius in (3, 4):
        engine = Reconsider(d, 0.001, 0.0001, 0, radius=radius, six=True, weighted="bounded")
        for events, row in tests:
            row["radii"][str(radius)] = _reconsider(engine, g, events, row["hits"])
        del engine
    return dict(d=d, round=t, retirement=t + d, cases=[r for _, r in tests])


def report():
    return dict(
        scope=(
            "Ordinary D0 motion in WAIT_OUT followed by ACCEPT. Four or five independent "
            "X faults on occupied idles after the indicated number of moving rounds. "
            "Singles and the simultaneous pattern are physically injected. All subsets "
            "follow by XOR. The full pattern is also checked with destructive Z readout. "
            "Both local decoders use bounded costs, eight ports and the six-hit solver. "
            "Positions are co-moving [round,x,y]. Null partners indicate separate exits. "
            "These software counterexamples test the rule beyond the RTL distances."
        ),
        runs=[witness(d) for d in (9, 11, 13)],
    )


if __name__ == "__main__":
    print(json.dumps(report(), indent=2))
