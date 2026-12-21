"""Exact postselection and adaptive receiver checks for the 35-lap program.

Run with python -m php.walk_signature_audit. The density calculation covers
all signed discrepancies. The physical branch check runs at the requested
odd distances and uses the actual six-layer receiver records.
"""

import argparse
import json

import numpy as np
import stim

from .walk_circuit import logical_sites
from .walk_consumption import receiver
from .walk_factory_theory import MASKS, Signature, canonical, signature


def densities():
    """Unnormalized accepted states indexed by x0, selector B and phase z.

    For every i with B_i J_i = 1, fold +i into -i by XORing P_i into z.
    Thus one table covers every J. The four integers per state are the
    populations and sqrt(2) times the real and imaginary parts of conj(u)v,
    all scaled by 512. Include the final conversion from T dagger to T.
    """
    inputs = np.arange(32)
    parity = np.array([[(x & p).bit_count() % 2 for x in range(32)]
                       for p in range(32)], dtype=np.int16)
    selected = ((np.arange(1 << 15)[:, None] >> np.arange(15)) & 1).astype(np.int16)
    powers = -(selected @ parity[list(MASKS)]) % 4
    walsh = 1 - 2 * parity

    def amplitudes(b):
        # Gaussian integers before the ideal eighth root on sector one.
        cols = inputs[b::2]
        phase = powers[:, cols]
        transform = walsh[cols, :]
        real = np.array([1, 0, -1, 0], dtype=np.int16)[phase] @ transform
        imag = np.array([0, 1, 0, -1], dtype=np.int16)[phase] @ transform
        return real, imag

    a, b = amplitudes(0)
    c, d = amplitudes(1)
    aa, bb = a*a + b*b, c*c + d*d
    real, imag = a*c + b*d, a*d - b*c
    # Before the final X, multiply conj(A_0) A_1 by exp(-i pi/4).
    # A swap conjugates this product. All intermediates fit in int16.
    return np.stack((np.stack((bb, aa, real + imag, real - imag), axis=-1),
                     np.stack((aa, bb, real + imag, imag - real), axis=-1)))


def check_quotients(rho):
    """Test five initial X generators and each terminal observable quotient."""
    for k in range(5):
        packets = [0, 1 << k] + [0] * 33
        g = signature(packets, 0)
        if g.z:
            raise ValueError("unexpected phase without S", k)
        # The selector and X propagation are independent of J. Each S
        # adds a phase propagated linearly, so check its 15 coefficients.
        for i, p in enumerate(MASKS):
            j = 1 << i
            actual = signature(packets, j)
            expected = Signature(g.selector, p if g.selector & j else 0, g.x0)
            if actual != expected or canonical(actual, j).word():
                raise ValueError("incorrect initial X shift", k, i)
        rows = np.arange(1 << 15) ^ g.selector
        for x in (0, 1):
            if not np.array_equal(rho[x], rho[x ^ g.x0, rows]):
                raise ValueError("initial X changed an accepted state", k, x)
    for j in (0, 1):
        # The extra (x0,z0)=(1,j) can change the state but preserves the
        # trace and the component along the chosen X or Y measurement.
        other = rho[1][:, np.arange(32) ^ j]
        if not np.array_equal(rho[0, :, :, :2].sum(-1), other[:, :, :2].sum(-1)):
            raise ValueError("receiver quotient changed acceptance", j)
        if not np.array_equal(rho[0, :, :, 2+j], other[:, :, 2+j]):
            raise ValueError("receiver quotient changed the signed read", j)
    return dict(signatures=int(np.prod(rho.shape[:-1])), initial_x_generators=5,
                branch_coefficients_per_generator=15, receiver_axes=["X", "Y"])


def _span(values):
    result = {0}
    for v in values:
        result |= {w ^ v for w in result}
    return sorted(result)


