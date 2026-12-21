"""Audit autonomous replays and reschedule their measured service intervals.

The sweep changes only buffer admission and response deadlines. It cannot
predict a new quantum acquisition if an experiment actually pauses its clock.
"""
import argparse
from bisect import bisect_right
import json
from math import ceil
from pathlib import Path

from .walk_early_rtl import SITE, STEMS, save
from .walk_signed_rtl import BUILD


def schedule(rows, ratio, depth=8, *, eager=True, verify=False):
    """Count from comparison zero. A response is usable one edge after completion."""
    waits = dict(queue=0, early=0, commit=0)
    starts, releases = [], {}
    free = peak = 0
    for i, r in enumerate(rows):
        lap, step = divmod(i, 112)
        now = (112+i)*16*ratio + sum(waits.values())
        if r["op"] == 22 and step == 93:
            waits["early"] += max(0, releases.pop(lap) - now)
        if step == 49 and lap:
            waits["commit"] += max(0, releases.pop(-lap) - now)
        arrival = ((112+i)*16+13)*ratio + sum(waits.values())
        if i >= depth:
            delay = max(0, starts[i-depth] - arrival)
            waits["queue"] += delay
            arrival += delay
        start = max(free, arrival)
        starts.append(start)
        peak = max(peak, i + 1 - bisect_right(starts, arrival))
        free = start + r["end_fast"] - r["start_fast"] + 1
        if verify and (arrival, start, free-1) != (r["arrival_fast"], r["start_fast"], r["end_fast"]):
            raise ValueError(f"service trace mismatch at {i}")
        if r["retire"]:
            releases[-lap] = free
        if r["op"] == 22 and (r["early"] if eager else step == 92):
            releases[lap] = free
    waits["commit"] += max(0, releases.pop(-35) - (36*112+49)*16*ratio - sum(waits.values()))
    if releases or peak > depth:
        raise ValueError("unsatisfied bridge obligation")
    return dict(ratio=ratio, depth=depth, peak=peak, **waits, extra=sum(waits.values()))


def first_unstalled(rows, depth, eager):
    # Increasing separation of arrivals and deadlines preserves feasibility
    # in an unstalled recording with fixed service times.
    lo, hi = 0, 1
    while schedule(rows, hi, depth, eager=eager)["extra"]:
        hi *= 2
    while hi-lo > 1:
        mid = (lo+hi)//2
        if schedule(rows, mid, depth, eager=eager)["extra"]:
            lo = mid
        else:
            hi = mid
    return hi


def audit(stem, folder):
    data = json.loads((folder / "results.json").read_text())
    timing = data["timing"]
    rows = json.loads((folder / "timing.json").read_text())
    for name in ("trace.json", "frames.json"):
        if (SITE / stem / name).read_bytes() != (folder / name).read_bytes():
            raise ValueError(f"disagreement with site replay in {name}")
    vectors = (BUILD / f"{stem}.txt").read_text().splitlines()
    cycles = (BUILD / f"{stem}.txt.cycles").read_text().splitlines()
    service, charts, pairs = [], [], []
    for i, (r, vector, elapsed) in enumerate(zip(rows, vectors, cycles, strict=True)):
        fields = vector.split()
        j, op, step, ticks, count, signal, candidates = map(int, elapsed.split())
        if ((i, r["op"], r["row"], r["partial"], r["retire"], r["correction"],
             r["end_fast"] - r["start_fast"] + 1, r["early"]) !=
            (j, op, step, int(fields[4], 16), int(fields[6]), int(fields[7], 16),
             ticks, signal if data["eager"] else int(fields[5]))):
            raise ValueError(f"standalone vs feedback at decoder row {i}")
        service.append(ticks)
        charts.append(count)
        pairs.append(candidates)
    measured = schedule(rows, data["ratio"], data["depth"], eager=data["eager"], verify=True)
    if (measured["peak"] != timing["peak_fifo"] or
            any(measured[k] != timing[k+"_wait_fast"] for k in ("queue", "early", "commit"))):
        raise ValueError("pressure counters disagree")
    service.sort()
    return dict(job=data, measured=measured, decisions=[r["row"] for r in rows if r["early"]],
                service_p50_p95_p99_max=[service[ceil(p*len(service))-1] for p in (.5,.95,.99,1)],
                max_pairs=max(pairs), active_chart_rows=sum(c>0 for c in charts),
                coverage=json.loads((BUILD / f"{stem}.coverage.json").read_text())), rows


def report(other):
    jobs = {}
    for stem in STEMS:
        job, rows = audit(stem, BUILD / stem)
        if not job["job"]["eager"]:
            raise ValueError("use standard eager replays for the primary recording")
        job["other_measured"] = [audit(stem, path / stem)[0]["measured"] for path in other]
        job["depth8_model"] = [schedule(rows, k) for k in (4, 8, 12, 14, 15, 16, 17, 18, 20)]
        job["first_unstalled_ratio"] = {
            "depth8": first_unstalled(rows, 8, True),
            "depth16": first_unstalled(rows, 16, True),
            "depth8_wait92": first_unstalled(rows, 8, False),
        }
        job["wait92_model"] = schedule(rows, 8, eager=False)
        stress = stem+"-extra"
        if (BUILD / (stress+".coverage.json")).exists():
            job["fixed_schedule_stress"] = json.loads((BUILD / (stress+".coverage.json")).read_text())
        jobs[stem] = job
        print(stem, job["measured"], job["first_unstalled_ratio"])
    return jobs


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--also", type=Path, action="append", default=[])
    options = parser.parse_args()
    save(BUILD / "pressure.json", report(options.also))
