"""Exhaust the two phenomenological d=7 memories through physical weight two.

    python -m php.walk_lake_pairs > docs/walk-lake-pairs.json

All data sites can fail on t=0..7, including the final comparison. Reports
can fail on t=0..6. Parallel edges at a rotated boundary are distinct data
sites. Only the explicitly labeled boundary control removes duplicates.
"""

import json
import math
from collections import Counter

import numpy as np

from .walk_ca import SeamCA
from .walk_lake_path import grid_graph, physical
from .walk_slices import depth
from .walk_stream_fast import decode

D, H, P, K = 7, 4, 0.003, 5
CLEANOUT = (1 << K) - 2 + 30 * D


def locations(rotated):
    """Yield kind, detector hits (time, one-based x, row), right-cut flip."""
    for t in range(D + 1):
        for u in range(D):
            for v in range(D if rotated else H):
                hits = []
                # On the rotated patch the data site is (2*(D-1-u)+1, 2*v+1).
                # Check column x contains j = D-x mod 2. Just one of v,v+1 fits.
                for x in (u, u + 1):
                    if 0 < x < D:
                        y = (v + (D - x - v) % 2) // 2 if rotated else v
                        hits.append((t, x, y))
                if len(hits) == 1:
                    kind = "boundary"
                else:
                    kind = "horizontal" if hits[0][2] == hits[1][2] else "diagonal"
                yield kind, tuple(hits), u == D - 1
        for x in range(1, D):
            if not rotated:
                for y in range(H - 1):
                    yield "vertical", ((t, x, y), (t, x, y + 1)), False
            if t < D:
                for y in range(H):
                    yield "report", ((t, x, y), (t + 1, x, y)), False


def check_graph(events, truth, graph):
    """Check the complete distribution against the experiment's model."""
    multiplicity = Counter((tuple(np.flatnonzero(row)), flip) for row, flip in zip(events, truth))
    for a, b, attrs in graph.edges():
        key = (a,) if b is None else tuple(sorted((a, b)))
        n = multiplicity.pop((key, 0 in attrs["fault_ids"]))
        if not math.isclose(attrs["error_probability"], (1 - (1 - 2 * P) ** n) / 2):
            raise ValueError(f"wrong multiplicity for {key}")
    if multiplicity:
        raise ValueError(f"extra edges: {multiplicity}")


def audit(rotated, control=None):
    """Label fault kinds in the original embedding even when remapping rows."""
    faults = list(locations(rotated))
    if control == "single_boundary_edges":
        faults = list(dict.fromkeys(faults))
    n = len(faults)
    grid = np.zeros((n, D + 1, D - 1, H + (control == "ceil")), bool)
    truth = np.zeros(n, bool)
    for k, (_, hits, flip) in enumerate(faults):
        for t, x, y in hits:
            if control == "reflect_y":
                y = H - 1 - y
            if control == "ceil":  # ceil(j/2) in place of floor(j/2), one extra CA row
                y += (D - x) % 2
            grid[k, t, x - 1, y] = True
        truth[k] = flip

    graph = None
    if control is None:
        graph = physical(D, P, "rotated").graph if rotated else grid_graph(D, H, P)
        check_graph(grid, truth, graph)

    def score(events, answers):
        predicted, residual = decode(events, K=K, cleanout=CLEANOUT)
        wrong = (predicted != answers) & ~residual
        counts = dict(
            total=len(events),
            wrong=int(wrong.sum()),
            residual=int(residual.sum()),
            failed=int((wrong | residual).sum()),
        )
        if graph is not None:
            mw = graph.decode_batch(events.reshape(len(events), -1))[:, 0]
            counts["matching"] = int((mw != answers).sum())
        return counts, wrong, residual

    singles, _, _ = score(grid, truth)
    i, j = np.triu_indices(n, k=1)
    pairs, wrong, residual = score(grid[i] ^ grid[j], truth[i] ^ truth[j])
    for name, mask in (("wrong", wrong), ("residual", residual)):
        pairs[name + "_by_kind"] = Counter(
            "+".join(sorted((faults[i[z]][0], faults[j[z]][0]))) for z in np.flatnonzero(mask)
        )
    # Exact probability of failure AND exactly two faults, not a finite-p prediction.
    pairs["unconditional_mass"] = pairs["failed"] * P**2 * (1 - P) ** (n - 2)
    return dict(locations=Counter(f[0] for f in faults), singles=singles, pairs=pairs)


def witness():
    """Replay one pair from the rotated model on the inspectable Python CA."""
    sites = [(9, 3), (5, 7)]
    faults = list(locations(True))
    pair = [faults[(D - 1 - x // 2) * D + y // 2] for x, y in sites]
    cells = [(x, y) for _, hits, _ in pair for _, x, y in hits]
    truth = pair[0][2] ^ pair[1][2]
    duration = D + 1 + CLEANOUT
    ca = SeamCA(D, duration, depth(K, numerical=True))
    trace = []
    for t in range(duration):
        ca.push({q: 1 for q in cells} if not t else {})
        charges = [[k, x, y] for k, layer in enumerate(ca.snapshot()) for x, y in layer[0]]
        if not trace or charges != trace[-1]["layer_x_y"] or ca.sign != trace[-1]["cut"]:
            trace.append(dict(t=t, layer_x_y=charges, cut=ca.sign))
        if not charges:
            break
    grid = np.zeros((1, D + 1, D - 1, H), bool)
    for x, y in cells:
        grid[0, 0, x - 1, y] ^= True
    pred, flag = decode(grid, K=K, cleanout=CLEANOUT)
    if flag[0] or charges or pred[0] != ca.sign or ca.sign == truth:
        raise ValueError("expected both CA implementations to finish with a wrong answer")
    return dict(t=0, doubled_data_sites=sites, detector_xy=cells, truth=int(truth), changes=trace)


def run():
    return dict(
        d=D,
        p=P,
        K=K,
        slices=D + 1,
        cleanout=CLEANOUT,
        kind_coordinates="x = d - i, y = floor(j/2) before control remapping",
        narrow=audit(False),
        rotated=audit(True),
        rotated_controls={
            mode: audit(True, mode) for mode in ("reflect_y", "ceil", "single_boundary_edges")
        },
        witness=witness(),
    )


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
