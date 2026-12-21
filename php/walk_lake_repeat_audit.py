"""Compare complete signed fault distributions against the physical lab circuit."""

import json
from collections import Counter

from .walk_lake_repeat import compile_walk
from .walk_lake_spaced import _experiment, windows
from .walk_program import SLOTS


def _distribution(c, positions):
    # Retain multiplicities at co-located readout and syndrome addresses.
    # Round the coefficients only to remove arithmetic-order roundoff.
    out = Counter()
    for op in c.detector_error_model(flatten_loops=True):
        if op.type != "error":
            continue
        hits = []
        mask = 0
        for target in op.targets_copy():
            if target.is_relative_detector_id():
                hits.append(positions[target.val])
            elif target.is_logical_observable_id():
                mask ^= 1 << target.val
            else:
                raise ValueError("unexpected decomposed error")
        out[tuple(sorted(hits)), mask, round(op.args_copy()[0], 14)] += 1
    return out


def audit(d=3):
    args = (d, 8, 24, 8)
    p, idle = 0.001, 0.0001
    control, ports, rows = _experiment(*args, p, idle)
    run = compile_walk(d, windows(*args), p=p, idle=idle)
    width = SLOTS * (2 * d + 2)
    positions = []
    for t, row in enumerate(rows):
        for x, y in row:
            k = t + ((x - t) & 1)
            positions.append((t, (x - k) % width // 2, (y - k % 2) // 2))
    positions.extend((len(rows), x // 2, y // 2) for x, y in ports)
    if (
        control.num_ticks != run.circuit.num_ticks
        or control.num_measurements != run.circuit.num_measurements
    ):
        raise AssertionError("different physical duration or measurements")
    translated = [run.position(i) for i in range(run.circuit.num_detectors)]
    if Counter(translated) != Counter(positions):
        raise AssertionError("different detector addresses")
    ref = _distribution(control, positions)
    actual = _distribution(run.circuit, translated)
    if actual != ref:
        raise AssertionError(
            (
                "signed distributions differ",
                (ref - actual).most_common(1),
                (actual - ref).most_common(1),
            )
        )
    return {
        "d": d,
        "rounds": len(rows),
        "measurements": control.num_measurements,
        "detectors": len(positions),
        "intact_terms": sum(ref.values()),
        "output_signs": control.num_observables,
        "differences": 0,
    }


if __name__ == "__main__":
    print(json.dumps([audit(d) for d in (3, 5)], indent=2))
