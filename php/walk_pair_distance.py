"""Physical fault lower bounds for open templates and selected two-template joins.

Run python -m php.walk_pair_distance. Project each undecomposed physical
signature onto the X or Z detector records, one edge at most per fault.
An original silent set stays silent under projection. Its projected edges
form an even graph after joining one-ended edges to a common ground. A
flipped sign forces an odd cycle there, giving a lower bound. The projected
cycle itself need not lift to a silent set in the unprojected circuit.
"""

from collections import Counter
from functools import lru_cache
import json
from pathlib import Path

import stim

from .walk_pair import cx
from .walk_pair_parts import noisy, part
from .walk_surgery_distance import _graph, _shortest


def _sectors(circuit):
    """Classify each comparison by the measured axes, including the port probes."""
    reports, axes = [], []
    for op in circuit:
        if op.name == "MPP":
            for group in op.target_groups():
                if all(t.is_x_target for t in group):
                    reports.append("X")
                elif all(t.is_z_target for t in group):
                    reports.append("Z")
                else:
                    raise ValueError("mixed Pauli probe")
        elif op.name in ("M", "MX"):
            reports.extend(["Z" if op.name == "M" else "X"] * op.num_measurements)
        elif op.name == "DETECTOR":
            bases = {reports[t.value] for t in op.targets_copy()}
            if len(bases) != 1:
                raise ValueError("mixed or empty detector")
            axes.append(bases.pop())
        elif op.num_measurements:
            raise ValueError("unknown measurement basis")
    if len(axes) != circuit.num_detectors or len(reports) != circuit.num_measurements:
        raise ValueError("comparison layout mismatch")
    return axes


def _project(circuit, axes, masks, times):
    edges = {b: {} for b in masks}
    arity = {b: Counter() for b in masks}
    invisible = {b: 0 for b in masks}
    empty = count = span = 0
    dem = circuit.detector_error_model(decompose_errors=False)
    for op in dem.flattened():
        if op.type in ("detector", "logical_observable"):
            continue
        if op.type != "error":
            raise ValueError("unexpected detector model instruction")
        count += 1
        hits = {"X": [], "Z": []}
        label = 0
        for t in op.targets_copy():
            if t.is_relative_detector_id():
                hits[axes[t.val]].append(t.val)
            elif t.is_logical_observable_id():
                label ^= 1 << t.val
            else:
                raise ValueError("decomposed mechanism")
        if label & ~(masks["X"] | masks["Z"]):
            raise ValueError("sign outside projection")
        endpoints = hits["X"] + hits["Z"]
        if endpoints:
            ts = [times[u] for u in endpoints]
            span = max(span, max(ts) - min(ts))
        else:
            empty += 1
        for b, mask in masks.items():
            group = hits[b]
            arity[b][len(group)] += 1
            if not group:
                invisible[b] |= label & mask
            elif len(group) <= 2:
                key = (group[0], group[1] if len(group) == 2 else -1, label & mask)
                edges[b][key] = key
    return edges, arity, invisible, count, empty, span


def _cycle(graph, roots, bit):
    # Include all possible interior odd cycles as well as ground-to-ground paths.
    mask, path = _shortest(graph, 1 << bit, roots)
    odd = set()
    check = 0
    for u, v, m in path:
        odd.symmetric_difference_update([u, v])
        check ^= m
    if odd or mask != check or not check >> bit & 1:
        raise ValueError("invalid projected cycle")
    return dict(bit=bit, lower_bound=len(path), projected_cycle=path)


@lru_cache(maxsize=4)
def _template(name):
    c = noisy(7, name, 0.001)
    axes = _sectors(c)
    # The X frame flips a logical Z measurement and vice versa.
    masks = {"PORT": {"Z": 1, "X": 2}, "WAIT_OUT": {"Z": 1, "X": 32}}.get(name, {"Z": 31, "X": 992})
    if c.num_observables != (masks["Z"] | masks["X"]).bit_length():
        raise ValueError("unexpected sign layout")
    times = [t for t, x, y in part(7, name).pos]
    return axes, masks, _project(c, axes, masks, times)


def _join(first, second):
    """Identify one full comparison at the cut. Both graphs contribute
    incidence at the shared vertices. The cut introduces no new ground.
    """
    left, right = part(7, first), part(7, second)
    a, _, (ea, ha, ia, na, za, sa) = _template(first)
    b, masks, (eb, hb, ib, nb, zb, sb) = _template(second)
    k = len(right.inputs)
    shared = {q: i for i, q in enumerate(left.outputs, len(a) - len(left.outputs))}
    if len(shared) != k or set(shared) != set(right.inputs):
        raise ValueError("unmatched check centers")
    ids = [shared[q] for q in right.inputs] + list(range(len(a), len(a) + len(b) - k))
    if any(a[ids[i]] != b[i] for i in range(k)):
        raise ValueError("check sector changed")

    def carry(m):
        if second == "CX":
            return cx(m)
        if first == "WAIT_OUT":
            return (m & 1) | ((m >> 4) & 2)
        return m

    edges = {axis: {} for axis in masks}
    for axis in masks:
        graph = edges[axis]
        for u, v, m in ea[axis]:
            key = (u, v, carry(m))
            graph[key] = key
        for u, v, m in eb[axis]:
            key = (ids[u], ids[v] if v != -1 else -1, m)
            graph[key] = key
    counts = {axis: ha[axis] + hb[axis] for axis in masks}
    # These flags are ORs over mechanisms, so transport each separately
    # to avoid cancellations between distinct invisible faults.
    hidden = ib.copy()
    for axis, flags in ia.items():
        for i in range(flags.bit_length()):
            hidden[axis] |= carry(flags & (1 << i))
    return a + b[k:], masks, (edges, counts, hidden, na + nb, za + zb, max(sa, sb)), k


def audit(name, second=None):
    if second:
        axes, masks, projection, shared = _join(name, second)
        name += "->" + second
    else:
        axes, masks, projection = _template(name)
        shared = 0
    edges, arity, invisible, count, empty, span = projection
    result = dict(
        template=name,
        shared_checks=shared,
        max_time_span=span,
        physical_signatures=count,
        empty_signatures=empty,
        projections=[],
    )
    for b, mask in masks.items():
        proj = dict(
            detector_basis=b,
            detectors=axes.count(b),
            endpoint_counts=dict(sorted(arity[b].items())),
            invisible_mask=invisible[b],
            signs=[],
        )
        graph, roots = _graph(edges[b])
        for bit in range(mask.bit_length()):
            if not mask >> bit & 1:
                continue
            if max(arity[b]) > 2 or invisible[b] >> bit & 1:
                proj["signs"].append(dict(bit=bit, lower_bound=None, reason="invalid projection"))
            else:
                proj["signs"].append(_cycle(graph, roots, bit))
        result["projections"].append(proj)
    return result


if __name__ == "__main__":
    out = dict(
        d=7,
        stim=stim.__version__,
        p=0.001,
        ground=-1,
        cycle_columns=["u", "v", "projected_mask"],
        templates=[audit(name) for name in ("WAIT", "PORT", "CX")],
        joins=[
            audit(a, b)
            for a, b in (("WAIT", "WAIT"), ("WAIT", "CX"), ("CX", "WAIT"), ("WAIT_OUT", "PORT"))
        ],
    )
    path = Path(__file__).resolve().parents[1] / "docs" / "walk-pair-distance.json"
    path.write_text(json.dumps(out, indent=2) + "\n")
    for row in out["templates"] + out["joins"]:
        print(
            row["template"],
            row["physical_signatures"],
            [s["lower_bound"] for p in row["projections"] for s in p["signs"]],
        )
