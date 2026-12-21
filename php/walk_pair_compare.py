"""Matched two-ring requests, allowing CHECK, retries and S to diverge."""

import argparse
import json
from pathlib import Path

import stim

from .walk_pair import Run
from .walk_pair_trials import compact, summarize
from .walk_teleport_noise import levels


def status(row):
    if row["exhausted"]:
        return "exhausted"
    if row["pending"]:
        return "pending"
    return "wrong" if row["fidelity"] < 1 - 1e-9 else "ideal"


def measure(d, policy, start, count, rates):
    result = dict(d=d, policy=policy, limit=3, stim=stim.__version__, rates=[])
    for p in rates:
        rows = []
        for seed in range(start, start + count):
            job = Run(d, p, seed, policy=policy, fast=True)
            row = compact(job.execute(limit=3))
            rows.append(row)
            print(d, p, policy, seed, row["laps"], status(row), flush=True)
        summary = summarize(rows, levels(d))
        summary["forwarded"] = sum(r.get("forwarded", 0) for r in rows)
        summary["replacements"] = sum(r.get("replacements", 0) for r in rows)
        print(summary, flush=True)
        result["rates"].append(dict(p=p, summary=summary, rows=rows))
    return result


def main():
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("-d", type=int, choices=[3, 5, 7], default=7)
    a.add_argument("policy")
    a.add_argument("--start", type=int, default=1000)
    a.add_argument("--jobs", type=int, default=128)
    a.add_argument("--rates", type=float, nargs="+", default=[3e-5, 1e-4])
    a.add_argument("-o", type=Path)
    args = a.parse_args()
    out = args.o or Path(f"docs/walk-pair-{args.policy}-{args.d}.json")
    result = measure(args.d, args.policy, args.start, args.jobs, args.rates)
    out.write_text(json.dumps(result, allow_nan=False, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    main()
