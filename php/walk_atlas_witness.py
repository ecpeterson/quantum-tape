"""Three physical X reset faults in the first ZZ window of NARROW.

Run python -m php.walk_atlas_witness 7. The input is a quiet sheet, with no
incoming errors. Stim certifies each intact physical fault individually.
The replay uses the original signed filter, atlas, and hierarchy.
"""
import argparse
import json
from collections import deque
from itertools import pairwise

import stim

from .walk_atlas_align import aligned_atlas
from .walk_dual import Join, sheet
from .walk_faults import _wire, slab
from .walk_hierarchy_factory import FactoryHierarchy, StreamRow


TEMPLATES = ("NARROW", "S+NARROW", "DUMP+NARROW")


def coordinates(d, span=3):
    """Local detector coordinates in the first horizontal surgery."""
    if d < 5 or d % 2 != 1:
        raise ValueError("need odd d >= 5")
    k = d // 2
    if not 3 <= span <= k+1:
        raise ValueError("need 3 <= span <= (d+1)/2")
    x = k + 1
    return tuple((t, x, x % 2) for t in range(d+k+1-span, d+k+2))


def path(d, g, span=3):
    """The detector IDs of the path in a NARROW sheet."""
    vertices = []
    for t, x, y in coordinates(d, span):
        v, = (i for i in range(g.cuts[t], g.cuts[t+1]) if g.pos[i] == (t, x, y))
        vertices.append(v)
    return tuple(vertices)


def _resets(d, key, vertices, g):
    faults = []
    query = stim.DetectorErrorModel("\n".join(f"error(1) D{u} D{v}" for u, v in pairwise(vertices)))
    c = slab(d, key, 0.001, 0.0001)
    for explanation in c.explain_detector_error_model_errors(dem_filter=query):
        if any(not t.dem_target.is_relative_detector_id() for t in explanation.dem_error_terms):
            raise ValueError("unexpected logical signature")
        u, v = (t.dem_target.val for t in explanation.dem_error_terms)
        t, x, y = g.pos[u]
        tick = 6*t + 1
        loc, = (loc for loc in explanation.circuit_error_locations
                if loc.instruction_targets.gate == "X_ERROR" and loc.tick_offset == tick)
        qubit, = loc.flipped_pauli_product
        if qubit.gate_target.value != _wire(d, (2*x+t, 2*y+t%2)):
            raise ValueError("reset fault not on the expected moving Z check")
        faults.append(dict(tick=tick, qubit=qubit.gate_target.value, detectors=[u, v]))
    faults.sort(key=lambda f: f["tick"])
    if [tuple(f["detectors"]) for f in faults] != list(pairwise(vertices)):
        raise ValueError("missing intact reset-fault explanation")
    return faults


def routes(d, span=3):
    """Explicit routes to L (left), P (seam start) and Q (seam end).

    The last boundary step costs one, so route cost is its vertex count.
    For P from u, start with span-2 same-time moves, then decrease t.
    """
    k = d // 2
    chain = coordinates(d, span)
    t, x, y = chain[0]
    l1 = [(t, x-i, y ^ (i%2)) for i in range(k+1)]
    p1 = [(t-max(0, i-span+2), x+i, y ^ (i%2)) for i in range(k)]
    t, x, y = chain[-1]
    l2 = [(t, x-i, y ^ (i%2)) for i in range(k+1)]
    q2 = [(t+i, x+i, y ^ (i%2)) for i in range(k)]
    p2 = [(t, x, y)] + [(t-1-i, x+i, 2-(y ^ (i%2))) for i in range(k)]
    return l1, p1, l2, p2, q2


