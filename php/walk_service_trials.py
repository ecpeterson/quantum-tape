"""Use the validated native cycle counts to study whole-job pressure tails."""

import argparse
import json
from pathlib import Path

import numpy as np


def stats(x):
    return dict(
        mean=float(np.mean(x)),
        **{
            k: int(v)
            for k, v in zip(
                ("min", "median", "p95", "p99", "max"),
                np.quantile(x, [0, 0.5, 0.95, 0.99, 1], method="higher"),
                strict=True,
            )
        },
    )


def limits(ticks, d, capacities):
    """Vectorized exact per-shot search over integer fast-clock budgets."""
    shots, n = ticks.shape
    w = 14 * (d + 1)
    cum = np.cumsum(ticks, axis=1, dtype=np.int64)
    before = np.pad(cum[:, :-1], ((0, 0), (1, 0)))
    index = np.arange(n)[None, :]
    packet = np.arange(w, n - d + 1, w)
    result = []
    for cap in capacities:
        lo = np.zeros(shots, dtype=np.int64)
        hi = ticks.max(axis=1).astype(np.int64)
        while (hi - lo > 1).any():
            b = (lo + hi) // 2
            arrivals = b[:, None] * index
            end = np.maximum.accumulate(arrivals - before, axis=1) + cum
            late = (end[:, packet + d - 1] > (packet + w // 2 - 8) * b[:, None]).any(axis=1)
            if cap is not None:
                late |= (end[:, : -cap - 1] > arrivals[:, cap + 1 :]).any(axis=1)
            lo = np.where(late, b, lo)
            hi = np.where(late, hi, b)
        result.append(
            dict(
                capacity=cap,
                minimum_budget=stats(hi),
                jobs_needing_holds={
                    b: int((hi > b).sum())
                    for b in (25, 50, 100, 150, 200, 225, 250, 275, 300, 350, 400, 500, 600)
                },
            )
        )
    return result


def stretch(ticks, d, cap, budget):
    """Simulate the actual hold line on each tape, one column per job."""
    shots, n = ticks.shape
    w = 14 * (d + 1)
    span = max(cap + 2, w)
    end = np.zeros((span, shots), np.int64)
    held = np.zeros(shots, np.int64)
    packet = np.zeros(shots, np.int64)
    for i in range(n - d + w // 2 - 7):
        due = i >= w and i % w == w // 2 - 8
        edge = (i + held) * budget
        need = end[(i - cap - 1) % span] if cap < i < n else 0
        if due:
            ready = end[((i // w) * w + d - 1) % span]
            packet += (ready > edge) & (ready >= need)
            need = np.maximum(need, ready)
        pause = (np.maximum(0, need - edge) + budget - 1) // budget
        held += pause
        if i < n:
            end[i % span] = np.maximum(end[(i - 1) % span], edge + pause * budget) + ticks[:, i]
    return dict(
        capacity=cap,
        budget=budget,
        jobs_needing_holds=int((held > 0).sum()),
        jobs_packet_limited=int((packet > 0).sum()),
        extra_rounds=stats(held),
    )


def summarize(path):
    with np.load(path) as z:
        r = json.loads(str(z["report"]))
        service = z["service"]
    d = r["d"]
    widths = service[:, :, 1].max(axis=1)
    # An oversized closure would abort in the 64-entry implementation.
    # Its unbounded trace cannot be interpreted as an RTL completion.
    ticks = service[widths <= 64, :, 0].copy()
    threshold = limits(ticks, d, [8, 32, 64, None])
    budgets = [(8, 250), (32, 250), (64, 250), (64, 200), (64, 300)]
    if r["p"] < 0.001:
        budgets.extend([(8, 50), (8, 100), (64, 25)])
    scenarios = [stretch(ticks, d, q, b) for q, b in budgets]
    for cell in scenarios:
        x = next(t for t in threshold if t["capacity"] == cell["capacity"])
        if x["jobs_needing_holds"][cell["budget"]] != cell["jobs_needing_holds"]:
            raise ValueError("deadline and stall accounting disagree")
    return dict(
        experiment=r,
        jobs_over_capacity=int((widths > 64).sum()),
        max_vertices_per_job=stats(widths),
        jobs_in_timing=len(ticks),
        service_mean=float(ticks.mean()),
        max_row_cycles_per_job=stats(ticks.max(axis=1)),
        thresholds=threshold,
        scenarios=scenarios,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trials", nargs="+", type=Path)
    args = parser.parse_args()
    print(
        json.dumps(
            dict(
                scope="Cycle model on adaptive circuit-level jobs, excluding any closure overflow from timing. Holds freeze the recorded quantum trajectory.",
                trials=[summarize(p) for p in args.trials],
            ),
            indent=2,
        )
    )
