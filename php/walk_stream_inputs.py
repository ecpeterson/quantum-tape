"""Circuit-level detector inputs for the streaming walking decoder.

The same full physical circuits are used at zero and nonzero gate rates.
The sparse incidence graph defines the decoder's possible repairs only.
It is never sampled as a surrogate for physical faults.
"""

from dataclasses import dataclass
from random import Random

import numpy as np
import stim

from .walk_faults import slab
from .walk_frame_trace import _key_for
from .walk_incidence import incidence
from .walk_lap import name as lap_name
from .walk_local_lift import Column
from .walk_port_rank import layout
from .walk_program import early_y_program
from .walk_tip_audit import physical


def _circuit(d, name, p):
    if not 0 <= p < 0.1:
        raise ValueError("expected gate probability in [0,.1)")
    if name != "T+Y":
        return slab(d, _key_for(name), p, p/10)
    # The diagonal reset substitution is defined on an annotated slab
    # with fixed dummy noise. Preserve all its operations and first
    # comparisons, changing only the channel and readout probabilities.
    c = physical(d, True, "inclusive")
    if not p:
        return c.without_noise()
    if p == 0.001:
        return c
    out = stim.Circuit()
    for op in c:
        if op.name in ("X_ERROR", "Z_ERROR", "DEPOLARIZE1", "DEPOLARIZE2", "M", "MX"):
            rate, = op.gate_args_copy()
            if rate not in (0.001, 0.0001):
                raise ValueError("unexpected channel in diagonal preparation")
            out.append(op.name, op.targets_copy(), p if rate == 0.001 else p/10)
        else:
            out.append(op)
    return out


def _samples(circuit, seed, shots):
    if shots <= 0:
        raise ValueError("need at least one shot")
    dets, errors = circuit.compile_detector_sampler(seed=seed).sample(
        shots, separate_observables=True)
    return [(tuple(map(int, np.flatnonzero(row))), _mask(bits))
            for row, bits in zip(dets, errors, strict=True)]


def _mask(bits):
    return sum(1 << int(i) for i in np.flatnonzero(bits))


def _template(d, name, p):
    circuit = _circuit(d, name, p)
    pos, edges, _ = incidence(d, name)
    if len(pos) != circuit.num_detectors or circuit.num_observables > 14:
        raise ValueError("physical detector or packet layout mismatch")
    return pos, edges, circuit


def full_lap(d, name, p, seed, shots=1):
    """Return (positions, edges, [(sorted detector IDs, signed error mask), ...]).

    Both ideal stabilizer probes are included at the open cuts. The mask
    is the physical error in the signed packet, including endpoint terms.
    Gate faults use rate p and occupied idles p/10. The exposed T seed
    has no separate injection channel.
    """
    pos, edges, circuit = _template(d, name, p)
    return pos, edges, _samples(circuit, seed, shots)


@dataclass(frozen=True)
class InputSlab:
    """Local times and IDs. Treat shared geometry as read-only."""
    name: str
    pos: list[tuple]
    edges: list[Column]
    rows: int
    outgoing: int
    hits: tuple[int, ...]
    mask: int


def _schedule():
    # Decisions from the reference seed-42 accepted replay in
    # php.walk_box_feedback. Record the branch values to avoid depending
    # on Stim's SIMD width or rerunning the entire ideal tableau.
    choices = iter("000110001100111")
    for request in early_y_program():
        op = lap_name(request.name, request.source, request.wait_for)
        if op.startswith("FIX"):
            op = ("S" if next(choices) == "1" else "DUMP") + op[3:]
        yield "ACCEPT" if op == "EXIT" else op
    yield "PARK"


def fixed_continuation(d, p, seed):
    """Stream the 35 factory laps and PARK along one prescribed branch.

    Each local hit set includes its cut probes. Identify an outgoing port
    with the next incoming port by advancing the detector offset by
    len(pos)-outgoing, then XOR the two sets of hits on those IDs. Advance
    time by rows. PARK has d physical rows and a terminal scoring port of
    d*d-1 checks. Only the scoring convention uses that final row.

    Each noisy slab has an independent gate draw. A signed packet is an
    error on the corresponding logical flow before frame propagation.
    This workload does not choose branches using the decoder's answers.
    """
    for fields in _draws(d, p, seed, geometry=True):
        yield InputSlab(*fields)


def local_inputs(d, p, seed):
    """Same draw as fixed_continuation, without building any decoder graph.

    Each record carries local IDs including both cut probes. Offsetting,
    seam cancellation and sign propagation belong to the replay.
    """
    return [dict(name=name, hits=list(hits), physical=mask)
            for name, _, _, _, _, hits, mask in _draws(d, p, seed, geometry=False)]


def _draws(d, p, seed, *, geometry):
    rng = Random(seed)
    reuse = {}
    previous = ()
    for name in _schedule():
        if name in reuse:
            pos, edges, circuit = reuse[name]
        else:
            if geometry:
                pos, edges, circuit = _template(d, name, p)
            else:
                pos, edges, circuit = None, None, _circuit(d, name, p)
            if name in ("T+Y", "S+NARROW", "DUMP+NARROW"):
                reuse[name] = pos, edges, circuit
        incoming, outgoing, rows = layout(d, name)
        if previous != incoming or tuple(rows[0][:len(incoming)]) != incoming:
            raise ValueError("incompatible adjacent slab interfaces")
        previous = outgoing
        n = len(incoming if name == "PARK" else outgoing)
        if sum(map(len, rows)) + n != circuit.num_detectors or circuit.num_observables > 14:
            raise ValueError("physical detector or packet layout mismatch")
        (hits, mask), = _samples(circuit, rng.getrandbits(63), 1)
        yield name, pos, edges, len(rows), n, hits, mask


if __name__ == "__main__":
    import argparse
    import json

    parser = argparse.ArgumentParser(description=local_inputs.__doc__)
    parser.add_argument("-d", "--distance", type=int, default=7)
    parser.add_argument("-p", "--rate", type=float, default=1e-4)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    print(json.dumps(local_inputs(args.distance, args.rate, args.seed)))
