"""Compare local, always-matching and backpressured factory executions.

    python -m php.walk_wide --case paced --p .0001
    python -m php.walk_wide --all --resume

Cases run in separate batches. The pressure controller chooses every WAIT
and the source phase. Any command timing shared by multiple trajectories
must be independent of the values of S and EXIT, which are decoded in-loop.
"""

import argparse
import json
from pathlib import Path

from .walk_noisy import Machine, attempt
from .walk_offers import LocalMachine, LocalWalkingMachine
from .walk_pressure import examples, requests, schedule

OUT = Path("build/wide")


def cases():
    for p in (".0001", ".001"):
        for d in (3, 5, 7):
            for prefix, name in (("o", "plain"), ("x", "refined")):
                yield f"{prefix}{d}-{p}-1-r3t8", name, d, float(p)
        for tag, case in (
            ("drain", "drain"),
            ("head", "head"),
            ("pace", "paced"),
            ("one", "late-matching"),
            ("greedy", "greedy"),
            ("burst", "burst"),
        ):
            yield f"{tag}5-{p}", case, 5, float(p)
        yield f"x5-{p}-1-r2t8", "short", 5, float(p)
    yield "n7-.001-1-r3t8", "near", 7, 0.001


def dispatch(case, d, p, shots, seed=420):
    if case in ("paced", "head", "burst", "short", "greedy", "late-matching") and d != 5:
        raise ValueError("this comparison is at d = 5")
    service = None
    if case in ("late-matching", "paced", "head", "drain"):
        service = 65
    if case == "burst":
        service = examples(d)["burst"]
    program = requests(d, service) if service else None
    receiver = schedule(d, service)["receiver_rounds"] if case in ("late-matching", "drain") else d
    if case == "late-matching":
        machine = Machine(d, p, p / 10, seed, raw=True, receiver_rounds=receiver)
    else:
        cls = LocalWalkingMachine if case == "head" else LocalMachine
        machine = cls(
            d,
            p,
            p / 10,
            seed,
            raw=True,
            near=case == "near",
            receiver_rounds=receiver,
            radius=2 if case == "short" else 3,
            steps=0 if case == "greedy" else 8,
            refine=0 if case == "plain" else 2,
        )
    r = attempt(machine, shots, seed, 0.001, capture=True, requests=program)
    if service:
        branch = [int(x["need_s"]) for x in r["first"]["trace"] if x["template"] == "T"]
        timeline = schedule(d, service, branches=branch + [int(r["first"]["accepted"])])
        if [x["template"] for x in timeline["trace"]] != [
            x["template"] for x in r["first"]["trace"] if x["template"] != "PARK"
        ]:
            raise ValueError("timing controller disagrees with actual commands")
        r["service"] = service
        r["pressure"] = {k: v for k, v in timeline.items() if k != "trace"}
    return r


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--case", default="paced", choices=sorted({v[1] for v in cases()}))
    p.add_argument("-d", type=int, default=5, choices=[3, 5, 7])
    p.add_argument("--p", type=float, default=0.0001, choices=[0.0001, 0.001])
    p.add_argument("--resume", action="store_true")
    p.add_argument("--all", action="store_true")
    a = p.parse_args()
    OUT.mkdir(exist_ok=True, parents=True)
    found = False
    for key, case, d, rate in cases():
        if not a.all and (a.case, a.d, a.p) != (case, d, rate):
            continue
        found = True
        path = OUT / (key + ".json")
        if a.resume and path.exists():
            continue
        r = dispatch(case, d, rate, 500 if d == 7 else 1000)
        path.write_text(json.dumps(r, indent=2) + "\n")
        print(key, {k: v for k, v in r.items() if k != "first"}, flush=True)

    if not found:
        p.error("not a scheduled comparison case at that distance and rate")


if __name__ == "__main__":
    main()
