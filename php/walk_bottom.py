"""Paired memory experiments with a replacement for only the first layer.

    python -m php.walk_bottom path
    python -m php.walk_bottom wait
    python -m php.walk_bottom scale

Use the exact sampler calls from the Lake reproduction, including batch size.
The full WAIT comparison uses reversed X rows for every rule, including the
reference. Separate independent repeat runs have different seeds.
"""

import argparse
import json
from pathlib import Path

import numpy as np
import pymatching

from .walk_faults import slab
from .walk_lake import interval
from .walk_lake_path import physical
from .walk_lake_wait import SUBSETS, reindex
from .walk_memory_ca import KEY
from .walk_stream_fast import decode

ROOT = Path("docs")
RULES = ("lake", "axes", "rotated", "reports", "spacetime")
CACHE = Path("build/bottom")


def contrast(baseline, after):
    repaired = int((baseline & ~after).sum())
    introduced = int((after & ~baseline).sum())
    diff = (repaired - introduced) / len(after)
    # Paired difference of proportions. Only discordant records contribute.
    se = (((repaired + introduced) / len(after) - diff**2) / (len(after) - 1)) ** 0.5
    return dict(repaired=repaired, introduced=introduced, gain=diff, se=se)


def score(records, cols):
    stats = {}
    for rule, (mismatch, flag) in records.items():
        pending = flag[:, cols].any(1)
        wrong = mismatch[:, cols].any(1) & ~pending
        failures = pending | wrong
        if rule == "lake":
            base = failures
        f = int(failures.sum())
        stats[rule] = dict(
            wrong=int(wrong.sum()),
            residual=int(pending.sum()),
            failed=f,
            rate=f / len(flag),
            ci=interval(f, len(flag)),
            paired=contrast(base, failures),
        )
    return stats


def check(actual, reference):
    for k in ("wrong", "residual", "failed"):
        if actual["lake"][k] != reference[k]:
            raise AssertionError(("baseline changed", k, actual, reference))
    if actual["matching"]["failed"] != reference["matching"]:
        raise AssertionError("matching count changed")


def memory(r, threads, *, rules=RULES, repeat=False):
    d, p, stage, shots, seed = (r[k] for k in ("d", "p", "stage", "shots", "seed"))
    if repeat:
        seed += 100000000
    exp = physical(d, p, stage)
    sample = exp.sampler(seed)
    gait = "static" if stage.startswith("static") else "walk"
    records = {k: np.zeros((2, shots, 1), bool) for k in (*rules, "matching")}
    for i in range(0, shots, 1024):
        n = min(1024, shots - i)
        phi, truth = sample(n)
        for rule in rules:
            guess, flag = decode(phi, threads=threads, bottom=rule, gait=gait)
            records[rule][:, i : i + n, 0] = [guess != truth, flag]
        records["matching"][0, i : i + n, 0] = (
            exp.graph.decode_batch(phi.reshape(n, -1))[:, 0] != truth
        )
    stats = score(records, [0])
    if not repeat and "matching" in r:
        check(stats, r)
    return dict(
        d=d,
        p=p,
        stage=stage,
        shots=shots,
        rounds=r["rounds"],
        seed=seed,
        repeat=repeat,
        stats=stats,
    )


def wait(r, threads, repeat, *, rules=RULES):
    d, p, shots, seed = (r[k] for k in ("d", "p", "shots", "seed"))
    if repeat:
        seed += 100000000
    c = slab(d, KEY, p, p / 10)
    graph = pymatching.Matching.from_detector_error_model(
        c.detector_error_model(decompose_errors=True)
    )
    order = reindex(d, graph)
    sample = c.compile_detector_sampler(seed=seed)
    rounds = 14 * (d + 1)
    records = {k: np.zeros((2, shots, 10), bool) for k in (*rules, "matching")}
    for start in range(0, shots, 512):
        end = min(start + 512, shots)
        blocks = [
            sample.sample(min(128, end - i), separate_observables=True)
            for i in range(start, end, 128)
        ]
        events, obs = map(np.concatenate, zip(*blocks))
        records["matching"][0, start:end] = graph.decode_batch(events) != obs
        phi = events[:, order].reshape(end - start, 10, rounds + 1, d - 1, (d + 1) // 2)
        for offset, gait in [(0, "walk"), (5, "cross")]:
            s = slice(offset, offset + 5)
            data = phi[:, s]
            if offset:
                data = data[..., ::-1]
            data = np.ascontiguousarray(data.reshape(-1, *phi.shape[2:]))
            for rule in rules:
                pred, flag = decode(data, threads=threads, bottom=rule, gait=gait)
                records[rule][:, start:end, s] = [
                    pred.reshape(-1, 5) != obs[:, s],
                    flag.reshape(-1, 5),
                ]
    stats = {name: score(records, cols) for name, cols in SUBSETS.items()}
    if not repeat and "reverse_y" in r:
        for k, v in stats.items():
            check(v, r["reverse_y"]["x"][k])
    return dict(d=d, p=p, shots=shots, rounds=rounds, seed=seed, repeat=repeat, stats=stats)


def jobs(task):
    if task == "extend":
        for d in (9, 13):
            yield dict(d=d, p=0.001, seed=88119 + d, shots=10000), False
        for p in (0.0035, 0.004, 0.005):
            for d in (7, 13, 19, 25, 31):
                yield (
                    dict(
                        d=d,
                        p=p,
                        stage="idle",
                        rounds=d,
                        shots=10000,
                        seed=20775134 + d * 100000 + round(p * 1e6),
                    ),
                    False,
                )
        return
    data = json.loads((ROOT / f"walk-lake-{task}.json").read_text())
    for repeat in (False, True):
        for r in data:
            d, p = r["d"], r["p"]
            if task == "wait":
                if not repeat or d == 7:
                    yield r, repeat
                continue
            stage = r["stage"]
            if task == "scale":
                if repeat:
                    continue
                if stage == "rotated" and p not in (0.006, 0.008, 0.010):
                    continue
            else:
                if d not in (7, 13) or p == 0.0001:
                    continue
                if stage in ("square", "narrow", "walking", "equal_density"):
                    continue
                if d != 7 and stage not in ("rotated", "static_idle", "idle"):
                    continue
                if repeat and (d != 7 or stage not in ("rotated", "idle", "lap") or p > 0.003):
                    continue
            yield r, repeat


def main():
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("task", choices=("path", "wait", "scale", "extend"))
    a.add_argument("--threads", type=int, default=4)
    a.add_argument("--resume", action="store_true")
    args = a.parse_args()
    task = args.task
    CACHE.mkdir(exist_ok=True, parents=True)
    out = []
    for r, repeat in jobs(task):
        d, p = r["d"], r["p"]
        stage = r.get("stage", "wait")
        file = CACHE / f"{task}-{stage}-{d}-{p}-{int(repeat)}.json"
        if args.resume and file.exists():
            row = json.loads(file.read_text())
        else:
            rules = RULES if task in ("wait", "path") else ("lake", "rotated", "spacetime")
            if stage == "wait":
                row = wait(r, args.threads, repeat, rules=rules)
            else:
                row = memory(r, args.threads, rules=rules, repeat=repeat)
            file.write_text(json.dumps(row, indent=2) + "\n")
        out.append(row)
        stats = row["stats"]["all"] if stage == "wait" else row["stats"]
        print(
            d, p, stage, r["shots"], int(repeat), *(v["failed"] for v in stats.values()), flush=True
        )
    (ROOT / f"walk-bottom-{task}.json").write_text(json.dumps(out, indent=2) + "\n")


if __name__ == "__main__":
    main()
