"""Offline replay of the three physical WAIT counterexamples.


Each fault subset is decoded at build time. Only syndrome bits enter
the rolling rules. The three full traces are checked against the stored
physical injection study.
"""

import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "docs/walk-dual-witness.json"


def _offers(engine, graph, live):
    """Expose proposals of the same native kernel at a retirement."""
    import numpy as np

    ids = np.asarray(live, np.int32)
    limit = np.array([0, len(ids)], np.int32)
    chosen = np.full(len(ids), -1, np.int32)
    result = np.zeros(5, np.uint64)
    stats = np.zeros(16, np.int64)
    graph.fn.offers(
        graph.ptr,
        1,
        limit.ctypes.data,
        ids.ctypes.data,
        engine.steps,
        engine.passes,
        engine.refine,
        result.ctypes.data,
        stats.ctypes.data,
        chosen.ctypes.data,
    )
    return [(v, live[j] if j >= 0 else None) for v, j in zip(live, chosen, strict=True)]


def _decision(g, a, b):
    if b is None:
        _, x, _ = g.pos[a]
        return [a, "L" if x <= 3 else "R"]
    return [a, b]


def _simulate(g, engine, table, key, positions, selected, times):
    import numpy as np

    from .walk_dual import Rolling

    hits = set()
    for fault in selected:
        hits.symmetric_difference_update(fault["hits"])
    expected = 0
    for f in selected:
        expected ^= f["mask"]
    record = np.zeros((1, g.end), np.uint8)
    record[0, sorted(hits)] = 1
    engine.live[0] = (key, np.empty(0, np.int32), 0)
    full = engine.decode_rows(key, key, record, len(g.a.outgoing), [0])[0]
    if any(full[1:]) or engine.live.pop(0)[1].size:
        raise ValueError("unexpected other signs or pending detector")
    line = Rolling(g, Counter())
    line.t = times[0]
    live = []
    frames = []
    early = late = 0
    for t in times:
        incoming = sorted(v for v in hits if positions[v][0] == t)
        live.extend(incoming)
        due = {v for v in live if positions[v][0] == t - 7}
        committed = []
        if due:
            for a, b in _offers(engine, table, live):
                if a in due and (b not in due or b > a):
                    committed.append(_decision(g, a, b))
            for a, b in committed:
                live.remove(a)
                if isinstance(b, int):
                    live.remove(b)
                late ^= b == "L"

        pairs = []

        def record_choice(kind, a, b, mask, bits):
            # Only X0 can change in these D0 memory traces. Its parity
            # identifies the selected side of a boundary route.
            if bits != 1 or mask not in (0, 1) or (b >= 0 and mask):
                raise ValueError("unexpected route in D0 witness")
            pairs.append([a, b if b >= 0 else ("L" if mask else "R")])

        line.trace = record_choice
        line.push(dict.fromkeys(incoming, 1))
        for _, b in pairs:
            early ^= b == "L"
        if early != line.pred[0]:
            raise ValueError("inconsistent boundary sign")
        frames.append(
            dict(
                round=t,
                pending=sorted(line.q),
                promoted=sorted(line.up),
                hints={str(v): sorted(h) for v, h in line.hints.items()},
                x0=line.pred[0],
                rolling=pairs,
                live=live.copy(),
                delayed=committed,
                late=late,
            )
        )
    if line.up or line.q or live or late != int(full[0]) or late != expected:
        raise ValueError("inconsistent final frame")
    return dict(hits=sorted(hits), expected=expected, frames=frames)


def packet(report):
    from .walk_dual import Join
    from .walk_dual_witness import WAIT
    from .walk_reconsider import Reconsider

    engine = Reconsider(
        7, 0.001, 0.0001, 17, stride=1, ports=8, radius=3, steps=8, passes=3, refine=2
    )
    table = engine.make_decoder(WAIT, WAIT)
    g = Join(7, WAIT, WAIT)
    out = {}
    for name, trial in report["examples"].items():
        faults = trial["faults"]
        positions = {
            v: xyz for f in faults for v, xyz in zip(f["hits"], f["positions"], strict=True)
        }
        if any(g.pos[v] != tuple(xyz) for v, xyz in positions.items()):
            raise ValueError("stale detector geometry")
        times = [row["round"] for row in trial["trace"]]
        subsets = [
            _simulate(
                g,
                engine,
                table,
                WAIT,
                positions,
                [f for i, f in enumerate(faults) if n >> i & 1],
                times,
            )
            for n in range(8)
        ]
        full = subsets[7]
        for got, want in zip(full["frames"], trial["trace"], strict=True):
            if any(got[k] != v for k, v in want.items()):
                raise ValueError("retirement history differs from physical witness")
        if (full["hits"], full["expected"], full["frames"][-1]["x0"]) != (
            trial["hits"],
            trial["actual"],
            trial["rolling"],
        ):
            raise ValueError("fault signatures differ from physical witness")
        out[name] = dict(faults=faults, positions=positions, subsets=subsets)
    rows = [r for r in report["trials"] if r["d"] == 7]
    return dict(
        cases=out,
        counts={
            k: sum(r[k] for r in rows)
            for k in ("shots", "rolling_wrong", "pooled_wrong", "matching_wrong")
        },
    )
