"""Exact checks for the adaptive two-ring fault-tolerance argument.

Run with python -m php.walk_lake_adaptive. The seed-only model has perfect
protected operations. It does not estimate q from a gate error rate.
"""

import json
from fractions import Fraction
from functools import reduce
from itertools import combinations
from operator import xor

from .walk_factory_theory import MASKS, Signature, mass, odd_circuits, signature
from .walk_lake_flow_check import audit as flows
from .walk_lake_program import Target, compile_ccz
from .walk_route import frame


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def initial_gauges():
    """Check the constant and 15 linear coefficients in the installed S bits.

    Bring the initial X through NARROW, as occurs on a prefetched start.
    The selector difference is allowed. Its S byproduct is essential.
    """
    for x in range(32):
        packets = [0, frame(x, "X")] + [0] * 33
        selector = sum(((m & x).bit_count() & 1) << i for i, m in enumerate(MASKS))
        for j in (0, *(1 << i for i in range(15))):
            z = MASKS[j.bit_length() - 1] if selector & j else 0
            got = signature(packets, j)
            _require(got == Signature(selector, z, x & 1), "incorrect X transport")
            _require(mass(got, j) == (1, 0), "nontrivial initial X action")
    return 32 * 16


def factory():
    """Connect raw T marks to the masks in the amplitude calculation."""
    _require(sorted(m >> 1 for m in MASKS) == list(range(1, 16)), "check columns")
    _require(all(m.bit_count() % 2 for m in MASKS), "logical parity")
    for i, m in enumerate(MASKS):
        packets = [0] * 35
        for bit, sig in ((9, Signature(0, m, 0)), (10, Signature(1 << i, 0, 0))):
            packets[2 + i * 2] = 1 << bit
            for j in (0, *(1 << k for k in range(15))):
                _require(signature(packets, j) == sig, "raw T transport")
    return odd_circuits()


def ccz_masks():
    """Check the seven compiled maps, then all 128 subsets of output Zs."""
    images = compile_ccz(0, 1, 2)
    masks = (1, 2, 4, 3, 5, 6, 7)
    for im, m in zip(images, masks, strict=True):
        im.verify(Target(mask=m, power=-1 if m.bit_count() == 2 else 1))
        _require(im.limit == 3, "changed retry budget")
    return [
        sum(reduce(xor, subset, 0) == 0 for subset in combinations(masks, n))
        for n in range(8)
    ]


def ccz_phase_only(q, limit=3):
    """Exact probabilities for independent raw Z marks, including retries."""
    q = Fraction(q)
    if not 0 <= q <= 1 or type(limit) is not int or not 1 <= limit <= 3:
        raise ValueError("expected a probability and one to three attempts")
    a = 1 - 2 * q
    accept = (1 + 15 * a**8) / 16
    beta = (a**15 + 15 * a**7) / (16 * accept)
    return {
        "batch_accept": accept,
        "accepted_Z": (1 - beta) / 2,
        "release": (1 - (1 - accept) ** limit) ** 7,
        "conditional_infidelity": 7 * (1 - beta**4) / 8,
    }


def audit():
    return {
        "flow": flows(),
        "initial_X_coefficients": initial_gauges(),
        "minimal_bad_supports": factory(),
        "ccz_zero_xor_by_weight": ccz_masks(),
        "independent_raw_Z_only": {
            str(q): {k: float(v) for k, v in ccz_phase_only(q).items()}
            for q in (Fraction(1, 1000), Fraction(1, 100), Fraction(1, 2))
        },
    }


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2))
