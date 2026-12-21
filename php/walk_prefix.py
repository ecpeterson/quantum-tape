"""Causal reference for the moving ZZ measurement on the active pair.

Decoder(prefix(ring, k)) uses PyMatching on exactly the records available
after k merged rounds. Truncation leaves a free time boundary. Matching
the whole prefix still assumes unrestricted classical time and space.
"""

from .walk_circuit import append_gate
from .walk_head import head_records, parity_head


def prefix(ring, k, *, hold=None):
    """Return a Stim circuit with the incoming ZZ sign as its only observable.

    Coordinates and indices are local to ring.components["pair"]. A stop
    before the split keeps the actual gates through round k of the merge,
    including its comparisons. It does not retire the bridge early.
    Optional hold lengthens the merged rectangle for decoder experiments.
    This override does not reprogram the fixed d-round control contacts.
    """
    if ring.command != "FLY" or ring.basis != "Z":
        raise ValueError("expected a moving ZZ measurement with Z inputs")
    if hold is None:
        hold = ring.distance
    if not 1 <= k <= hold <= ring.steps - ring.before:
        raise ValueError("expected a cut inside a merge fitting in the run")
    args = dict(ring.head_args, after=0, merge_rounds=hold)
    head = parity_head(ring.distance, **args)
    zz = head_records(ring.distance, **args)["zz"]
    stop = 6 * (ring.before + k) + 1
    tick = 0
    for i, op in enumerate(head):
        if op.name == "TICK":
            tick += 1
            if tick == stop:
                result = head[:i]
                n = result.num_measurements
                append_gate(result, "OBSERVABLE_INCLUDE", [m - n for m in zz], [0])
                return result
    raise ValueError("missing cut in the moving head")


def gauge(decoder, ring):
    """Move the incoming Z representative to the facing edge of the left patch.

    Return the new raw measurement IDs and the detector IDs added to ZZ.
    XORing these pre-merge Z comparisons telescopes the transport through
    the left patch. For a recovery edge (u,v), its new ZZ bit is the old
    bit XOR membership of u and v in the returned detector set. A boundary
    endpoint (-1) is never a member.
    """
    raw = set(decoder.observables[0])
    selected = set()
    for detector, (x, _, t, basis) in decoder.circuit.get_detector_coordinates().items():
        if basis == 0 and t < ring.before and (x - t) % ring.width < 2 * ring.distance:
            selected.add(detector)
            raw.symmetric_difference_update(decoder.checks[detector])
    return raw, selected
