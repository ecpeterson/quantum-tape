"""Check the clock and packet records against a fixed service log."""

import json
from pathlib import Path

from .walk_reconsider_pressure import analyze

LAPS = 124


def _service_log(directory, summary, ticks, width):
    """Add stage counts and the measured hold pulses when the bench saved them."""
    source = directory / "service.json"
    if not source.exists():
        return None
    work = []
    for expected, row in zip(ticks, json.loads(source.read_text()), strict=True):
        total, active, gather, pairs, swaps, groups, exact = row
        finish = total - gather - pairs - swaps - groups
        if total != expected or finish < 0 or exact > groups:
            raise ValueError("service log disagrees with stage counts")
        work.append([active, exact, gather, pairs, swaps, groups, finish])
    measured = summary["measured"]
    pauses = [(edge - width, n) for edge, n in json.loads((directory / "holds.json").read_text())]
    if (
        len(pauses) != measured["paused_edges"]
        or sum(n for _, n in pauses) != measured["extra_rounds"]
    ):
        raise ValueError("inconsistent hold counts")
    return dict(work=work, pauses=pauses, budget=measured["budget"], capacity=measured["capacity"])


def packet(directory):
    """Check row alignment against the controller and trim the per-lap data."""
    directory = Path(directory)
    summary, trace, ticks = (
        json.loads((directory / f"{name}.json").read_text())
        for name in ("results", "trace", "ticks")
    )
    d = summary["d"]
    width = 7 * (2 * d + 2)
    if (
        len(trace) != LAPS
        or summary.get("laps", LAPS) != LAPS
        or summary.get("slack", 1) != 1
        or summary.get("din", "1") != "1"
    ):
        raise ValueError("expected a one-wait resident 124-lap job")
    if len(ticks) != width * LAPS + d or not all(type(t) is int and t > 0 for t in ticks):
        raise ValueError("expected a positive service count per row and a d-row tail")
    for key, value in (
        ("ticks_total", sum(ticks)),
        ("ticks_peak", max(ticks)),
        ("decoder_rows", len(ticks)),
    ):
        if summary.get(key, value) != value:
            raise ValueError(f"inconsistent service log for {key}")
    events = 0
    ops, hits = [], []
    for i, row in enumerate(trace):
        if (
            row["lap"] != i + 1
            or row["commit"] != (i + 2) * width + width // 2 - 7
            or row["dispatch"] != i * width + width // 2 - 6
            or row["events"] < events
        ):
            raise ValueError(f"misaligned lap {i + 1}")
        ops.append(row["template"])
        hits.append(row["events"] - events)
        events = row["events"]
    accepted = ops[-1] == "ACCEPT"
    reply = summary["reply"]
    if ops[-1] not in ("ACCEPT", "REJECT") or reply != (
        f"1{int(accepted)}{trace[-1]['x']}{trace[-1]['z']}"
    ):
        raise ValueError("bad EXIT reply")
    tail_hits = summary["events"] - events
    if tail_hits < 0 or (not accepted and tail_hits):
        raise ValueError("inconsistent receiver count")
    hits.append(tail_hits)
    ops.append("PARK" if accepted else "FLUSH")
    metrics = analyze(ticks, d, budgets=[250], capacities=[0, 1, 2, 4, 8, 16, 32, 48, 64])
    del metrics["runs"], metrics["scope"]
    return dict(
        name=directory.name,
        d=d,
        seed=summary["seed"],
        p=summary["p"],
        decoder=summary["decoder"],
        reply=reply,
        ticks=ticks,
        ops=ops,
        hits=hits,
        metrics=metrics,
        rtl=_service_log(directory, summary, ticks, width),
    )
