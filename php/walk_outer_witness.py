"""Force the six-fault outer-box challenge on the distance-11 NARROW lap.

    python -m php.walk_outer_witness > docs/walk-outer-witness.json

IDs are local to lap 2. The page slots identify the original decoder test.
Stim receives only the detector sets and the required zero packet masks.
"""
import json

import stim

from .walk_filter_witness import _force
from .walk_incidence import _location_key
from .walk_stream_inputs import _circuit


CHALLENGE = (
    (44389, 1, (43593, 43610, 44368, 44389)),
    (48685, 0, (47821, 47822, 47842, 48685)),
    (44390, 15, (44370, 44390)),
    (45253, 22, (45231, 45253)),
    (48726, 11, (47863, 47864, 48705, 48726)),
    (47844, 10, (46936, 47799, 47844)),
)


def _paulis(location):
    tick, name, targets = _location_key(location)
    errors = {}
    for pauli in location.flipped_pauli_product:
        t = pauli.gate_target
        errors[t.value] = "X" if t.is_x_target else "Y" if t.is_y_target else "Z"
    return tick, name, targets, "".join(errors.get(q, "I") for q in targets)


def _explanations(circuit, challenge=CHALLENGE):
    query = stim.DetectorErrorModel()
    for _, _, hits in challenge:
        query.append("error", 0.001, [stim.target_relative_detector_id(u) for u in hits])
    return circuit.explain_detector_error_model_errors(dem_filter=query)


def _verify(circuit, explanations, challenge=CHALLENGE):
    possible = {}
    for explanation in explanations:
        terms = [term.dem_target for term in explanation.dem_error_terms]
        if not all(t.is_relative_detector_id() for t in terms):
            raise ValueError("expected zero logical mask")
        hits = tuple(sorted(t.val for t in terms))
        possible[hits] = sorted(_paulis(loc) for loc in explanation.circuit_error_locations
                                if loc.instruction_targets.gate == "DEPOLARIZE2")
    claimed = set()
    faults = []
    expected = set()
    records = []
    for anchor, index, hits in challenge:
        fault = next(f for f in possible[hits] if claimed.isdisjoint(f[2]))
        tick, gate, wires, error = fault
        claimed.update(wires)
        faults.append(fault)
        if _force(circuit, [fault]) != (hits, 0):
            raise ValueError("individual injection mismatch")
        expected.symmetric_difference_update(hits)
        records.append(dict(anchor=anchor, index=index, tick=tick, gate=gate,
                            wires=wires, error=error, hits=hits, mask=0))
    actual, mask = _force(circuit, sorted(faults))
    if actual != tuple(sorted(expected)) or mask:
        raise ValueError("joint injection mismatch")
    return dict(distance=11, lap=2, template="NARROW", stim=stim.__version__,
                faults=records, joint_hits=actual, joint_mask=mask)


def witness():
    circuit = _circuit(11, "NARROW", 0.001)
    return _verify(circuit, _explanations(circuit))


if __name__ == "__main__":
    print(json.dumps(witness(), indent=2))
