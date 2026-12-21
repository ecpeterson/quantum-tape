"""Replay a batch on the existing continuous hierarchy using the seven-window route.

python -m php.walk_route_noise > docs/walk-route-noise.json
python -m php.walk_route_noise --overlap > docs/walk-overlap-noise.json
python -m php.walk_route_noise --early-y > docs/walk-early-y-noise.json
The first trajectory is replayed from raw physical reports in each batch.
"""

import argparse
import json

from .walk_atlas_align import aligned_atlas, check_join
from .walk_blind import replay, verify
from .walk_hierarchy_factory import FactoryHierarchy
from .walk_noisy import attempt
from .walk_program import early_y_program, sequence, split_action


def run(d=7, shots=96, seed=41071, p=0.0001, idle=0.00001, raw_p=0.001, *,
        overlap=False, early_y=False):
    if d not in (5, 7):
        raise ValueError("the hierarchical factory with a Y source supports d=5 or d=7")
    macro = "NARROW"
    if early_y and d != 7:
        raise ValueError("early Y timing is for d=7")
    overlap = overlap or early_y
    requests = tuple(early_y_program() if early_y else sequence(macro=macro, overlap=overlap))
    engine = FactoryHierarchy(d, p, idle, seed, raw=True, record=True)
    report = attempt(engine, shots, seed, raw_p=raw_p, requests=requests, capture=True)
    if report["events"] != engine.stats["hits"] or engine.live:
        raise ValueError("incomplete decoder stream")
    # Compile the atlas explicitly even when a low-noise draw never needs it.
    route, inject = (macro, False, ""), ("T", early_y, "")
    source = inject if early_y else ("WAIT", True, "T")
    atlas = aligned_atlas(d, route)
    joins = [check_join(d, ("INIT", False, ""), route)]
    for op in ("S", "DUMP"):
        if overlap:
            shared = (op + "+" + macro, False, "")
            joins.append(check_join(d, source, shared))
            joins.append(check_join(d, shared, inject))
            if early_y:
                joins.append(check_join(d, source, (op, False, "")))
        else:
            joins.append(check_join(d, (op, False, ""), route))
    joins.append(check_join(d, route, inject))
    if any(
        part.get("bad_after") or part.get("controller_on_disjoint", {}).get("disjoint")
        for pair in joins
        for part in (pair["data"], pair.get("dock", {}))
    ):
        raise ValueError("inconsistent atlas handoff")
    # Blind verification compares the captured raw and decoded packet, branch,
    # frame, syndrome and event count on every lap before the scoring probe.
    words = verify(report, requests=requests)
    first = report.pop("first")
    packed = [{"packed": row["packed"]} for row in first.pop("trace")]
    stripped = dict(report, first=dict(trace=packed))
    if replay(stripped, requests=requests) != words:
        raise ValueError("blind replay needs more than packed measurements")
    routes = [split_action(word["template"]) for word in words]
    shared_count = sum(bool(dock and movement) for dock, movement in routes)
    expected = 35 if early_y else 50 if overlap else 64
    if len(words) != expected or shared_count != (14 if overlap else 0):
        raise ValueError("incorrect number of shared laps")
    if sum(movement == macro for dock, movement in routes) != 15:
        raise ValueError("incorrect macro count")
    moved = [
        row
        for row in engine.log
        if row["kind"] == "transfer" and split_action(row["op"])[1] == macro
    ]
    report.update(
        macro=macro,
        slack=1,
        atlas_vertices=len(atlas.entries),
        atlas_handoffs=joins,
        first_shot=dict(**first, verified_laps=len(words), final_word=words[-1]),
        hierarchy_log=dict(
            inputs=sum(row["kind"] == "input" for row in engine.log),
            transfers=sum(row["kind"] == "transfer" for row in engine.log),
            route_transfers=len(moved),
            route_retagged=sum(x["old"] != x["new"] for x in moved),
            example=moved[0] if moved else None,
            parents=sum(row["kind"] == "parent" for row in engine.log),
        ),
    )
    if overlap:
        report.update(overlap=True, shared_laps=shared_count)
    if early_y:
        from .walk_hierarchy_factory import T_CAPTURE

        offsets = [w["dispatch"] % 112 for w in words if split_action(w["template"])[0]]
        if offsets != [T_CAPTURE + 2] * 15:
            raise ValueError("wrong dispatch time")
        report.update(early_y=True, slack=None, check_wait=1, t_wait=0,
                      capture=T_CAPTURE, dispatch=offsets[0], early_checks=len(offsets) * shots)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--overlap", action="store_true", help="share recovery and routing laps")
    parser.add_argument("--early-y", action="store_true", help="share recovery and launch Y in T")
    options = parser.parse_args()
    print(
        json.dumps(
            [
                run(**vars(options)),
                run(p=0.001, idle=0.0001, seed=41271, **vars(options)),
            ],
            indent=2,
        )
    )
