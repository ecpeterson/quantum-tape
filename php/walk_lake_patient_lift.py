"""Retest sampled small-distance gate errors on larger physical NARROW runs."""

import json
from bisect import bisect_right
from itertools import accumulate
from pathlib import Path

from .walk_lake_patient import Calendar
from .walk_lake_patient_causes import combine, isolate, outcomes, split
from .walk_lake_repeat import compile_walk
from .walk_program import SLOTS


def _stretch(d, source, row, fault):
    # Work in the moving wire frame. Translate the patch itself and
    # keep each gate intact. Preserve the lip touched by the original
    # cluster. For a cluster spanning both lips, move only the distal
    # gate group. A separate circuit replay recomputes all effects.
    short = row["d"]
    delta = d - short
    if short > d or delta % 2:
        raise ValueError("expected a larger odd distance")
    idx = row["hits"][0][1]
    slot = source.life[idx].slot
    sx, sy = slot % SLOTS, slot // SLOTS
    key = (short, row["shot"])
    right = key in ((7, 59), (11, 25)) and (key != (7, 59) or fault["tick"] != 6229)
    lower = key in ((7, 11), (11, 25)) or (key, fault["tick"]) in (
        ((7, 23), 6667),
        ((7, 59), 6229),
        ((9, 30), 634),
    )

    def move(q):
        y, x = divmod(q, SLOTS * (short + 1))
        return (
            (y + 2 * delta * (sy + lower)) * SLOTS * (d + 1) + x + delta * (sx + right)
        )

    return [move(q) for q in fault["qubits"]]


def _locate(before, mid, faults):
    tick = before.num_ticks - 1
    for i, op in enumerate(mid):
        if op.name == "TICK":
            tick += 1
        for f in faults:
            if divmod(tick, 6) != (f["tick"], f["layer"]) or op.name != f["channel"]:
                continue
            wires = [q.value for q in op.targets_copy()]
            if f["qubits"][0] in wires:
                if "instruction" in f:
                    raise ValueError("ambiguous channel")
                f["instruction"] = i
    if not all("instruction" in f for f in faults):
        raise ValueError(("position does not support translated channel", faults))


def retest(d, rows, *, layout=None):
    c = Calendar.scaled(d)
    s = c.schedule()
    plan = c.windows()
    offsets = list(accumulate((w.rounds for w in plan), initial=0))
    run = compile_walk(d, plan, p=0.0001, idle=0.00001, layout=layout)
    result = []
    for row in rows:
        small = Calendar(row["d"])
        ref = list(accumulate((w.rounds for w in small.windows()), initial=0))
        start = row["window_start"]
        k = bisect_right(ref, start) - 1
        shift = offsets[k] - ref[k]
        first, last = start + shift, row["window_stop"] - 1 + shift
        if last >= offsets[k + 1] or shift % 2:
            raise ValueError("translated interval changed walking parity or window")
        parts = split(run.circuit, first, last)
        # Only the slot number is used from the source. Lifetimes have
        # the same numbering for all schedules of this macro.
        translated = [
            {
                "tick": f["tick"] + shift,
                "layer": f["layer"],
                "channel": f["channel"],
                "pauli": f["pauli"],
                "qubits": _stretch(d, s.geom, row, f),
            }
            for f in row["faults"]
        ]
        _locate(*parts[:2], translated)
        faults = isolate(parts, translated, run, s.geom)
        hits, truth = combine(faults)
        if d == row["d"] and (hits != row["hits"] or truth != row["truth"]):
            raise ValueError("failed source replay")
        result.append(
            {
                "source": [row["d"], row["shot"]],
                "d": d,
                "faults": faults,
                "hits": hits,
                "truth": truth,
                "outcomes": outcomes(s, faults),
            }
        )
    return result


def records():
    path = (
        Path(__file__).resolve().parents[1] / "docs" / "walk-lake-patient-causes.json"
    )
    return json.loads(path.read_text())["cases"]


if __name__ == "__main__":
    print(json.dumps([r for d in (13, 15, 17) for r in retest(d, records())], indent=2))
