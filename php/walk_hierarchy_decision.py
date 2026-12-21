"""Probe a late parity change across SWAP3 to T and bound the last decision update."""

import json
from pathlib import Path

import numpy as np

from .walk_atlas_align import aligned_atlas
from .walk_dual import forward, sheet
from .walk_faults import _wire, slab
from .walk_hierarchy import deadline, levels
from .walk_hierarchy_factory import FactoryHierarchy, StreamRow
from .walk_program import sequence
from .walk_reconsider_range import _cut, _inject

SWAP = ("SWAP3", False, "")
T = ("T", False, "")
WAIT = ("WAIT", True, "T")


def inject(d, key=SWAP):
    w = 14 * (d + 1)
    t = w - 2
    c = slab(d, key, 0.001, 0.0001)
    ix = _cut(c, t)
    sites = [((4 * (2 * d + 2) + t + 2 * j + 1) % w, 1) for j in (0, 1)]
    wires = [_wire(d, q) for q in sites]
    assert c[ix - 1].name == "DEPOLARIZE1" and set(wires) <= {
        v.value for v in c[ix - 1].targets_copy()
    }
    hits, truth = _inject((c[:ix].without_noise(), c[ix:].without_noise()), wires)
    assert hits.sum() == 1 and np.flatnonzero(truth).tolist() == [4]
    return dict(row=t, sites=sites, wires=wires, vertex=int(np.flatnonzero(hits)[0]), truth=16)


def replay(d, engine, data, lap):
    """Start at a quiet SWAP3 prefix, carrying the true automaton phase."""
    w = 14 * (d + 1)
    engine.log.clear()
    live = engine.stream()
    line = live.line = StreamRow(engine.make_decoder(SWAP, ...), engine)
    line.clock = (lap - 2) * w
    packets = []
    for key, nxt in ((SWAP, T), (T, WAIT)):
        for t in range(line.t, w + d):
            if t == w // 2 - 6:
                live.issue(nxt)
            events = {data["vertex"]: 1} if key == SWAP and t == data["row"] else {}
            line.push(events)
        packets.append(live.retire(key))
    mask = forward(packets[0], "T") ^ packets[1]
    return dict(
        lap=lap,
        packets=packets,
        correction=mask,
        needed=forward(16, "T"),
        events=[dict(e, t=e["t"] - (lap - 1) * w) for e in engine.log],
    )


def horizon(d, op, *, launch=False):
    key = op, launch, ""
    a = aligned_atlas(d, key)
    g = sheet(d, key)
    mask = 1024 if op == "T" else 15360
    # Every direct decision contribution uses a signed arc, an inherited
    # hint derived from local arcs, or the base of a promoted endpoint.
    # A hint can reach at most a two-hop neighbor before the latter's
    # two-tick deadline. T and CHECK edges span at most one row in
    # the decision region. The mixed Y preparation is far downstream.
    birth = max(t for m, t in a.last.items() if m & mask)
    last_base = max((g.pos[i][0] for i, (b, _, _) in enumerate(a.entries) if b & mask), default=-1)
    last_edge = -1
    for u, v, _, m in g.arcs.tolist():
        if m & mask:
            last_edge = max(last_edge, g.pos[u][0], g.pos[v][0] if v >= 0 else -1)
    # A late pair from a subsequent sheet must never tag the decision.
    assert last_edge < g.nt - 4
    return dict(
        ambiguity=birth, base=last_base, edge=last_edge, direct=max(last_base + 2, last_edge + 4)
    )


def schedule(d):
    w = 14 * (d + 1)
    specs = {op: horizon(d, op) for op in ("T", "CHECK")}
    decisions = []
    for i, v in enumerate(sequence()):
        if v.name not in specs:
            continue
        tag = specs[v.name]
        last = max(tag["direct"], deadline(levels(d), i * w + tag["ambiguity"]) - i * w)
        # Compare final end-of-tick solution to first available
        # following capture edge. Reserve one edge to register it.
        capture = w + w // 2 - 8
        decisions.append(
            dict(
                lap=i + 1,
                op=v.name,
                last=last,
                capture=capture,
                spare=capture - 1 - last,
                one_lap_spare=capture - w - 1 - last,
            )
        )
    return dict(d=d, width=w, support=specs, decisions=decisions)


def main():
    d = 7
    data = inject(d)
    e = FactoryHierarchy(d, 0.001, 0.0001, 1, record=True)
    cases = []
    for lap in range(7, 120, 8):
        row = replay(d, e, data, lap)
        print(row, flush=True)
        cases.append(row)
    result = dict(injection=data, cases=cases, schedule=schedule(d))
    Path("docs/walk-hierarchy-decision.json").write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
