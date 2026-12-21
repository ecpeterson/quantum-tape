"""Physical d=7 measurement streams for the revised 35-lap RTL replay.

The Stim shadow follows the same data patches across all laps and into
PARK. The 32 logical phases supply the true CHECK readouts. Each injected
fault changes reports and leaves no residual data error at the lap cut.
An ideal repair selects the continuation that the RTL must reproduce.
"""
from copy import deepcopy
from dataclasses import replace
from functools import lru_cache
from random import Random

import stim

from .walk_circuit import checks, data_sites, emit_round, step
from .walk_factory import Controller, Phases, _readout, _sample
from .walk_faults import _effects, _wire
from .walk_lap import compile_lap, name
from .walk_program import early_y_program, split_action
from .walk_syndrome import _plan
from .walk_tip_audit import physical

D = 7
# Zero-based (lap, round, report). M on wire 205 at tick 54 in T+Y.
FAULT = (2, 8, 279)


@lru_cache(maxsize=1)
def _diagonal_t():
    # Keep the revised wedge resets. The probes belong only to the
    # isolated slab audit, since here the tableau crosses both cuts.
    code = compile_lap(D, "T", True, "")
    body = stim.Circuit()
    for op in physical(D, True, "inclusive").without_noise():
        if op.name not in ("MPP", "DETECTOR", "OBSERVABLE_INCLUDE"):
            body.append(op)
    if body.num_measurements != code.circuit.num_measurements:
        raise ValueError("T+Y physical record count changed")
    return replace(code, circuit=body)


def _pack(bits):
    return sum(int(b) << j for j, b in enumerate(bits))


def _park(sim):
    # The meter wants check-coordinate order, while emit_round measures
    # the X and Z checks separately. No perfect scoring probe is included.
    ports = sorted(checks(D))
    ids = {q: _wire(D, q) for q in data_sites(D) | set(ports)}
    circuit = stim.Circuit()
    indices = emit_round(circuit, ids, step(D, stationary=True))
    sim.do(circuit * D)
    record = sim.current_measurement_record()[-D*len(ports):]
    return [_pack(record[t*len(ports)+indices[q]] for q in ports) for t in range(D)]


def _packet(code, source, record):
    return sum((sum(record[j] for j in terms) % 2) << i
               for i, _, terms, _ in _effects(code.action, code.signs, source))


@lru_cache(maxsize=1)
def _trajectory(seed):
    """Simulate the common physical history once for paired replays."""
    rng, state, ctl = Random(seed), Phases(), Controller()
    sim, laps = None, []
    for request in early_y_program():
        action = ctl.choose(request.name)
        key = (action, request.source, request.wait_for)
        code = _diagonal_t() if action == "T" else compile_lap(D, *key)
        sim, record = _sample(sim, code, rng.getrandbits(64))
        if action == "CHECK":
            _readout(state, code, record, rng)
        bits = code.bits(record)
        resource = int(action == "T")
        if split_action(action)[0] == "S":
            resource = 2 + 4*ctl.y
        state.act(action, bits, resource)
        ctl.latch(action, bits)
        groups = _plan(D, *key).rounds
        corrected = _packet(code, request.source, record)
        rows = [_pack(record[g.start:g.stop]) for g in groups]
        laps.append(dict(name=name(*key), rows=rows, raw=corrected, corrected=corrected,
                         x=ctl.x, z=ctl.z))
    state.pauli(ctl.x, ctl.z)
    if ctl.checks != 0 or (state.e[1]-state.e[0]) % 8 != 1:
        raise ValueError("clean continuation did not produce an accepted T")
    laps.append(dict(name="PARK", rows=_park(sim), raw=0, corrected=0, x=ctl.x, z=ctl.z))
    return laps


def _top_z(code):
    """Propagate Z on the first non-seed X reset along the top row."""
    wire = 101  # (91,1) in lab coordinates
    circuit = code.circuit.copy()
    end = next(i for i, op in enumerate(circuit) if i and op.name == "TICK")
    if not any(op.name == "RX" and wire in [q.value for q in op.targets_copy()]
               for op in circuit[:end]):
        raise ValueError("missing top-row reset")
    circuit.insert(end, stim.Circuit(f"Z_ERROR(1) {wire}"))
    # Only the difference from the already sampled physical history is
    # needed. Stabilizer randomization would inject fresh unrelated bits.
    flips = stim.FlipSimulator(batch_size=1, disable_stabilizer_randomization=True)
    flips.do(circuit)
    outgoing = flips.peek_pauli_flips(instance_index=0)
    if any(outgoing[_wire(D, q)] for q in code.output):
        raise ValueError("fault reaches the next lap")
    return flips.get_measurement_flips(instance_index=0).tolist()


def _apply(target, code, flips):
    source = target["name"] == "T+Y"
    for i, group in enumerate(_plan(D, code.action, source, "").rounds):
        target["rows"][i] ^= _pack(flips[group.start:group.stop])
    target["raw"] ^= _packet(code, source, flips)


def _report(code, tick, wire):
    """Locate the M gate directly in the physical stream, without probes."""
    now = count = 0
    for op in code.circuit:
        now += op.name == "TICK"
        if now == tick and op.name == "M":
            for i, target in enumerate(op.targets_copy()):
                if target.value == wire:
                    flips = [0]*code.circuit.num_measurements
                    flips[count+i] = 1
                    return flips
        count += op.num_measurements
    raise ValueError(f"missing M on wire {wire} at tick {tick}")


def job(seed=42, fault=False):
    """Return the 35 active laps and PARK, with least-significant report first.

    Set fault=True to flip one selector report, or fault="top_z" for a
    physical Z after the top-row X reset. raw and corrected are the two
    14-bit packets. x and z are the post-commit five-wire Pauli frames.
    PARK leaves the final frame intact.
    """
    laps = deepcopy(_trajectory(seed))
    if not fault:
        return laps
    lap = FAULT[0]
    code = _diagonal_t()
    if fault is True:
        flips = _report(code, 54, 205)
    elif fault == "top_z":
        flips = _top_z(code)
    else:
        raise ValueError("unknown T+Y fault")
    target = laps[lap]
    if target["name"] != "T+Y":
        raise ValueError("expected first T+Y lap")
    _apply(target, code, flips)
    return laps


def y_s_fault(laps):
    """Copy a job and flip the Y transition and S seam reports at the last join."""
    result = deepcopy(laps)
    t, s = result[-6:-4]
    if (t["name"], s["name"]) != ("T+Y", "S"):
        raise ValueError("the final T+Y must be followed by S")
    for target, code, tick, wire in ((t, _diagonal_t(), 671, 152),
                                     (s, compile_lap(D, "S", False, ""), 6, 40)):
        _apply(target, code, _report(code, tick, wire))
    return result
