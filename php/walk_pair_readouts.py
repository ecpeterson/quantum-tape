"""Circuit-level readout peripheral for the shared gate and comparison sequencer.

Stim runs independent open Clifford circuits. On the measurement link we
supply each physical M/MX bit, including the noiseless sign offset. At an
internal cut the successor's random input signs must agree with the actual
outgoing stabilizers. We change Pauli coordinates on that sampled input,
propagating the change through the noiseless Clifford circuit. This needs
neither inferred faults nor a decoder answer. The two matching MPP signs
then cancel and their wire slots stay zero. Only the terminal scoring cut
has actual probe inputs in the aligned mode.

The open circuits also leave logical measurement branches free. Select
the branch sampled by the logical instrument by translating the relevant
physical readouts. No logical results travel over the measurement link.
"""

from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache

import numpy as np
import stim

from .walk_pair_cover import NAMES
from .walk_pair_parts import noisy, part
from .walk_stream_inputs import _mask

_enabled = ContextVar("walking_readouts", default=False)


@contextmanager
def capture():
    """Retain readouts from the existing draw calls in this experiment only."""
    token = _enabled.set(True)
    try:
        yield
    finally:
        _enabled.reset(token)


def capturing():
    return _enabled.get()


class Readouts(tuple):
    """Reference detector IDs with a separate raw record for the quantum link."""

    def __new__(cls, hits, raw):
        item = super().__new__(cls, hits)
        item.raw = raw
        item.aligned = None
        return item


def draw(d, p, name, seed, n=1):
    """Obtain the record, reference syndrome and scoring mask from the same noise."""
    from .walk_pair_parities import reference

    if d != 7 or n < 1:
        raise ValueError("the readout sequencer requires d=7 and at least one shot")
    c = noisy(d, name, p)
    # Preallocate all sites, as in Stim's compiled detector sampler. Lazy
    # growth changes the order of random draws on PORT and REJECT.
    sim = stim.FlipSimulator(batch_size=n, num_qubits=c.num_qubits, seed=seed)
    sim.do(c)
    # For the Y source, the noiseless record itself has nonzero signs.
    # Restore actual outcomes before matching the stabilizers at each cut.
    outcomes = sim.get_measurement_flips().T ^ reference(name)
    return [
        (Readouts(map(int, np.flatnonzero(dets)), raw), _mask(signs))
        for dets, raw, signs in zip(
            sim.get_detector_flips().T,
            outcomes,
            sim.get_observable_flips().T,
            strict=True,
        )
    ]


@lru_cache(maxsize=15)
def _basis(name):
    """Paulis dual to the independent input checks, preserving logical signs.

    A column is the change of all input signs under one X or Z. Pivots
    carry the product of site Paulis that realizes each column combination.
    This is a simulator change of coordinates, never a decoder operation.
    """
    c = noisy(7, name, 0)
    # The S choice is taken well after the shared prefix. Use the same
    # physical coordinates for the two arms, even for their logical signs.
    source = noisy(7, "FIX0", 0) if name == "FIX1" else c
    size = 0
    columns = {}

    def sign(targets, bit):
        for target in targets:
            i = 2 * target.value
            if target.is_z_target or target.is_y_target:
                columns[i] = columns.get(i, 0) ^ (1 << bit)
            if target.is_x_target or target.is_y_target:
                columns[i + 1] = columns.get(i + 1, 0) ^ (1 << bit)

    for op in source:
        if op.name == "TICK":
            break
        if op.name == "MPP":
            for group in op.target_groups():
                sign(group, size)
                size += 1
        elif op.name == "OBSERVABLE_INCLUDE":
            sign(op.targets_copy(), size + int(op.gate_args_copy()[0]))
    pivots = {}
    for q, signs in columns.items():
        pauli = 1 << q
        while signs:
            top = signs.bit_length() - 1
            if top not in pivots:
                pivots[top] = signs, pauli
                break
            a, b = pivots[top]
            signs ^= a
            pauli ^= b
    if any(i not in pivots for i in range(size)):
        raise ValueError(("cannot match cut signs", name))
    return c, size, pivots


