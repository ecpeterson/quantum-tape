"""NARROW controls for retained departures on the timed upper slice.

The physical circuits and all geometry clocks are held fixed. The larger
timer sequences used to study the asymptotics are separate memory tests.
"""

import json

import stim

from .walk_lake_contract_trials import center
from .walk_lake_distance import sample
from .walk_lake_overlap import compile_schedule, guarded_schedule
from .walk_lake_overlap_trials import measure
from .walk_lake_spaced import circuit
from .walk_lake_triples import score


def experiment(g, geom, physical, sampler=sample):
    models = {
        "original": guarded_schedule(geom),
        "retained": guarded_schedule(geom, retain_departures=True),
        "period3": guarded_schedule(geom, period=3, retain_departures=True),
    }
    edges = center(g, geom, physical)
    result = {"distance": geom.d, "center": {}, "noise": []}
    for name, s in models.items():
        counts, fails = score(s, [(0, edges)])
        result["center"][name] = {**counts, "failed_phases": [p for _, p, _ in fails]}
    for p in (0.0001, 0.001):
        seed = 371149
        rows = sampler(geom.d, p, seed)
        trial = {
            "p": p,
            "seed": seed,
            "phase": 0,
            "shots": len(rows),
            "detections": sum(len(h) for h, _ in rows),
        }
        masks = {}
        for name, s in models.items():
            counts, wrong, reject, pending = measure(s, rows)
            bad = wrong | reject | pending
            masks[name] = bad
            trial[name] = {
                **counts,
                "new_failures": (bad & ~masks["original"]).bit_count(),
                "recoveries": (masks["original"] & ~bad).bit_count(),
            }
        result["noise"].append(trial)
    return result


def run(d):
    g, schedule = compile_schedule(d)
    return experiment(g, schedule.geom, circuit(d))


if __name__ == "__main__":
    print(
        json.dumps(
            {"stim": stim.__version__, "cases": [run(d) for d in (7, 9, 11, 13)]},
            indent=2,
        )
    )
