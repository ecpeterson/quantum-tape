"""Optional direct Stim audit of the three-lap handoff, run as python -m php.walk_pair_audit.

Serialize the independent PORT and CX circuits on separate scratch qubits.
Wire their six live outputs straight into FIX. Compare the joint detector
error model to the composition of the three separately probed pieces.
This checks a fixed branch at a time, starting on the accepted F0 port.
"""

import json
from collections import defaultdict
from pathlib import Path

import stim

from .walk_address_noise import Job
from .walk_circuit import data_sites
from .walk_pair import cx
from .walk_pair_graph import Tape
from .walk_pair_parts import part


def _sign(i, mask, install):
    """Return five X, five Z and one ZZ sign in the joint output convention."""
    if i == 2:
        return mask
    if i == 0:
        # The arriving T's X changes ZZ. Its Z propagates to Z0 Z4.
        return (mask & 1) << 10 ^ (mask >> 1) * ((1 << 5) | (1 << 9))
    x4 = mask >> 4 & 1
    return cx(mask ^ ((install & x4) << 9)) ^ (x4 << 10)


def _signatures(circuit):
    for op in circuit.detector_error_model():
        if op.type == "error":
            terms = op.targets_copy()
            hits = tuple(sorted(t.val for t in terms if t.is_relative_detector_id()))
            mask = sum(1 << t.val for t in terms if t.is_logical_observable_id())
            yield hits, mask, op.args_copy()[0]


def _wires(d, port, gate, tail):
    """Identify only the six live patches by physical data coordinates."""
    pitch, width = 2 * (d + 1), 7 * (d + 1)
    coords = Job(d, [("CX", 0, 4)]).code.tile.circuit.get_final_qubit_coordinates()
    computer = {tuple(q): k + port.num_qubits for k, q in coords.items()}
    base = port.num_qubits + gate.num_qubits
    future = [base + k for k in range(tail.num_qubits)]
    for slot in range(6):
        for x, y in data_sites(d, offset=slot * pitch):
            k = y * width + x // 2
            future[k] = computer[x, y] if slot < 5 else k + 2 * pitch * width
    return range(port.num_qubits), range(port.num_qubits, base), future


def _remap(t, wires):
    if t.is_combiner or t.is_measurement_record_target:
        return t
    q = wires[t.value]
    if t.is_qubit_target:
        return q
    return (stim.target_x if t.is_x_target else stim.target_y if t.is_y_target else stim.target_z)(
        q
    )


def _stitch(d, pieces, circuits, tape, install):
    joint = stim.Circuit()
    rows = defaultdict(set)
    probes = {}
    for i, (c, wires) in enumerate(zip(circuits, _wires(d, *circuits), strict=True)):
        head = len(pieces[i].inputs)
        end = c.num_measurements - len(pieces[i].outputs)
        base = joint.num_measurements - (head if i == 2 else 0)
        n = cursor = 0
        for step in c:
            name, args = step.name, step.gate_args_copy()
            if name == "DETECTOR":
                row = rows[tape.address(i, n)]
                for t in step.targets_copy():
                    k = cursor + t.value
                    if k >= head if i == 2 else k < end:
                        row.symmetric_difference_update([base + k])
                n += 1
                continue
            targets = [_remap(t, wires) for t in step.targets_copy()]
            if name == "MPP" and (cursor == 0) == (i == 2):
                # Verify the check operators themselves before deleting both probes.
                for k, group in enumerate(step.target_groups()):
                    v = tape.address(i, n + k)
                    check = frozenset(_remap(t, wires) for t in group)
                    if i != 2:
                        probes[v] = check
                    elif probes.pop(v) != check:
                        raise ValueError("shared check support mismatch")
            elif name == "OBSERVABLE_INCLUDE":
                if targets[0].is_measurement_record_target or (cursor == head) != (i == 2):
                    mask = _sign(i, 1 << int(args[0]), install)
                    for bit in range(11):
                        if mask >> bit & 1:
                            joint.append(name, targets, bit)
            else:
                joint.append(name, targets, args)
            cursor += step.num_measurements
    if probes:
        raise ValueError("unmatched outputs")
    ids = {v: k for k, v in enumerate(sorted(rows))}
    total = joint.num_measurements
    for v in ids:
        joint.append("DETECTOR", [stim.target_rec(k - total) for k in sorted(rows[v])])
    return joint, ids


def audit(install):
    d = 3
    pieces = [part(d, name) for name in ("PORT", "CX", f"FIX{install}")]
    circuits = [stim.Circuit(p.text) for p in pieces]
    tape = Tape(d)
    for i, piece in enumerate(pieces):
        tape.add(piece, pieces[0].rows if i == 2 else 0, ((), 0), compute=i != 0)
    joint, ids = _stitch(d, pieces, circuits, tape, install)
    split = {}
    for i, c in enumerate(circuits):
        for hits, mask, p in _signatures(c):
            key = tuple(sorted(ids[tape.address(i, v)] for v in hits)), _sign(i, mask, install)
            # Independent identical signatures add by XOR.
            split[key] = p + (1 - 2 * p) * split.get(key, 0)
    direct = {(hits, mask): p for hits, mask, p in _signatures(joint)}
    if direct.keys() != split.keys():
        raise ValueError("different signed fault supports")
    error = max(abs(direct[k] - split[k]) for k in direct)
    if error > 1e-12 or joint.num_observables != 11:
        raise ValueError("different signed fault probabilities or channel width")
    return dict(
        install=install,
        detectors=len(ids),
        signs=joint.num_observables,
        shared_checks=len(pieces[2].inputs),
        signatures=len(direct),
        max_probability_error=error,
    )


if __name__ == "__main__":
    summary = dict(stim=stim.__version__, d=3, p=0.001, branches=[audit(j) for j in (0, 1)])
    path = Path(__file__).resolve().parents[1] / "docs" / "walk-pair-audit.json"
    path.write_text(json.dumps(summary, indent=2) + "\n")
    print(summary)
