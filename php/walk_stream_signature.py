"""Score a fixed 35-lap accept continuation using its joint signed flows.

This is a diagnostic for a completed decode. It does not draw readouts
or run the adaptive controller. In particular, a prescribed ACCEPT lap
does not imply that its preceding checks allow acceptance.
"""
from dataclasses import asdict

from .walk_factory_theory import Signature, canonical, mass, signature as propagate, wrong_rotations


def _branches(names):
    """Extract all fifteen S choices, verifying the routed recipients."""
    if (len(names) not in (35, 36) or names[:2] != ("INIT", "NARROW")
            or names[32:35] != ("CHECK", "WAIT_OUT", "ACCEPT")
            or names[35:] not in ((), ("PARK",))):
        raise ValueError("expected 35 accept-path laps, optionally followed by PARK")
    branches = 0
    for i in range(15):
        t, dock = names[2+2*i:4+2*i]
        suffix = "+NARROW" if i < 14 else ""
        if t != "T+Y" or dock not in ("S"+suffix, "DUMP"+suffix):
            raise ValueError(f"invalid T or dock operation at rotation {i+1}")
        if dock == "S"+suffix:
            branches |= 1 << i
    return branches


def signature(names, physical_xor_decoded):
    """Reduce one little-endian sequence of folded 14-bit packet errors.

    Call only with the full, unfolded word after all hits have cleared.
    Local discrepancies can cancel at a port or through the initial
    X-eigenstate quotient. The unquotiented selector discrepancies use
    the packet frame convention, with one-based rotation numbers.
    Probabilities are exact fractions given this prescribed S/DUMP path
    and its physical errors, not an empirical yield or a sampled result.
    """
    names = tuple(names)
    branches = _branches(names)
    if physical_xor_decoded < 0 or physical_xor_decoded.bit_length() > 14*len(names):
        raise ValueError("packet discrepancy outside the supplied laps")
    packets = [(physical_xor_decoded >> (14*i)) & 16383 for i in range(len(names))]
    differences = [i+1 for i, p in enumerate(packets) if p]
    if len(packets) == 36:
        # PARK's two endpoint terms are X0 and Z0 on the released wire.
        park = packets.pop()
        if park & ~33:
            raise ValueError("invalid PARK discrepancy")
        packets[-1] ^= park
    raw = propagate(packets, branches)
    reduced = canonical(raw, branches)
    success, bad = mass(reduced, branches)
    # A shift of the four X readouts relabels each requested sector as 0.
    # The output definition remains the unmeasured T, with no additional
    # quotient by a later receiver axis.
    checks = [mass(Signature(raw.selector, raw.z ^ (k << 1), raw.x0), branches)[0]
              for k in range(16)]
    if sum(checks) != 1 or (checks[0], mass(raw, branches)[1]) != (success, bad):
        raise ValueError("joint check sectors disagree with the signature quotient")
    return dict(fixed_continuation=True, branches=branches, differing_laps=differences,
                propagated=asdict(raw), canonical=asdict(reduced),
                canonical_word=reduced.word(), selector_disagreements=wrong_rotations(raw),
                check_probabilities=[str(p) for p in checks],
                acceptance=str(success), accepted_infidelity_mass=str(bad),
                conditional_infidelity=str(bad/success) if success else None)
