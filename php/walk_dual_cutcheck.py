"""Distinguish frame conventions from observable failures in the double tape.

    python -m php.walk_dual_cutcheck > docs/walk-dual-cutcheck.json

Pauli tests insert a single deterministic error at the same occupied
site, assigning it first to the departing slab and then to the arriving
one. All gates otherwise run ideally. The score functions are for offline
diagnostics only, as they need access to the physical simulator state.
"""

import json
from collections import Counter

import numpy as np
import stim

from .walk_dual import forward
from .walk_dual_rtl import _keys
from .walk_faults import _wire, slab
from .walk_lap import compile_lap, name
from .walk_logical import LogicalBatch
from .walk_program import sequence, tour
from .walk_syndrome import _plan


def corrected_phase(state):
    """Return phase exponents of the decoded five-wire state modulo global phase.

    Before CHECK all amplitudes have the same magnitude. Apply the difference
    of the two Paulis and the outstanding ideal S if the request is pending.
    Compare after absorbing the neighboring cut labels, since a comparison
    *at* an open cut can still depend on which slab owns an endpoint.
    """
    if state._output is not None:
        raise ValueError("five-wire comparison after destructive readout")
    x = state.x ^ state._true_x
    z = state.z ^ state._true_z
    parity = np.array([k.bit_count() & 1 for k in range(32)], dtype=np.uint8)
    j = np.arange(32, dtype=np.uint8)[None, :]
    phase = np.take_along_axis(state._phase, j ^ x[:, None], axis=1)
    phase += 4 * parity[j & z[:, None]]
    phase += (j >> 4) * (state.need_s[:, None].astype(np.uint8) << 1)
    return (phase - phase[:, :1]) & 7


def _side(d, key, wires, departing):
    """Flip every retained site independently, using three lanes per site."""
    circuit = slab(d, key, 0, 0)
    if departing:
        # Immediately after the last operation, before the outgoing Pauli
        # annotations and auxiliary probe. The Y station can end on H.
        split = 1 + max(
            i
            for i, op in enumerate(circuit)
            if op.name not in ("DETECTOR", "OBSERVABLE_INCLUDE", "MPP")
        )
    else:
        # Immediately after the incoming probe and Pauli annotations.
        split = next(i for i, op in enumerate(circuit) if op.name == "TICK")
    n = len(wires)
    sim = stim.FlipSimulator(
        num_qubits=circuit.num_qubits, batch_size=3 * n, disable_stabilizer_randomization=True
    )
    sim.do(circuit[:split])
    for k, pauli in enumerate("XYZ"):
        mask = np.zeros((circuit.num_qubits, 3 * n), dtype=bool)
        mask[wires, np.arange(n) + k * n] = True
        sim.broadcast_pauli_errors(pauli=pauli, mask=mask)
    sim.do(circuit[split:])
    _, _, _, hits, obs = sim.to_numpy(
        transpose=True, output_detector_flips=True, output_observable_flips=True
    )
    return hits, obs @ (1 << np.arange(obs.shape[1]))


def seam(d, left, right):
    """Require both assignments to agree after Pauli transport and consumption."""
    sites = sorted(compile_lap(d, *left).output)
    wires = [_wire(d, q) for q in sites]
    n = len(_plan(d, *left).outgoing)
    if not n or right is None:
        raise ValueError("expected an occupied physical interface")
    a_hits, a = _side(d, left, wires, True)
    b_hits, b = _side(d, right, wires, False)
    if (
        a_hits[:, :-n].any()
        or b_hits[:, n:].any()
        or not np.array_equal(a_hits[:, -n:], b_hits[:, :n])
    ):
        raise ValueError("moving a fault changed the detector record")
    moved = np.array([forward(int(m), right[0]) for m in a])
    delta = moved ^ b
    free_x = y_cancel = 0
    if left[0] == "INIT":
        # All five states are still X eigenstates after the first CNOT.
        free_x = int(np.count_nonzero(delta & 31))
        delta &= ~31
    if right[0] == "S":
        # An S-parity inversion (bit 10) and Z4 (bit 9) cancel together.
        y_cancel = int(np.count_nonzero(delta == 1536))
        delta ^= (delta >> 10 & 1) * 1536
    if delta.any():
        raise ValueError((left, right, "unexplained packet differences", np.unique(delta)))
    return dict(
        left=name(*left),
        right=name(*right),
        trials=len(a),
        different_raw_masks=int(np.count_nonzero(a ^ b)),
        free_initial_X=free_x,
        cancelled_S_sign=y_cancel,
        unexplained=0,
    )


