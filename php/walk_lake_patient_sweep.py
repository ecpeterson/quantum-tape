"""Transport signed switch neighborhoods from a short physical circuit.

Generate the projected edges from the intact DEM by selecting the X-only
and Z-only terms. Check that *all* mixed terms factor correctly before
using those edges. The offline graph is used to choose tests only.
"""

import json
from collections import Counter, defaultdict
from itertools import combinations

from .walk_lake_compact import geometry
from .walk_lake_patient import Calendar
from .walk_lake_patient_trials import score
from .walk_lake_repeat import compile_walk
from .walk_lake_spaced import windows


def _edges(run):
    # One row index and one parity bit per detector. Use the occurrence ID
    # here, because a retiring patch can give two clicks at one address.
    positions = [run.position(i) for i in range(run.cuts[-1])]
    sector = [(x + y) % 2 for t, x, y in positions]
    models = run.circuit.detector_error_model(flatten_loops=True)

    def terms():
        for op in models:
            if op.type != "error":
                continue
            parts = [[], []]
            mask = 0
            for target in op.targets_copy():
                if target.is_relative_detector_id():
                    parts[sector[target.val]].append(target.val)
                elif target.is_logical_observable_id():
                    mask ^= 1 << target.val
                else:
                    raise AssertionError("unexpected separator")
            if max(map(len, parts)) > 2:
                raise AssertionError("nongraphlike sector")
            yield tuple(sorted(parts[0])), tuple(sorted(parts[1])), mask

    edges = {(): 0}
    for left, right, mask in terms():
        if left and right:
            continue
        if edges.setdefault(left or right, mask) != mask:
            raise AssertionError("ambiguous sign")
    checked = 0
    for left, right, mask in terms():
        if edges[left] ^ edges[right] != mask:
            raise AssertionError("sector signs disagree")
        checked += 1
    del edges[()]
    return positions, edges, checked


def sweep(d=7, *, layout=None):
    # All changes are at least eight comparisons apart even in the reference.
    template = windows(d, 8, 24, 8)
    src = geometry(d, template)
    c = Calendar.scaled(d)
    schedule = c.schedule()
    dst = schedule.geom
    run = compile_walk(d, template, p=0.001, idle=0.0001, layout=layout)
    positions, edges, terms = _edges(run)
    adj = defaultdict(list)
    for edge, mask in edges.items():
        for v in edge:
            adj[v].append((edge, mask))
    moves = dict(zip(c.switches(src), c.switches(dst), strict=True))
    switches = []
    for a, b in moves.items():
        around = range(run.cuts[max(0, a - 1)], run.cuts[min(len(run.rows), a + 1)])
        singles = set()
        strings = set()

        def move(v, a=a, b=b):
            t, x, y = positions[v]
            if not a - 2 <= t <= a + 1:
                raise AssertionError("nonlocal projected edge")
            i = src.vertex(t, x, y)
            j = dst.vertex(t + b - a, x, y)
            if src.site[i] != dst.site[j] or src.phi[i] != dst.phi[j]:
                raise AssertionError("incompatible local tap")
            return j

        for v in around:
            near = adj[v]
            for e, m in near:
                singles.add((tuple(sorted(map(move, e))), m))
            for (e, m), (f, n) in combinations(near, 2):
                strings.add((tuple(sorted(map(move, set(e) ^ set(f)))), m ^ n))
        switches.append(
            {
                "source": a,
                "target": b,
                "singles": _check(schedule, singles),
                "strings": _check(schedule, strings),
            }
        )
    return {
        "d": d,
        "source_rounds": src.times - 1,
        "target_rounds": dst.times - 1,
        "intact_terms": terms,
        "projected_edges": len(edges),
        "phases": schedule.period,
        "switches": switches,
    }


def _check(schedule, patterns):
    cases = sorted(patterns)
    totals = Counter()
    for phase in range(schedule.period):
        for i in range(0, len(cases), 8192):
            row = score(schedule, cases[i : i + 8192], phase)
            for k, v in enumerate(row.pop("reached")):
                row["level_" + str(k)] = v
            del row["phase"]
            totals.update(row)
    return totals


if __name__ == "__main__":
    print(json.dumps(sweep(), indent=2))
