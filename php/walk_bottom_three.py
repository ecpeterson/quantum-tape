"""Enumerate simultaneous d=7 data triples and find a circuit realization.

This diagnostic uses only the initial layer of X errors. A circuit witness
selects three distinct gate indices from the independent physical audit.
"""

import json
from itertools import combinations
from pathlib import Path

import numpy as np

from .walk_bottom_circuit import locations as physical_locations
from .walk_bottom_pairs import locations
from .walk_lake_path import physical
from .walk_stream_fast import decode


def run():
    grid, truth = locations(7)
    i, j, k = np.array(list(combinations(range(49), 3))).T
    phi = grid[i] ^ grid[j] ^ grid[k]
    obs = truth[i] ^ truth[j] ^ truth[k]
    scores = {}
    for rule in ("lake", "rotated", "reports", "spacetime"):
        pred, flag = decode(phi, bottom=rule, threads=2)
        wrong = (pred != obs) & ~flag
        scores[rule] = dict(
            wrong=int(wrong.sum()), residual=int(flag.sum()), failed=int((wrong | flag).sum())
        )
    graph = physical(7, 0.001, "rotated").graph
    scores["matching"] = dict(
        failed=int((graph.decode_batch(phi.reshape(len(obs), -1))[:, 0] != obs).sum())
    )

    index = int(np.flatnonzero(wrong)[0])
    ids = [int(a[index]) for a in (i, j, k)]
    example = dict(
        doubled_data_sites=[[2 * (a // 7) + 1, 2 * (a % 7) + 1] for a in ids],
        hits=[[int(x + 1), int(y)] for x, y in np.argwhere(phi[index, 0])],
        actual=int(obs[index]),
        predicted=int(pred[index]),
    )
    for stage in ("idle", "static_idle"):
        exp = physical(7, 0.001, stage)
        signatures, gates = physical_locations(exp.circuit)
        selected = []
        for a in ids:
            sig = signatures.index((tuple(np.flatnonzero(grid[a])), truth[a]))
            selected.append(
                next(
                    g
                    for g, (_, options) in enumerate(gates)
                    if sig in options and g not in selected
                )
            )
        example[stage] = dict(
            location_indices=selected, matching=int(exp.graph.decode(phi[index].ravel())[0])
        )
    return dict(d=7, round=0, triples=len(obs), scores=scores, example=example)


if __name__ == "__main__":
    Path("docs/walk-bottom-three.json").write_text(json.dumps(run(), indent=2) + "\n")
