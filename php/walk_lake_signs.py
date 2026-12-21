"""Offline audit of the NARROW automaton's signed absorbing faces."""

from .walk_program import SLOTS
from .walk_route import _narrow, _narrow_correction


def audit_signs(geom) -> dict[str, int]:
    """Return the output Pauli mask of every join and destructive read.

    Recover each column from differences of face taps, which cancel the
    arbitrary sign origin of a connected detector component. Compare to
    the logical circuit's XOR expressions. This verifies the final frame,
    not the availability of an individual meter value at an earlier time.

    Packed and spaced geometries have the same ordered joins. Preparation
    and readout can be padded away from a join, so use the patch lifetime
    at that join to locate the corresponding temporal faces.
    """
    masks = {}
    contacts = iter(geom.contacts)
    for joins, prep, read in _narrow():
        participants = {}
        for a, b, name in joins:
            c = next(contacts, None)
            if c is None or c.axis != int(b - a == 5):
                raise ValueError(f"{name} missing or wrong contact axis")
            for slot, i in ((a, c.a), (b, c.b)):
                if geom.life[i].slot != slot % 5 + SLOTS * (slot // 5):
                    raise ValueError(f"{name} wrong patch at slot {slot}")
                participants[slot] = i
            old = geom.lip(c.a, c.axis, 1, c.start)
            new = geom.lip(c.a, c.axis, 1, c.stop)
            if (old, new) != (
                geom.lip(c.b, c.axis, -1, c.start),
                geom.lip(c.b, c.axis, -1, c.stop),
            ):
                raise ValueError(f"{name} seam lips disagree")
            masks[name] = old ^ new

        for slot, basis in prep.items():
            i = participants[slot]
            p = geom.life[i]
            if p.prep != basis:
                raise ValueError(f"wrong preparation at life {i}")
            _check_face(geom, i, "birth", p.birth, basis)
        for slot, (basis, name) in read.items():
            i = participants[slot]
            p = geom.life[i]
            if p.read != basis or p.end is None:
                raise ValueError(f"{name} wrong retirement at life {i}")
            _check_face(geom, i, "end", p.end, basis)
            s = int(basis == "X")
            masks[name] = geom.lip(i, s, -1, p.end) ^ geom.lip(i, s, 1, p.end)
    if next(contacts, None) is not None:
        raise ValueError("extra NARROW contact")

    # A symbolic record for each sign. Bits 0..4 are X and 5..9 are Z.
    correction = _narrow_correction({name: {name} for name in masks})
    for name, mask in masks.items():
        expected = sum(
            1 << (j + 5 * (axis == "Z"))
            for (j, axis), terms in correction.items()
            if name in terms
        )
        if mask != expected:
            raise ValueError(f"{name} frame mask {mask}, expected {expected}")
    return masks


def _check_face(geom, i, kind, t, basis):
    # In the opposite sector the entire patch absorbs, including both lips.
    s = int(basis == "Z")
    tap = geom.faces[kind, i, s]
    if any(geom.lip(i, s, side, t) != tap for side in (-1, 1)):
        raise ValueError(f"{kind} face disagrees with lips at life {i}")
