"""Replay a surgery witness on the same CX gates in two different orders."""

import json
from pathlib import Path

from .walk_head import head_records, parity_head
from .walk_ring import Ring
from .walk_surgery_distance import swap_middle


def _gate(circuit, fault, seam):
    """Follow this control through its round and inject its X for the whole trial."""
    when, gate, (control, target), pauli = fault
    if (gate, pauli) != ("CX", "XI"):
        raise ValueError("this view illustrates three single-control X faults")
    r = when // 6
    coords = circuit.get_final_qubit_coordinates()
    ticks = [i for i, op in enumerate(circuit) if op.name == "TICK"]
    start = ticks[6 * r] + 1
    record = circuit[:start].num_measurements
    tick = 6 * r + 1
    injected = None
    spread = set()
    links, reports = [], []
    for op in circuit[start : ticks[6 * r + 6]]:
        if op.name == "TICK":
            tick += 1
        if op.name == "CX":
            qs = [q.value for q in op.targets_copy()]
            for a, b in zip(qs[::2], qs[1::2]):
                if a in spread:
                    if a != control or b in spread:
                        raise ValueError("additional propagation outside the displayed star")
                    spread.add(b)
                if control in (a, b):
                    links.append(
                        {"layer": tick % 6 - 1, "a": coords[a], "b": coords[b], "copy": a in spread}
                    )
                if (a, b) == (control, target):
                    injected = tick
                    spread.add(control)
        if op.name in ("M", "MX"):
            for q in op.targets_copy():
                if q.value in spread:
                    spread.remove(q.value)
                    reports.append(
                        {
                            "site": coords[q.value],
                            "id": record,
                            "basis": "X" if op.name == "MX" else "Z",
                            "seam": record in seam,
                        }
                    )
                record += 1
    if injected is None:
        raise ValueError("expected the same physical CX in each schedule")
    cut = ticks[injected]
    run = circuit[:cut]
    run.append("X_ERROR", [control], 1)
    run += circuit[cut:]
    hits, signs = run.compile_detector_sampler().sample(1, separate_observables=True)
    return {
        "t": r,
        "control": coords[control],
        "tick": injected,
        "layer": injected % 6 - 1,
        "links": links,
        "reports": reports,
        "data": [coords[q] for q in sorted(spread)],
        "hits": hits[0].nonzero()[0].tolist(),
        "signs": signs[0].astype(int).tolist(),
    }


def replay(root=Path("docs")):
    """Match the same gates across schedules, even when their ticks change."""
    report = json.loads((root / "walk-surgery-distance.json").read_text())
    row = next(run for run in report["runs"] if run["d"] == 5)
    path = row["witnesses"]["exchanged"]["pair_ZZ"]["signs"][0]["faults"]
    args = Ring(5).head_args
    native = parity_head(5, **args)
    exchanged = swap_middle(native, args["before"], 5)
    seam = set(head_records(5, **args)["seam"])
    orders = []
    coords = native.get_detector_coordinates()
    detectors = {}
    for key, circuit in (("native", native), ("exchanged", exchanged)):
        faults = [_gate(circuit, f, seam) for f in path]
        for fault in faults:
            for det in fault["hits"]:
                x, y, t, _ = map(int, coords[det])
                detectors[det] = [(x - t) // 2, (y - t % 2) // 2, t]
        orders.append({"faults": faults, "distance": row[key][report["order"].index("ZZ")]})
    return {"orders": orders, "detectors": detectors, "cuts": row["cuts"]}
