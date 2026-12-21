"""Compare rules derived from the open-box condition on the NARROW lap.

Run with python -m php.walk_lake_contract_trials. The projected test
families are those of walk_lake_guard_trials. Only the scorer sees the
fault assignments or output masks.
"""

import json
from itertools import pairwise

import stim

from .walk_lake_distance import sample
from .walk_lake_guard_trials import (
    boundary_triples,
    chains,
    cross_16,
    relays_416,
    relays_526,
)
from .walk_lake_overlap import compile_schedule, contraction_schedule, guarded_schedule
from .walk_lake_overlap_trials import measure
from .walk_lake_real import certify
from .walk_lake_spaced import circuit
from .walk_lake_triples import identify, score


def families(g, geo):
    yield "boundary", boundary_triples(g, geo)
    yield "cross_16", cross_16(g, geo)
    yield "columns", chains(g, geo, transverse=False)
    if geo.d >= 11:
        yield "rows", chains(g, geo, transverse=True)
    if geo.d >= 9:
        yield "memory_416", relays_416(g, geo, memory=True)
        yield "parallel_416", relays_416(g, geo, memory=False)
    yield "memory_526", relays_526(g, geo)


def center(g, geo, physical):
    """Delete the middle edge of a length-five path in early memory."""
    loc = {geo.site[v]: v for v in range(geo.cuts[10], geo.cuts[11])}
    u = geo.d // 2 - 2
    path = [loc[2, 0, x, geo.d // 4] for x in range(u, u + 6)]
    edges = [identify(g, e) for i, e in enumerate(pairwise(path)) if i != 2]
    if None in edges or not all(certify(physical, [edges])):
        raise ValueError("missing physical witness")
    return edges


def experiment(g, geom, physical, sampler=sample):
    d = geom.d
    models = {
        "guarded": guarded_schedule(geom),
        "pure": contraction_schedule(geom, mode="pure"),
        "deadline": contraction_schedule(geom),
    }
    clocks = {**models, "slower": guarded_schedule(geom, period=6)}
    edges = center(g, geom, physical)
    result = {"distance": d, "center": {"edges": edges}, "families": {}}
    for key, s in clocks.items():
        stats, failures = score(s, [(0, edges)])
        result["center"][key] = {**stats, "failed_phases": [p for _, p, _ in failures]}
    for name, generator in families(g, geom):
        rows = list(generator)
        result["families"][name] = {k: score(s, rows)[0] for k, s in models.items()}
    result["noise"] = []
    for p, seed in ((0.0001, 918743), (0.001, 918743)):
        shots = sampler(d, p, seed)
        run = {
            "p": p,
            "seed": seed,
            "phase": 0,
            "detections": sum(len(h) for h, _ in shots),
        }
        for name, s in clocks.items():
            run[name] = measure(s, shots)[0]
        result["noise"].append(run)
    return result


def run(d):
    g, s = compile_schedule(d)
    return experiment(g, s.geom, circuit(d))


if __name__ == "__main__":
    print(
        json.dumps(
            {"stim": stim.__version__, "cases": [run(d) for d in (7, 9, 11, 13)]},
            indent=2,
        )
    )
