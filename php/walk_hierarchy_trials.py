"""Paired hierarchy trials on a single Z-check patch of a walking memory."""

import argparse
import json
from pathlib import Path

from .walk_hierarchy import levels, run
from .walk_lake_path import physical


def compare(d, p, shots, stage, seed, timer):
    sample = physical(d, p, stage).sampler(seed)
    shape = levels(d, timer)
    stats = [
        dict(exit_width=e, wrong=0, unfinished=0, ever=[0] * len(shape), pending=[]) for e in (2, 1)
    ]
    rescue = loss = 0
    for start in range(0, shots, 2048):
        phi, obs = sample(min(2048, shots - start))
        for r in stats:
            pred, busy, reached, tail = run(phi, exit_width=r["exit_width"], timer=timer)
            r["ever"] = [a + b for a, b in zip(r["ever"], reached)]
            r["wrong"] += int(((pred != obs) & ~busy).sum())
            r["unfinished"] += int(busy.sum())
            if len(r["pending"]) < len(tail):
                r["pending"].extend([0] * (len(tail) - len(r["pending"])))
            for i, n in enumerate(tail):
                r["pending"][i] += n
            failure = (obs != pred) | busy
            if r["exit_width"] == 2:
                old = failure
            else:
                rescue += int((old & ~failure).sum())
                loss += int((~old & failure).sum())
    for r in stats:
        raw = r.pop("pending")
        r["tail_changes"] = {i: v for i, v in enumerate(raw) if i == 0 or v != raw[i - 1]}
    return dict(
        d=d,
        p=p,
        timer=timer,
        shots=shots,
        seed=seed,
        rounds=phi.shape[1] - 1,
        stage=stage,
        sites=[l.w * l.h for l in shape],
        state_bits=4 * shape[0].w * shape[0].h + sum(l.w * l.h * l.bits for l in shape),
        results=stats,
        rescued=rescue,
        regressed=loss,
    )


def main():
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("--save", type=Path, default=Path("docs/walk-hierarchy-trials.json"))
    a.add_argument("--shots", type=int, default=8192)
    a.add_argument("--timer", type=int, default=10)
    args = a.parse_args()
    results = []
    for stage, p, distances in [
        ("lap", 0.001, (7, 9, 13, 17)),
        ("idle", 0.002, (7, 9, 13, 17, 25, 33)),
        ("lap", 0.0001, (7, 9, 13, 17)),
    ]:
        for d in distances:
            row = compare(d, p, args.shots, stage, 77771 + 1000 * len(results), args.timer)
            print(
                stage,
                p,
                d,
                [(r["wrong"], r["unfinished"], r["ever"]) for r in row["results"]],
                flush=True,
            )
            results.append(row)
            args.save.write_text(json.dumps(results, indent=2) + "\n")


if __name__ == "__main__":
    main()