def controls():
    """Exercise all free X changes before the first injection and one late Z."""
    # Each row is a trajectory. The last is a positive control for output
    # failure with perfect feedforward. No physical or seed faults occur.
    state = LogicalBatch(33, seed=42)
    twists = np.arange(32, dtype=np.uint8)
    visits = 0
    checks = 0
    for req in sequence():
        op = name(req.name, req.source, req.wait_for)
        physical = np.zeros((state.shots, 14), dtype=np.uint8)
        decoded = physical.copy()
        if op == "SWAP3" and visits == 0:
            decoded[:-1, :5] = (twists[:, None] >> np.arange(5)) & 1
        if op == "CHECK":
            decoded[-1, 5] = 1
        state.apply(op, physical, decoded)
        if op in ("T", "FIX"):
            phases = corrected_phase(state)
            if not np.all(phases == phases[0]):
                raise ValueError("free X changed the corrected state")
            checks += 1
        visits += int(op == "T")

    if visits != 15 or state.checks.any() or np.any(state.fidelity[:-1] != 1):
        raise ValueError("initial X changed the result")
    if state.wrong_s[-1] or state.fidelity[-1] != 0:
        raise ValueError("missing late Z failure")
    return dict(
        free_X=dict(
            convention="Insert each X mask on the five plus states at the first SWAP3 output.",
            masks=32,
            wrong_s_histogram=dict(sorted(Counter(state.wrong_s[:-1].tolist()).items())),
            all_fifteen_wrong_mask=np.flatnonzero(state.wrong_s[:-1] == 15).tolist(),
            equal_state_checkpoints=checks,
            accepted=32,
            perfect=32,
        ),
        late_Z=dict(
            convention="Insert one decoded Z on the survivor at CHECK.",
            wrong_s=int(state.wrong_s[-1]),
            checks=int(state.checks[-1]),
            fidelity=float(state.fidelity[-1]),
        ),
    )


def branch_orbits():
    """How much of S versus DUMP could any Pauli frame change absorb?

    At a shared prefix ending at T, work in the input coordinates of
    the parity tour. Model faults and prior adaptive signs change each
    T power by an even integer, hence by a diagonal Clifford. A translation
    of basis indices is an X mask and leaves only another diagonal
    Clifford when commuted past the parity phases. These Cliffords
    commute with the candidate S and permute the Paulis. Therefore the
    overlap spectrum is independent of the whole prior sign history.

    Enumerate |<S psi | X^x Z^z | psi>|^2 using integer arithmetic.
    The bound refers only to this instant, before later postselection.
    """
    j = np.arange(32)
    parity = np.array([k.bit_count() & 1 for k in j])[j[:, None] & j]
    f = np.zeros(32, dtype=int)
    result = []
    for visit, mask in enumerate(tour(), 1):
        # State exponent in eighth roots after the ideal T.
        f += parity[mask]
        g = f + 2 * parity[mask]  # alternative with S
        # [x, z, j] gives the exponent difference at basis vector j.
        phases = f[j[:, None] ^ j][:, None, :] + 4 * parity[None, :, :] - g
        phases = (phases - phases[:, :, :1]) % 8
        if np.any(phases % 2):
            raise ValueError("expected a fourth root after global rephasing")
        real = (phases == 0).sum(axis=2) - (phases == 4).sum(axis=2)
        imag = (phases == 2).sum(axis=2) - (phases == 6).sum(axis=2)
        norm = real**2 + imag**2
        result.append(
            dict(
                visit=visit,
                parity=mask,
                relating_paulis=int((norm == 1024).sum()),
                max_squared_overlap=int(norm.max()) / 1024,
            )
        )
    return result


def report():
    return dict(
        scope="Noiseless seam assignment tests at every retained data site, once per X, Y, Z. The final empty REJECT transition has no retained sites. Counts are design tests, not sampled frequencies.",
        controls=controls(),
        compare="S versus DUMP immediately after each T, maximizing squared overlap over all 1024 five-qubit Pauli masks. A maximum of one means an appropriate frame could absorb S. It does not guarantee the decoder selected it or determine later output fidelity.",
        branch_orbits=branch_orbits(),
        seams={d: [seam(d, left, right) for left, right in _keys() if right] for d in (3, 5, 7)},
    )


if __name__ == "__main__":
    print(json.dumps(report(), indent=2))