def check_marks(rho):
    """Cover every safe marked subset and check all its allowed discrepancies.

    A set without an odd dependence admits a linear functional taking value
    one on each of its check columns. Check this cover independently by
    enumerating all subsets and excluding supersets of odd zero sums.
    """
    covered = np.zeros((1 << 15, 32), dtype=bool)
    cases = 0
    for alpha in range(1, 16):
        sites = [i for i, p in enumerate(MASKS) if (alpha & (p >> 1)).bit_count() % 2]
        selectors = _span(1 << i for i in sites)
        phases = _span(MASKS[i] for i in sites)
        covered[np.ix_(selectors, phases)] = True
        cases += len(selectors) * len(phases)

    subsets = np.arange(1 << 15)
    total = np.zeros_like(subsets)
    for i, p in enumerate(MASKS):
        total[(subsets >> i) & 1 == 1] ^= p
    # Every P_i has odd weight, so XOR 1 denotes an odd check dependence.
    unsafe = total == 1
    for i in range(15):
        unsafe |= unsafe[subsets & ~(1 << i)]
    if not np.array_equal(covered.any(axis=1), ~unsafe):
        raise ValueError("incomplete or unsound marked subset cover")
    states = rho[0][covered]
    if not np.all(states == states[:, :1]):
        raise ValueError("accepted state differs from ideal T")
    return dict(marked_subsets=int((~unsafe).sum()), hyperplanes=15,
                cases_with_multiplicity=cases, distinct_signatures=len(states),
                positive_acceptance=int(np.count_nonzero(states[:, 0])))


def receiver_pair(d):
    """Pair opposite selector outcomes by a stabilizer of the fresh target.

    Immediately before the first ZZ join, A is an X eigenstate, including
    for fixed Pauli faults. Its logical X preserves the state up to phase.
    Commute that X through each Clifford suffix. It must toggle the selector
    while preserving the signed read and every detector. Any pre-sampled
    Pauli or report flips leave this difference of records unchanged.
    """
    p = 2*d + 2
    prefix = selector = None
    branches = []
    for j in (0, 1):
        circuit, info = receiver(d, j)
        ticks = [k for k, op in enumerate(circuit) if op.name == "TICK"]
        first, second = ticks[6 * 5*p], ticks[6 * info["second"]]
        if j == 0:
            prefix, selector = circuit[:second], info["selector"]
        elif prefix != circuit[:second] or selector != info["selector"]:
            raise ValueError("receiver choice changes its own prefix", d)
        if max(selector) >= prefix.num_measurements:
            raise ValueError("selector depends on the second dock", d)
        x = [info["ids"][q] for q in logical_sites(
            d, "X", 5*p, offset=6*p, circumference=7*p)]
        # Track the Pauli difference exactly, without sampling raw outcomes.
        sim = stim.FlipSimulator(batch_size=1, disable_stabilizer_randomization=True)
        sim.do(circuit[:first])
        flip = stim.Circuit()
        flip.append("X_ERROR", x, 1)
        sim.do(flip)
        sim.do(circuit[first:])
        m = sim.get_measurement_flips(instance_index=0)
        a = int(m[selector].sum()) % 2
        r = int(m[info["read"]].sum()) % 2
        h = int(sim.get_detector_flips().sum())
        if (a, r, h) != (1, 0, 0):
            raise ValueError("broken selector symmetry", d, j, a, r, h)
        branches.append(dict(j=j, selector_flip=a, read_flip=r, detector_flips=h))
    return dict(d=d, common_prefix=True, branches=branches)


def audit(distances=(3, 5, 7, 9, 11, 13)):
    """Return the logical checks and finite branch symmetry certificates."""
    rho = densities()
    return dict(quotients=check_quotients(rho), marks=check_marks(rho),
                receivers=[receiver_pair(d) for d in distances])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--distances", nargs="+", type=int)
    args = parser.parse_args()
    print(json.dumps(audit() if args.distances is None else audit(args.distances), indent=2))
