"""Probe how the promotion period affects separated physical error strings."""

import json
from pathlib import Path

import numpy as np

from .walk_bridge import bridge
from .walk_faults import _wire
from .walk_hierarchy import Hierarchy, deadline, run, trace
from .walk_lake_path import physical
from .walk_reconsider_range import _cut, _inject

ROOT = Path(__file__).resolve().parents[1]


def boundary(d):
    """Two X idles at either end of the same top data row, after round 4."""
    e = bridge(d, 5, 0.001, noise="circuit")
    c = e.circuit
    t = 4
    ix = _cut(c, t)
    sites = [(t + 2 * j + 1, 1) for j in (0, 1, d - 2, d - 1)]
    wires = [_wire(d, q) for q in sites]
    last = next(
        g for g in reversed(list(c[:ix])) if g.name not in ("DETECTOR", "OBSERVABLE_INCLUDE")
    )
    assert last.name == "DEPOLARIZE1" and set(wires) <= {v.value for v in last.targets_copy()}
    parts = c[:ix].without_noise(), c[ix:].without_noise()
    events, obs = _inject(parts, wires)
    phi = events.reshape(e.shape)
    assert np.argwhere(phi).tolist() == [[4, 1, 0], [4, d - 3, 0]] and obs[0, 0]
    return phi


def phase_probe(d, timer):
    # Each lane is a separate even launch phase. The two isolated
    # endpoints advance from the filter after exactly two comparisons.
    ca = Hierarchy(d, timer=timer)
    period = 10 * ca.layout[-1].stride
    for t in range(deadline(ca.layout, period - 2) + 1):
        data = {}
        if 2 <= t <= period and t % 2 == 0:
            data = {(2, 0): 1 << (t // 2 - 1), (d - 2, 0): 1 << (t // 2 - 1)}
        busy = ca.advance(data)
    assert not busy
    all_phases = (1 << (period // 2)) - 1
    wrong = ca.cut ^ all_phases
    return dict(
        d=d,
        timer=timer,
        even_phases=period // 2,
        wrong=wrong.bit_count(),
        wrong_at_four=bool(wrong & 4),
        ever=[r.bit_count() for r in ca.reached],
    )


def interior():
    data = json.loads((ROOT / "docs/walk-reconsider-range.json").read_text())
    for r in data["runs"]:
        d = r["d"]
        for a in r["cases"]:
            period = 10 * Hierarchy(d).layout[-1].stride
            phi = np.zeros((period // 2, period, d - 1, (d + 1) // 2), bool)
            for t, x, y in a["positions"]:
                phi[range(period // 2), range(0, period, 2), d - x - 1, y] = True
            for timer in (4, 10):
                for width in (1, 2):
                    pred, busy, reached, _ = run(phi, timer=timer, exit_width=width)
                    assert not busy.any()
                    yield dict(
                        d=d,
                        faults=a["faults"],
                        timer=timer,
                        exit_width=width,
                        wrong=int(pred.sum()),
                        even_phases=period // 2,
                        ever=reached,
                    )


def traces():
    # One synthetic endpoint, no future hits.
    phi = np.zeros((6, 8, 5), bool)
    phi[4, 3, 0] = 1
    yield trace(
        phi,
        0,
        "A single survivor",
        "Follow one synthetic hit at distance 9. The filter holds it for two ticks. Choose Lab frame and step from tick 44 to 45 to see a parent carry its state. The indicated sign assumes a path to the logical left.",
    )
    phi = boundary(17)
    for timer, note in [
        (
            4,
            "Each promotion misses a scheduled push. The far endpoints eventually meet and give the wrong sign.",
        ),
        (
            10,
            "The same four faults now experience an outward push at each timed scale. Each endpoint reaches its own exit.",
        ),
    ]:
        yield trace(
            phi,
            1,
            f"Two edges · timer {timer}",
            "Distance 17. Four X faults on occupied idles leave one endpoint near each edge. "
            + note,
            timer=timer,
        )
    phi = np.zeros((20, 8, 5), bool)
    phi[18, [2, 6], 0] = 1
    yield trace(
        phi,
        0,
        "Four interior faults",
        "Distance 9. The two ends of the earlier four-fault string arrive at tick 18. These endpoints go to level 0 together. They meet before the next promotion.",
    )
    yield trace(
        boundary(9),
        1,
        "A remaining failure",
        "Distance 9. The four faults are split between opposite ends of the data row. These endpoints meet too early and the predicted parity is wrong.",
    )
    sample = physical(9, 0.001, "lap").sampler(78771)
    data, truth = sample(2048)
    for i in (1, 0):
        yield trace(
            data[i],
            truth[i],
            f"Noisy lap · record {i}",
            f"One Z sector, 140 walking rounds and a final perfect comparison. Gate error probability 0.001. Record {i} from the connected RTL replay.",
        )
    for i, note in [
        (46, "All defects clear, but the final sign is wrong."),
        (725, "The last outward push flips the sign to the correct answer."),
    ]:
        z = trace(
            data[i],
            truth[i],
            f"Late decision · record {i}",
            f"The last input is at 140. Compare ticks 203 and 204. {note} Record {i}, seed 78771.",
        )
        assert len(z["frames"]) == 205
        assert (z["frames"][-1]["cut"] == z["truth"]) == (i == 725)
        yield z


def main():
    result = []
    for d in (9, 17, 33, 65, 129, 257, 513):
        for timer in (4, 10):
            row = phase_probe(d, timer)
            if d <= 33:
                phi = boundary(d)
                pred, active, _, _ = run(phi[None], timer=timer)
                assert not active[0] and (not pred[0]) == row["wrong_at_four"]
                row["physical_injection_verified"] = True
            result.append(row)
    record = dict(boundary_pairs=result, interior=list(interior()))
    (ROOT / "docs/walk-hierarchy-phase.json").write_text(json.dumps(record, indent=2) + "\n")
    data = dict(traces=list(traces()))
    print([(r["title"], len(r["frames"]), r["frames"][-1]["cut"]) for r in data["traces"]])


if __name__ == "__main__":
    main()
