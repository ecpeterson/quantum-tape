"""Inject physical Pauli faults into the first NARROW of a sampled job."""
from copy import deepcopy

import stim

from .walk_box_job import D, _diagonal_t, _pack, _packet
from .walk_faults import _wire
from .walk_lap import compile_lap
from .walk_syndrome import _plan


def _apply(lap, code, flips, source):
    """Record differences in physical readout order, including byproducts."""
    rounds = _plan(D, code.action, source, "").rounds
    if len(flips) != rounds[-1].stop or len(lap["rows"]) != len(rounds):
        raise ValueError("wrong NARROW replay dimensions")
    for i, g in enumerate(rounds):
        lap["rows"][i] ^= _pack(flips[g.start:g.stop])
    word = _packet(code, source, flips)
    lap["raw"] ^= word
    return word


def _live(sim, code):
    state = sim.peek_pauli_flips(instance_index=0)
    wires = (_wire(D, q) for q in code.output)
    return {w: state[w] for w in wires if state[w]}


def route_fault(laps, fault="promoted"):
    """Return a copy of a d=7 job with one NARROW witness superimposed.

    The promoted triple ends within NARROW. For retire_reset the remaining
    physical Z on D2 crosses into T+Y, shifting the intermediate frame.
    The shift cancels there without changing the adaptive decision.
    The unresolved variant adds a fourth fault to test the failure guard.
    """
    if laps[1]["name"] != "NARROW" or laps[2]["name"] != "T+Y":
        raise ValueError("expected the initial NARROW and T+Y")
    code = compile_lap(D, "NARROW")
    circuit = code.circuit.copy()
    ticks = [i for i, op in enumerate(circuit) if op.name == "TICK"]
    if fault in ("promoted", "unresolved"):
        # Zs on two occupied idles and one RX, specified by completed
        # physical layers and lab wires. One singleton per fault.
        cuts = ((30, 123), (43, 123), (54, 122))
        if fault == "unresolved":
            cuts += ((71, 122),)  # Z just before the MX at tick 72.
    elif fault == "retire_reset":
        # Immediately before MX at tick 168 and after RX at 169.
        cuts = ((167, 88), (169, 88))
    else:
        raise ValueError("unknown NARROW fault")
    for tick, wire in reversed(cuts):
        circuit.insert(ticks[tick], stim.Circuit(f"Z_ERROR(1) {wire}"))
    sim = stim.FlipSimulator(batch_size=1, disable_stabilizer_randomization=True)
    sim.do(circuit)
    result = deepcopy(laps)
    flips = sim.get_measurement_flips(instance_index=0).tolist()
    raw = _apply(result[1], code, flips, False)
    if fault != "retire_reset":
        if raw != (32 if fault == "promoted" else 0) or _live(sim, code):
            raise ValueError("unexpected promoted fault propagation")
        return result

    # The MX changes a report sign. The RX leaves Z on output wire 72.
    # The 192 correction includes both contributions. Only the latter
    # remains in the corrected packet and frame until T+Y.
    if raw != 64 or _live(sim, code) != {72: 3}:
        raise ValueError("unexpected retirement fault propagation")
    result[1]["corrected"] ^= 128
    result[1]["z"] ^= 1 << 2
    following = _diagonal_t()
    sim.do(following.circuit)
    tail = sim.get_measurement_flips(instance_index=0)[len(flips):].tolist()
    delta = _apply(result[2], following, tail, True)
    if delta != 128 or _live(sim, following):
        raise ValueError("retirement fault failed to clear in T+Y")
    result[2]["corrected"] ^= delta
    return result
