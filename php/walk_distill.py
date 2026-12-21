"""Logical reference for Litinski's five-qubit 15-to-1 circuit.

See https://arxiv.org/pdf/1905.06903#page=4, Fig. 3. Bit 0 is the top
wire and survives. All five inputs are |+>. Each odd-parity rotation
applies diag(1, exp(i*pi/4)) to that parity, up to global phase. The
product leaves T-dagger on wire 0. An X in the output frame converts
T-dagger|+> to T|+> up to global phase.

This reference models independent raw T states with Z errors. Clifford
operations, injection corrections and measurements are otherwise ideal.
"""
from functools import lru_cache
from math import fsum


# Columns 1-15, top wire at the least significant bit. A compiler may
# permute them as long as the input fault bits follow the new order.
MASKS = (2, 4, 8, 16, 14, 7, 11, 13, 25, 19, 21, 31, 28, 26, 22)


def _order(masks):
    masks = tuple(masks)
    if len(masks) != 15 or set(masks) != set(MASKS):
        raise ValueError("expected the fifteen odd masks other than 1")
    return masks


def _faults(faults):
    if not 0 <= faults < 1 << 15:
        raise ValueError("expected a fifteen-bit raw T error mask")


def outcome(faults=0, masks=MASKS):
    """Return (four X readouts, output Z error), given raw T Z errors.

    Fault bit k belongs to the k-th rotation in the supplied order. The
    check on wire i is bit i-1. Release wire 0 iff all four checks pass.
    Its Z error is diagnostic ground truth, never a controller input.
    """
    _faults(faults)
    z = 0
    for k, mask in enumerate(_order(masks)):
        if (faults >> k) & 1:
            z ^= mask
    return z >> 1, z & 1


@lru_cache(maxsize=16)
def _incidence(masks):
    # Each set bit in a row is a rotation with odd parity on this basis
    # component. Apply the output X by swapping the two source amplitudes.
    return tuple(sum(1 << k for k, mask in enumerate(masks)
                     if ((x ^ 1) & mask).bit_count() & 1)
                 for x in range(32))


def phases(faults=0, masks=MASKS):
    """Exact five-qubit amplitudes after the output X and before X readout.

    Entry x is the phase exponent in units pi/4, relative to x=0.
    All magnitudes are 1/sqrt(32). A bad resource multiplies the odd
    parity amplitude by -1, shifting its exponent by four.
    """
    _faults(faults)
    rows = _incidence(_order(masks))
    e = [r.bit_count() + 4*(r & faults).bit_count() for r in rows]
    return tuple((a-e[0]) % 8 for a in e)


def verify(masks=MASKS):
    """Compare every amplitude with the predicted product state for all faults."""
    masks = _order(masks)
    # A translated phase of pi on wire i changes its X sign. Wire 0
    # additionally carries the desired pi/4 phase of a standard T state.
    target = [tuple(((x & 1) + 4*(x & z).bit_count()) % 8 for x in range(32))
              for z in range(32)]
    for faults in range(1 << 15):
        syndrome, output_z = outcome(faults, masks)
        if phases(faults, masks) != target[(syndrome << 1) | output_z]:
            raise ValueError(f"incorrect output phase for faults={faults:#06x}")
    return 1 << 15


@lru_cache(maxsize=1)
def spectrum():
    """Return (accepted correct, accepted wrong) counts by input weight 0..15."""
    counts = [[0, 0] for _ in range(16)]
    for faults in range(1 << 15):
        syndrome, output_z = outcome(faults)
        if not syndrome:
            counts[faults.bit_count()][output_z] += 1
    return tuple(map(tuple, counts))


def probabilities(p):
    """Exact enumeration under iid Z noise of probability p, evaluated in floats.

    bad_accept is the joint probability of releasing a wrong state.
    output_error is conditional on release. Positive terms retain the
    tiny cubic error rate even when acceptance rounds to one.
    """
    if not 0 <= p <= 1:
        raise ValueError("expected a probability in [0, 1]")
    good, bad = (fsum(counts[z] * p**w * (1-p)**(15-w)
                      for w, counts in enumerate(spectrum()))
                 for z in (0, 1))
    accept = good + bad
    return dict(accept=accept, bad_accept=bad, output_error=bad / accept)
