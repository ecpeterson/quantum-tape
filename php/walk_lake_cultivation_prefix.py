"""Noisy trajectories of the physical T rotations and checks before escape.

The first fifteen reported bits are the only information available to the
station. Paulis and amplitudes are simulation state for the Clifford escape.
Its three rounds distinguish all 64 Steane syndromes, so we can sample a
sector before those rounds. This reduction relies on that particular escape
and on Pauli noise. It would be wrong for a circuit recombining the sectors.
"""

from dataclasses import dataclass
from functools import lru_cache
from math import sqrt

import numpy as np

from .walk_lake_cultivation_seed import (
    _ERRORS, _PHASE, _compile, _initial, _pauli, _prefix, _step, _weights,
)


@dataclass(frozen=True, slots=True)
class PrefixShot:
    reports: tuple[int, ...]
    paulis: tuple[str, ...]
    amplitudes: tuple[complex, complex]
    faults: int


@lru_cache(maxsize=1)
def _sectors():
    """Rows of E|b_L>, for 64 representatives E and b in {0,1}.

    Each nonzero three-bit syndrome is attained once by a single-site
    flip. Choose X and Z representatives independently. Overlap gives Y
    up to an irrelevant phase common to both columns of that sector.
    """
    code = [0]
    for face in (0b0110011, 0b0101101, 0b1010101):
        code += [word ^ face for word in code]
    logical_x = (1 << 1) | (1 << 4) | (1 << 6)
    positions = [0, *(1 << k for k in range(7))]
    basis = np.zeros((64, 2, 128))
    labels = []
    for x in positions:
        for z in positions:
            block = basis[len(labels)]
            labels.append(tuple("IXZY"[(x >> k & 1) | (z >> k & 1) << 1] for k in range(7)))
            for b in (0, 1):
                for word in code:
                    u = word ^ (logical_x if b else 0)
                    block[b, x ^ u] = (-1 if (z & u).bit_count() % 2 else 1) / sqrt(8)
    rows = basis.reshape(128, 128)
    if not np.allclose(rows @ rows.T, np.eye(128), atol=1e-14, rtol=0):
        raise ValueError("incomplete Steane syndrome decomposition")
    basis.flags.writeable = False
    return tuple(labels), basis


def _draw(weights, rng):
    """Sample an index with nonnegative weights and positive total."""
    cdf = weights.cumsum()
    total = float(cdf[-1])
    if not total > 0:
        raise ValueError("empty trajectory")
    draw = min(rng.random() * total, np.nextafter(total, 0.))
    return int(cdf.searchsorted(draw, side="right"))


def _project(state, rng):
    """Trace unused wires by sampling a computational branch, then a sector."""
    labels, basis = _sectors()
    matrix = state.reshape(-1, 128)
    spectator = _draw((np.abs(matrix) ** 2).sum(axis=1), rng)
    data = matrix[spectator]
    columns = np.einsum("ijk,k->ij", basis, data)
    weights = (np.abs(columns) ** 2).sum(axis=1)
    index = _draw(weights, rng)
    amps = columns[index] / sqrt(weights[index])
    return labels[index], (complex(amps[0]), complex(amps[1]))


def _measure(state, mask, x_basis, rng):
    """Collapse, normalize and vacate a measured wire. Return its physical bit."""
    zero, one = state.reshape(-1, 2, mask).transpose(1, 0, 2)
    if x_basis:
        # Rotate the two amplitude blocks into the X basis.
        zero[:], one[:] = (zero + one) / sqrt(2), (zero - one) / sqrt(2)
    weights = np.array([(np.abs(zero) ** 2).sum(), (np.abs(one) ** 2).sum()])
    bit = _draw(weights, rng)
    if bit:
        zero[:] = one
    one.fill(0)
    zero /= sqrt(weights[bit])
    return bit


def _trajectory(gates, errors, rng, *, strike=False):
    state = _initial()
    reports = []
    for i, gate in enumerate(gates):
        name, q, r = gate
        error = errors.get(i)
        if name in ("MX", "M"):
            bit = _measure(state, q, name == "MX", rng)
            # A bad report changes the classical bit, not which physical
            # outcome collapsed the other wires.
            reports.append(bit ^ int(error is not None))
            continue
        if name != "I":
            _step(state, gate)
        if strike and name == "S_DAG":
            _pauli(state, q, "Z")
            strike = False
        if error is not None:
            _pauli(state, q, error[0])
            if r is not None:
                _pauli(state, r, error[1])
    if strike:
        raise ValueError("missing T injection")
    paulis, amplitudes = _project(state, rng)
    return tuple(reports), paulis, amplitudes


@lru_cache(maxsize=4)
def _clean(gates):
    """Only shortcut a deterministic branch verified on these exact gates."""
    state = _initial()
    for gate in gates:
        if gate[0] != "I":
            _step(state, gate)
    # _step preserves postselection weights. Unit overlap here therefore
    # also guarantees every check reported zero with probability one.
    if not np.allclose(_weights(state), (1, 1, 1), atol=1e-12, rtol=0):
        raise ValueError("clean prefix does not prepare a deterministic logical T")
    return PrefixShot((0,) * 15, ("I",) * 7, (1 / sqrt(2), complex(_PHASE / sqrt(2))), 0)


class PrefixSampler:
    """Compile a clean reference Y proxy once, then sample physical T shots."""

    def __init__(self, circuit, coords):
        self.gates = tuple(_compile(_prefix(circuit, coords)))
        self.clean = _clean(self.gates)

    def sample(self, p, rng, *, strike=False, idle=None, fault_tap=None):
        """Draw independent per-location Pauli faults and quantum outcomes.

        CX samples one of 15 nonidentity Pauli pairs. Rotations and occupied
        idles sample X, Y or Z. Reset and measurement faults flip the prepared
        or reported bit. The optional extra Z follows the injection rotation.
        """
        idle = p / 10 if idle is None else idle
        if not (0 <= p <= 1 and 0 <= idle <= 1):
            raise ValueError("expected channel probabilities in [0, 1]")
        errors = {}
        if p or idle:
            for i, (name, _, _) in enumerate(self.gates):
                if rng.random() < (idle if name == "I" else p):
                    errors[i] = rng.choice(_ERRORS[name])
        if not errors and not strike:
            return self.clean
        if fault_tap is not None:
            if strike:
                first_t = next(j for j, g in enumerate(self.gates) if g[0] == "S_DAG")
                fault_tap("prefix", first_t, "Z")
            for j, error in errors.items():
                fault_tap("prefix", j, error)
        result = _trajectory(self.gates, errors, rng, strike=strike)
        return PrefixShot(*result, faults=len(errors) + int(strike))


def sample_prefix(circuit, coords, p, rng, *, strike=False, idle=None):
    """Sample one complete physical trajectory, including all rejected reports."""
    return PrefixSampler(circuit, coords).sample(p, rng, strike=strike, idle=idle)
