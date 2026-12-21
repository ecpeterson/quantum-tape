"""Reproducible unconditioned batches of two-ring parity-phase requests."""

import argparse
from collections import Counter
import json
from pathlib import Path

import stim

from .walk_pair import Run
from .walk_teleport_noise import levels


def compact(r):
    row = {k: v for k, v in r.items() if k not in ("d", "p", "attempts")}
    row["checks"] = [a["probability"] for a in r["attempts"]]
    row["syndromes"] = [a["syndrome"] for a in r["attempts"]]
    return row


def summarize(rows, scales):
    received = [r for r in rows if not r["exhausted"]]
    scored = [r for r in received if not r["pending"]]
    n = sum(len(r["checks"]) for r in rows)
    return dict(
        requests=len(rows),
        attempts=n,
        rejections=n - len(received),
        laps=dict(sorted(Counter(r["laps"] for r in rows).items())),
        exhausted=len(rows) - len(received),
        pending=len(received) - len(scored),
        scored=len(scored),
        imperfect=sum(r["fidelity"] < 1 - 1e-9 for r in scored),
        infidelity=sum(max(0, 1 - r["fidelity"]) for r in scored) / len(scored) if scored else None,
        imperfect_resource=sum(r["resource_fidelity"] < 1 - 1e-9 for r in scored),
        discrepancies={
            stage: sum(bool(r[stage]) for r in scored) for stage in ("data", "port", "consumer")
        },
        hits=sum(r["hit_count"] for r in received),
        physical_groups=sum(r["filtered"] for r in received),
        hierarchy={
            s: sum(r["stages"][i] for r in received if i < len(r["stages"]))
            for i, s in enumerate(scales)
        },
        changed_selector=sum(r["raw"] != r["decision"] for r in received),
        differs_from_coin=sum(r["decision"] != r["truth"] for r in received),
    )


def batch(d, p, start, count, limit):
    rows = []
    for seed in range(start, start + count):
        row = compact(Run(d, p, seed).execute(limit=limit))
        rows.append(row)
        print(d, p, seed, row["laps"], row.get("fidelity"), flush=True)
    summary = summarize(rows, levels(d))
    print(d, p, summary, flush=True)
    return dict(p=p, summary=summary, rows=rows)


def main():
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("-d", type=int, choices=[3, 5, 7], required=True)
    a.add_argument("--jobs", type=int, default=128)
    a.add_argument("--start", type=int, default=1000)
    a.add_argument("--limit", type=int, default=3)
    a.add_argument("--rates", type=float, nargs="+", default=[3e-5, 1e-4])
    a.add_argument("-o", type=Path)
    args = a.parse_args()
    out = args.o or Path(f"docs/walk-pair-{args.d}.json")
    result = dict(d=args.d, limit=args.limit, stim=stim.__version__, rates=[])
    for p in args.rates:
        result["rates"].append(batch(args.d, p, args.start, args.jobs, args.limit))
        out.write_text(json.dumps(result, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