def _distances(d, g, vertices):
    """Certify the local lower bounds and exhibit paths attaining them.

    In k internal steps from either endpoint, |dt| and |dx| <= 1 keep
    every vertex in the inspected box. The final boundary step costs one.
    Complete each path using the gauge of the source endpoint.
    """
    k = d // 2
    start, span = vertices[0], len(vertices) - 1
    todo = deque([start])
    gauge = {start: 0}
    addr = {}
    while todo:
        v = todo.popleft()
        t, x, y = g.pos[v]
        addr[t, x, y] = v
        if v in g.bound:
            m = g.bound[v] ^ gauge[v]
            if not (m == 1 and x == 1 or
                    m == 16 and x >= d-1 and t <= d+1 or
                    m == 0 and x >= d-1 and t >= 2*d-1):
                raise ValueError(f"unexpected local boundary {m} at {g.pos[v]}")
        for w, e in g.near[v].items():
            tt, xx, _ = g.pos[w]
            if max(abs(t-tt), abs(x-xx)) > 1:
                raise ValueError("nonlocal edge")
            if not (1 <= xx <= d+1 and d+1-span <= tt <= 2*d):
                continue
            if w in gauge and gauge[w] != (gauge[v] ^ e):
                raise ValueError("inconsistent edge labels")
            if w not in gauge:
                gauge[w] = gauge[v] ^ e
                todo.append(w)

    def check(points, label):
        route = [addr[q] for q in points]
        if any(v not in g.near[u] for u, v in pairwise(route)):
            raise ValueError(f"missing step along {points}")
        v = route[-1]
        if g.bound[v] ^ gauge[v] != label:
            raise ValueError("wrong boundary label")
        return len(route)

    labels = (1, 16, 1, 16, 0)
    l1, p1, l2, p2, q2 = (check(r, m) for r, m in zip(routes(d, span), labels, strict=True))
    return dict(local_vertices=len(gauge), start=dict(L=l1, P=p1, Q_at_least=k+2),
                end=dict(L=l2, P=p2, Q=q2))


def witness(d, template="NARROW", span=3, *, lap=2):
    if template not in TEMPLATES:
        raise ValueError("expected a NARROW route")
    if lap < 1:
        raise ValueError("lap numbers are one-based")
    key = template, False, ""
    g = sheet(d, key)
    vertices = path(d, g, span)
    if any(g.near[u][v] != 0 for u, v in pairwise(vertices)):
        raise ValueError("nontrivial path label")
    distances = _distances(d, g, vertices)
    faults = _resets(d, key, vertices, g)
    atlas = aligned_atlas(d, key)
    endpoints = vertices[0], vertices[-1]
    entries = [atlas.entries[v] for v in endpoints]
    engine = FactoryHierarchy(d, 0.001, 0.0001, 0, record=True)
    stream = StreamRow(Join(d, key, ...), engine)
    # Keep the absolute phase of the lap. Its entering state is empty.
    # Both endpoints are in the interior and no hits touch the ports.
    stream.clock = (lap - 1) * g.nt
    cleared = None
    for t in range(g.nt):
        stream.push({v: 1 for v in endpoints if g.pos[v][0] == t})
        if t >= g.pos[endpoints[-1]][0] and cleared is None and not (
                stream.charts or stream.q or stream.up):
            cleared = t
    guess = sum(b << i for i, b in enumerate(stream.pred))
    if (guess != 16 or stream.charts or stream.q or stream.up or
            engine.stats["promotions"] != 2 or entries[0][1] == entries[1][1]):
        raise ValueError(f"unexpected decoder behavior {entries} {guess} {engine.stats}")
    return dict(d=d, template=template, lap=lap, clear_row=cleared, span=span,
                vertices=vertices, coordinates=[g.pos[v] for v in vertices],
                faults=faults, distances=distances, endpoints=entries, actual=0,
                correction=guess, events=engine.log)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("d", type=int)
    parser.add_argument("--template", choices=TEMPLATES, default="NARROW")
    parser.add_argument("--span", type=int, default=3)
    parser.add_argument("--lap", type=int, default=2)
    options = parser.parse_args()
    print(json.dumps(witness(options.d, options.template, options.span, lap=options.lap), indent=2))
