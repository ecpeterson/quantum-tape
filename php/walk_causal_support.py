"""Physical support of adaptive meter signs in the 35-lap factory.

    python -m php.walk_causal_support > docs/walk-causal-support.json

Comparisons are zero based. Stim TICKs start each of six gate layers.
Raw measurement taps, intact fault locations and incident detectors are
different sets. None of these is a bound on an arbitrary decoder's latency.
"""
import json

import stim

from .walk_faults import _effects, slab
from .walk_lap import compile_lap
from .walk_meter_rtl import _key, _wiring
from .walk_program import early_y_program
from .walk_syndrome import _plan


P, IDLE = .001, .0001
DECISIONS = {"T+Y": (10,), "CHECK": (10, 11, 12, 13)}


def span(values):
    return [min(values), max(values)]


def inspect_lap(d, template):
    """Check the projected sign rows, retaining the full physical circuit."""
    bits = DECISIONS[template]
    key = _key(template)
    plan = _plan(d, *key)
    code = compile_lap(d, *key)
    packet = [terms for _, terms in _wiring(d, template)]
    flows = {}
    for bit, before, _, after in _effects(key[0], code.signs, key[1]):
        counts = {i: len(row[bit]) for i, row in enumerate(packet) if row[bit]}
        flows[str(bit)] = {
            "inputs": [f"{b}{j}" for b, j in before],
            "outputs": [f"{b}{j}" for b, j in after],
            "taps": sum(counts.values()),
            "raw_rows": span(counts),
        }
        if bit in bits and after:
            raise ValueError("decision has a surviving output representative")

    c = slab(d, key, P, IDLE)
    width = len(packet)
    # _plan emits the input comparisons first in row 0. The slab's
    # extra output comparisons will be sewn to the next lap's row 0.
    rows = [i for i, group in enumerate(plan.rounds) for _ in group.labels]
    rows.extend([width] * len(plan.outgoing))
    assert len(rows) == c.num_detectors and c.num_ticks == 6 * width
    selected = stim.DetectorErrorModel()
    detectors = []
    for line in c.detector_error_model(decompose_errors=False):
        if line.type != "error":
            continue
        targets = line.targets_copy()
        if any(t.is_logical_observable_id() and t.val in bits for t in targets):
            selected.append(line)  # Includes signatures with no detectors.
            detectors.extend(rows[t.val] for t in targets if t.is_relative_detector_id())

    # A signature may have many physically different realizations. Check
    # each one, including distinct Pauli choices at the same gate.
    errors = c.explain_detector_error_model_errors(dem_filter=selected)
    assert len(errors) == len(selected) and all(e.circuit_error_locations for e in errors)
    ticks = [loc.tick_offset for e in errors for loc in e.circuit_error_locations]
    fault_rows = span([(tick - 1) // 6 for tick in ticks])
    if fault_rows[1] > max(flows[str(bit)]["raw_rows"][1] for bit in bits):
        raise ValueError("a later physical fault affects the projected parity")
    return {
        "d": d, "template": template, "width": width, "flows": flows,
        "decision_bits": list(bits), "signatures": len(selected),
        "physical_alternatives": len(ticks), "ticks": span(ticks),
        "fault_rows": fault_rows, "incident_detector_rows": span(detectors),
    }


def audit():
    laps = list(early_y_program())
    scans = [inspect_lap(d, template) for d in (3, 5, 7) for template in DECISIONS]
    resident = {s["template"]: s for s in scans if s["d"] == 7}
    # Capture edges in rtl/walk_early_control.sv. Give the decoder
    # comparisons up to and including the one before capture.
    timing = {}
    for name, s in resident.items():
        which = [i for i, lap in enumerate(laps, 1) if lap.name == _key(name)[0]]
        capture = 93 if name == "T+Y" else s["width"] + 49
        timing[name] = {
            "laps": which,
            "capture": capture,
            "available_through": capture - 1,
            "future_from_fault": capture - 1 - s["fault_rows"][1],
            "future_from_detector": capture - 1 - s["incident_detector_rows"][1],
        }
    return {
        "p": P, "idle": IDLE, "scans": scans, "resident_d7": timing,
        "resident_laps": len(laps),
    }


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2))