def _change(name, raw, incoming):
    c, size, pivots = _basis(name)
    if len(incoming) != size or len(raw) != c.num_measurements:
        raise ValueError(("wrong raw record", name))
    diff = _mask(raw[:size] ^ incoming)
    if not diff:
        return raw
    pauli = 0
    while diff:
        a, b = pivots[diff.bit_length() - 1]
        diff ^= a
        pauli ^= b
    sim = stim.FlipSimulator(
        batch_size=1, disable_stabilizer_randomization=True, num_qubits=c.num_qubits
    )
    while pauli:
        q = (pauli.bit_length() - 1) // 2
        p = pauli >> (2 * q)
        sim.set_pauli_flip("IXZY"[p], qubit_index=q, instance_index=0)
        pauli ^= p << (2 * q)
    sim.do(c)
    result = raw ^ sim.get_measurement_flips(instance_index=0)
    if (
        not np.array_equal(result[:size], incoming)
        or np.any(sim.get_detector_flips())
        or np.any(sim.get_observable_flips())
    ):
        raise ValueError(("coordinate change modified a comparison or frame", name))
    return result


@lru_cache(maxsize=7)
def _translation(name, bit):
    """Physical response to a conjugate Pauli on an open instrument leg.

    T uses the raw state at its launch. CHECK consumes F1..F4 in X and
    the final ZZ injection consumes D5. In each case the conjugate Pauli
    toggles one free projection while leaving the sampled noise fixed.
    """
    from .walk_faults import _representative
    from .walk_pair_gates import SEED
    from .walk_pair_logical import rec_word

    c = noisy(7, name, 0)
    start = 0
    if name == "T+Y" and bit == 0:
        # Insert immediately after the noiseless RX placeholder for RT,
        # before the two input Pauli annotations at that site.
        start = next(
            i + 1
            for i, op in enumerate(c)
            if op.name == "RX" and any(q.value == SEED for q in op.targets_copy())
        )
        paulis = [f"X{SEED}"]
    elif name == "CHECK" and 0 <= bit < 4:
        paulis = _representative(7, "Z", 1 + bit)
    elif name in ("FIX0", "FIX1") and bit == 0:
        paulis = _representative(7, "X", 5)
    else:
        raise ValueError(("unknown logical projection", name, bit))
    sim = stim.FlipSimulator(
        batch_size=1, disable_stabilizer_randomization=True, num_qubits=c.num_qubits
    )
    sim.do(c[:start])
    for p in paulis:
        sim.set_pauli_flip(p[0], qubit_index=int(p[1:]), instance_index=0)
    for i in range(start, len(c)):
        op = c[i]
        sim.do(op)
        if op.name in ("M", "MX"):
            # A measured site is vacant until its next reset. Remove all
            # Paulis there, even those commuting with the next preparation,
            # so its newly sampled gauge sign stays fixed on reuse.
            for target in op.targets_copy():
                sim.set_pauli_flip("I", qubit_index=target.value, instance_index=0)
            if not sim.peek_pauli_flips()[0].weight:
                sim.do(c[i + 1 :])
                break
    else:
        raise ValueError(("logical translation escaped the instrument", name, bit))
    delta = sim.get_measurement_flips(instance_index=0)
    piece = part(7, name)
    if (
        np.any(sim.get_detector_flips())
        or np.any(sim.get_observable_flips())
        or delta[: len(piece.inputs)].any()
        or delta[len(delta) - len(piece.outputs) :].any()
        or rec_word(name, delta) != 1 << (10 + bit)
    ):
        raise ValueError(("translation changed a cut, comparison or frame", name, bit))
    return np.flatnonzero(delta)


def _condition(name, raw, desired):
    """Select a local physical projection without resampling any faults."""
    from .walk_pair_logical import rec_word

    width = 4 if name == "CHECK" else 1
    if name not in ("T+Y", "CHECK", "FIX0", "FIX1") or not 0 <= desired < 1 << width:
        raise ValueError(("invalid projection", name, desired))
    diff = (rec_word(name, raw) >> 10 ^ desired) & ((1 << width) - 1)
    if not diff:
        return raw
    result = raw.copy()
    for bit in range(width):
        if diff >> bit & 1:
            result[_translation(name, bit)] ^= True
    return result


def _align(blocks, i, align, meters):
    from .walk_pair_logical import local_target

    block = blocks[i]
    if not align and meters is None:
        return block.hits.raw
    target = None if meters is None else local_target(blocks, i, meters)
    if block.hits.aligned is None:
        raw = block.hits.raw
        if align:
            incoming = np.zeros(len(block.piece.inputs), dtype=bool)
            if block.start:
                for j, (owner, v) in enumerate(block.ids):
                    previous = blocks[owner]
                    k = v - len(previous.piece.pos)
                    if not -len(previous.piece.outputs) <= k < 0 or previous.hits.aligned is None:
                        raise ValueError("missing input check at a cut")
                    incoming[j] = previous.hits.aligned[k]
            raw = _change(block.piece.name, raw, incoming)
        if target is not None:
            raw = _condition(block.piece.name, raw, target)
        block.hits.aligned = raw
        block.hits.projection = (align, target)
    elif block.hits.projection != (align, target):
        raise ValueError("cannot change a previously emitted projection")
    return block.hits.aligned


