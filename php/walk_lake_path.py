"""Change one ingredient at a time between Figure 16 and an actual WAIT.

    python -m php.walk_lake_path --resume

One patch, one CSS sector, same decoder and cleanout policy throughout.
Graphs here are marginals of that one sector. No graph decoder affects
the CA's answers. A failed trial has a remaining defect OR a wrong sign.
"""

import argparse
import json
from pathlib import Path

import numpy as np
import pymatching
import stim

from .walk_bridge import bridge
from .walk_lake import OUT, evaluate, unrotated

STAGES = (
    "square",
    "narrow",
    "rotated",
    "walking",
    "no_final",
    "readout",
    "resets",
    "ancillas",
    "cx",
    "idle",
    "lap",
    "static_cx",
    "static_idle",
    "equal_density",
    "static_lap",
)


def grid_graph(d, h, p):
    """Independent matching control for the full and narrow rectangular lattices."""
    rows = []

    def edge(a, b=None, logical=False):
        other = f" D{b}" if b is not None else ""
        rows.append(f"error({p}) D{a}{other}" + (" L0" if logical else ""))

    width = (d - 1) * h
    for t in range(d + 1):
        for x in range(d - 1):
            for y in range(h):
                a = t * width + x * h + y
                if not x:
                    edge(a)
                if x == d - 2:
                    edge(a, logical=True)
                else:
                    edge(a, a + h)
                if y + 1 < h:
                    edge(a, a + 1)
                if t < d:
                    edge(a, a + width)
    return pymatching.Matching.from_detector_error_model(stim.DetectorErrorModel("\n".join(rows)))


def physical(d, p, stage):
    walking = stage not in ("rotated", "static_cx", "static_idle", "static_lap")
    rounds = 14 * (d + 1) if stage in ("lap", "static_lap") else d
    noise = {
        "rotated": "phenom",
        "walking": "phenom",
        "no_final": "phenom",
        "readout": "readout",
        "resets": "resets",
        "ancillas": "ancillas",
    }.get(stage, "circuit")
    idle = p / 10 if stage in ("idle", "lap", "static_idle", "static_lap") else 0
    return bridge(
        d,
        rounds,
        p,
        walking=walking,
        noise=noise,
        idle=idle,
        final_data=stage in ("rotated", "walking"),
    )


def density(exp):
    """Exact mean firing probability, accounting for XOR cancellation."""
    expectation = np.ones(exp.circuit.num_detectors)
    for op in exp.circuit.detector_error_model():
        if op.type != "error":
            continue
        factor = 1 - 2 * op.args_copy()[0]
        for q in op.targets_copy():
            if q.is_relative_detector_id():
                expectation[q.val] *= factor
    return float((1 - expectation.mean()) / 2)


def equivalent(d, target):
    """Calibrate independent X and check errors to the circuit hit density.

    For each rotated check the same-time degree is its weight (2 or 4).
    One report is incident at each endpoint, two in the interior.
    """
    height = (d + 1) // 2
    weights = np.array(
        [2 if j in (0, d) else 4 for i in range(1, d) for j in range(i % 2, d + 1, 2)]
    )
    degree = np.broadcast_to(weights, (d + 1, (d - 1) * height)).copy()
    degree[-1, :] = 0
    degree += 2
    degree[[0, -1]] -= 1
    lo, hi = 0.0, 0.5
    for _ in range(48):
        mid = (lo + hi) / 2
        if (1 - np.mean((1 - 2 * mid) ** degree)) / 2 < target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def run(d, p, stage, shots, threads):
    seed = 4242 + d * 1000000 + round(p * 1000000) * 20 + STAGES.index(stage)
    tags = dict(d=d, p=p, stage=stage, seed=seed, rounds=d, K=5 if d <= 25 else 6)
    if stage in ("square", "narrow"):
        h = d if stage == "square" else (d + 1) // 2
        sampler = unrotated(d, p, seed, height=h)
        graph = grid_graph(d, h, p)
    else:
        if stage == "equal_density":
            target = density(physical(d, p, "idle"))
            q = equivalent(d, target)
            exp = physical(d, q, "no_final")
            assert abs(density(exp) - target) < 1e-10
            tags.update(q=q, target_density=target)
        else:
            exp = physical(d, p, stage)
        tags["rounds"] = exp.shape[0] - 1
        if stage == "rotated":
            # In the co-moving basis these have identical error models.
            # Reuse the trajectory once instead of redrawing fake differences.
            other = physical(d, p, "walking")
            if exp.circuit.detector_error_model() != other.circuit.detector_error_model():
                raise ValueError("phenomenological models differ")
            tags["same_as_walking"] = True
        sampler = exp.sampler(seed)
        graph = exp.graph
    if graph.num_fault_ids < 1:
        graph.ensure_num_fault_ids(1)
    return dict(**tags, **evaluate(sampler, shots, threads, graph=graph))


def plan():
    for d, p, n in (
        (7, 0.001, 100000),
        (13, 0.001, 50000),
        (5, 0.001, 100000),
        (7, 0.003, 100000),
        (13, 0.003, 30000),
        (7, 0.006, 50000),
        (13, 0.006, 20000),
        (19, 0.001, 20000),
        (7, 0.0001, 100000),
        (5, 0.0001, 100000),
    ):
        for stage in STAGES:
            if stage in ("lap", "static_lap") and (d > 7 or p > 0.003):
                continue
            yield d, p, stage, n


def main():
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("--resume", action="store_true")
    a.add_argument("--threads", type=int, default=3)
    a.add_argument("--save", type=Path, default=Path("docs/walk-lake-path.json"))
    args = a.parse_args()
    OUT.mkdir(exist_ok=True, parents=True)
    rows = []
    for d, p, stage, n in plan():
        file = OUT / f"bridge-{d}-{p}-{stage}-{n}.json"
        if stage == "walking":
            assert rows[-1]["same_as_walking"]
            row = dict(rows[-1], stage=stage)
        elif args.resume and file.exists():
            row = json.loads(file.read_text())
        else:
            row = run(d, p, stage, n, args.threads)
            file.write_text(json.dumps(row, indent=2) + "\n")
        rows.append(row)
        print(
            d,
            p,
            stage,
            n,
            row["wrong"],
            row["residual"],
            row["failed"],
            row["matching"],
            round(row["density"], 6),
            flush=True,
        )
    args.save.write_text(json.dumps(rows, indent=2) + "\n")


if __name__ == "__main__":
    main()