def samples(blocks, first, through, *, align=True, meters=None):
    """Emit a closed interval of raw rows. No detector bits drive the link.

    Columns 0/1 are outgoing F/C probes. Columns 2/3 carry ongoing F/C
    measurements, including the reserved input probe slots at offset zero.
    Each 1024-bit column lists its earliest measurement in the low bit.
    Optional meters are the logical instrument's sampled branches so far.
    """
    from .walk_pair_parities import counts

    rows = [[0] * 4 for _ in range(through - first + 1)]
    end = max(b.start + b.piece.rows for b in blocks)
    if not 0 <= first <= through <= end:
        raise ValueError("invalid measurement interval")
    for i, b in enumerate(blocks):
        if b.start > through:
            continue
        if not isinstance(b.hits, Readouts):
            raise ValueError("the shot needs raw records, use capture() during sampling")
        raw = _align(blocks, i, align, meters)
        if b.start + b.piece.rows < first:
            continue
        sizes = counts(NAMES.index(b.piece.name) + 1)
        if len(sizes) != b.piece.rows + 1 or sum(sizes) != len(raw):
            raise ValueError(("measurement schedule differs", b.piece.name))
        at = 0
        for dt, size in enumerate(sizes):
            offset, at = at, at + size
            t = b.start + dt
            if not first <= t <= through:
                continue
            exit_row = dt == b.piece.rows
            if align and exit_row and t != end:
                continue
            column = 2 * int(not exit_row) + int(bool(b.dy))
            bits = np.packbits(raw[offset:at], bitorder="little")
            # At t=0 we also align with the ideal clean input stabilizers.
            value = int.from_bytes(bits, "little")
            if align and dt == 0:
                k = len(b.piece.inputs)
                value = (value >> k) << k
            rows[t - first][column] = value
    return "".join(" ".join(f"{w:0256x}" for w in row) + "\n" for row in rows)


def seam_flips(fault, expected):
    """Propagate the forced two-site Pauli just after its directed CX layer."""
    when, channel, sites, paulis = fault
    if channel != "DEPOLARIZE2" or len(sites) != 2:
        raise ValueError("expected a forced two-site seam fault")
    c = noisy(7, "PORT", 0)
    ticks = [i for i, op in enumerate(c) if op.name == "TICK"]
    split = ticks[when]
    sim = stim.FlipSimulator(batch_size=1, disable_stabilizer_randomization=True)
    sim.do(c[:split])
    for q, p in zip(sites, paulis, strict=True):
        sim.set_pauli_flip(p, qubit_index=q, instance_index=0)
    sim.do(c[split:])
    hits = tuple(map(int, np.flatnonzero(sim.get_detector_flips(instance_index=0))))
    mask = _mask(sim.get_observable_flips(instance_index=0))
    if (hits, mask) != expected:
        raise ValueError("seam fault differs from the supplied physical witness")
    return sim.get_measurement_flips(instance_index=0)


def stimulus(row, *, align=True):
    """Regenerate a testbench replay of a saved run from its noisy circuit seed."""
    from .walk_pair import Run
    from .walk_pair_host import bench_header, program_for
    from .walk_pair_rtl import Experiment

    hw = row["rtl"]
    program = program_for(row)
    args = row["d"], row["p"], row["seed"]
    fault = row["fault"][-1] if row.get("fault") else None
    with capture():
        if hw["mode"] == "live":
            trial = Experiment(
                *args,
                policy=hw["filter"],
                fault=fault,
                rtl=False,
                limit=hw["limit"],
                program=program,
            )
            measured = trial.run()
        else:
            trial = Run(*args, policy=hw["filter"], fault=fault, fast=True)
            measured = trial.execute(record=True, limit=hw["limit"])
    for key in ("laps", "attempts", "hits", "decision"):
        if measured[key] != row[key]:
            raise ValueError(("seed does not reproduce this recording", row["id"], key))
    command = bench_header(program, hw["limit"], hw["filter"])
    # Regenerate the instrument from the seed, even for saved replays.
    # No expected meter or station value is taken from the RTL archive.
    if hw["mode"] == "live":
        meters = [e["raw"] for e in trial.decisions]
    else:
        from .walk_pair_control import observations

        meters = []
        for heads, check in observations(trial, trial.tape.solve().word):
            meters.extend(heads >> j & 1 for j in range(15))
            meters.append(check)
        meters.append(measured["raw"])
    return f"{command}\n" + samples(
        trial.tape.blocks, 0, row["laps"] * 112, align=align, meters=meters
    )
