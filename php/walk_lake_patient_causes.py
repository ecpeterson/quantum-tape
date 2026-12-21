"""Extract sampled physical witnesses for the long NARROW calendar.

Run python -m php.walk_lake_patient_causes to regenerate the records.
Use --replay docs/walk-lake-patient-causes.json to replay only the
specified physical faults without resampling the original random stream.
All comparisons, gate layers, detector indices and shot numbers are
zero-based. Gate targets are simulator qubit indices in compile_walk's
translating frame. Detection coordinates are [comparison, life, sector,
u, v], with sector 0 for Z and 1 for X.
"""

import argparse
import json
from itertools import combinations

import numpy as np
import stim

from .walk_lake_overlap import batch
from .walk_lake_patient import Calendar
from .walk_lake_repeat import compile_walk
from .walk_program import SLOTS

SEED = 371149
SHOTS = 64
P = 1e-4

# For each original sample inspect a short interval inside one fixed
# geometry. Bounds are inclusive and extended to whole repeated bodies.
WINDOWS = {
    7: [(11, 6105, 6109), (23, 6664, 6668), (59, 6219, 6231)],
    9: [(30, 624, 635), (38, 1719, 1726)],
    11: [(25, 7940, 7944), (41, 189, 197)],
}


def vertices(geom, hits):
    """Map comoving coordinates into the compact decoder's address space.

    A translated address is a syndrome test. Only replaying the physical
    circuit establishes whether that test can arise from actual faults.
    """
    vertices = []
    for tick, i, s, u, v in hits:
        slot = geom.life[i].slot
        x, y = u, 2 * v + ((u + s) & 1)
        if s:
            x, y = y, x
        x += slot % SLOTS * (geom.d + 1)
        y += slot // SLOTS * (geom.d + 1)
        w = geom.vertex(tick, x, y)
        if geom.site[w] != (i, s, u, v):
            raise ValueError("coordinate not on the requested patch")
        vertices.append(w)
    return vertices


def combine(faults):
    """XOR all detector endpoints and all ten-bit output contributions."""
    hits = set()
    truth = 0
    for fault in faults:
        for q in fault["hits"]:
            hits.symmetric_difference_update([tuple(q)])
        truth ^= fault["truth"]
    return [list(q) for q in sorted(hits)], truth


def subsets(faults):
    for n in range(1, len(faults) + 1):
        yield from combinations(faults, n)


def outcomes(schedule, faults):
    """Batch a witness with every nonempty proper subset in each phase."""
    cases = []
    for subset in subsets(faults):
        hits, m = combine(subset)
        cases.append((vertices(schedule.geom, hits), m))
    bit = 1 << (len(cases) - 1)
    phases = []
    for phase in range(schedule.period):
        wrong, ca = batch(schedule, cases, phase)
        leftover, signals = ca.residual()
        if leftover or signals:
            raise AssertionError("residual fields after cleanout")
        output = sum(1 << k for k, b in enumerate(ca.output) if b & bit)
        phases.append(
            {
                "phase": phase,
                "output": output,
                "wrong_accepted": bool(wrong & bit & ~ca.rejected),
                "rejected": bool(ca.rejected & bit),
                "received": bool(ca.received & bit),
                "deepest_level": max(
                    (k for k, b in enumerate(ca.reached) if b & bit), default=-1
                ),
                "proper_subset_failures": (
                    (wrong | ca.rejected) & (bit - 1)
                ).bit_count(),
            }
        )
    return {
        "timers": list(schedule.timers),
        "nonempty_proper_subsets": len(cases) - 1,
        "phases": phases,
    }


def minimize(schedule, faults):
    """Find a smallest failing subset within the inspected sample window."""
    choices = list(subsets(faults))
    cases = []
    for choice in choices:
        hits, m = combine(choice)
        cases.append((vertices(schedule.geom, hits), m))
    failed = 0
    for phase in range(schedule.period):
        wrong, ca = batch(schedule, cases, phase)
        failed |= wrong | ca.rejected
    if not failed:
        raise AssertionError("sample window did not reproduce a failure")
    return choices[(failed & -failed).bit_length() - 1]


def split(circuit, first, last):
    """Expand only whole two-comparison iterations around these gates."""
    ticks = 0
    for pos, op in enumerate(circuit):
        if isinstance(op, stim.CircuitRepeatBlock):
            body = op.body_copy()
            if body.num_ticks != 12:
                raise ValueError("expected a two-comparison repeated body")
            stop = ticks + 12 * op.repeat_count
            if ticks <= first * 6 and (last + 1) * 6 <= stop:
                start = (first * 6 - ticks) // 12
                end = ((last + 1) * 6 - ticks + 11) // 12
                return (
                    circuit[:pos] + body * start,
                    (body * (end - start)).flattened(),
                    body * (op.repeat_count - end) + circuit[pos + 1 :],
                )
            ticks = stop
        elif op.name == "TICK":
            ticks += 1
    raise ValueError("expected an interval inside a repeated body")


def _effects(sim, shot):
    """Read the raw detector numbers and the ten-bit physical sign."""
    hits = np.flatnonzero(sim.get_detector_flips(instance_index=shot)).tolist()
    mask = sum(
        1 << k
        for k in np.flatnonzero(sim.get_observable_flips(instance_index=shot)).tolist()
    )
    return hits, mask


def sampled_channels(parts, shot, n_qubits, seed):
    """Replay the actual random stream and observe each noisy instruction.

    Measuring a Pauli in the frame produces the incoming anticommutation
    bit XOR the classical readout flip. At other noise channels the frame
    difference itself is the error. A two-qubit channel stays intact even
    if just one target changed.
    """
    before, mid, after = parts
    sim = stim.FlipSimulator(batch_size=SHOTS, seed=seed, num_qubits=n_qubits)
    sim.do(before)
    tick = before.num_ticks - 1
    found = []
    for index, op in enumerate(mid):
        if op.name == "TICK":
            tick += 1
        if not op.gate_args_copy() or op.name == "OBSERVABLE_INCLUDE":
            sim.do(op)
            continue
        old = sim.peek_pauli_flips(instance_index=shot)
        sim.do(op)
        wires = [q.value for q in op.targets_copy()]
        if op.name in ("M", "MX"):
            anti = (1, 2) if op.name == "M" else (2, 3)
            errors = {}
            for i, q in enumerate(wires):
                measured = sim.get_measurement_flips(
                    record_index=i - len(wires), instance_index=shot
                )
                if measured != (old[q] in anti):
                    errors[q] = "X" if op.name == "M" else "Z"
        elif op.name in ("X_ERROR", "Z_ERROR", "DEPOLARIZE1", "DEPOLARIZE2"):
            change = old * sim.peek_pauli_flips(instance_index=shot)
            errors = {q: "IXYZ"[change[q]] for q in change.pauli_indices()}
        else:
            raise ValueError(f"unexpected parameterized instruction {op.name}")
        width = 2 if op.name == "DEPOLARIZE2" else 1
        while errors:
            offset = wires.index(next(iter(errors))) // width * width
            targets = wires[offset : offset + width]
            found.append(
                {
                    "tick": tick // 6,
                    "layer": tick % 6,
                    "instruction": index,
                    "channel": op.name,
                    "qubits": targets,
                    "pauli": "".join(errors.pop(q, "I") for q in targets),
                }
            )
    sim.do(after)
    return found, _effects(sim, shot)


def isolate(parts, faults, run, geom):
    """Propagate each sampled channel through the complete ideal circuit.

    One deterministic Pauli per lane. For a read error insert the
    anticommuting Pauli immediately before the ideal measurement.
    """
    before, mid, after = parts
    sim = stim.FlipSimulator(
        batch_size=len(faults),
        disable_stabilizer_randomization=True,
        num_qubits=run.circuit.num_qubits,
    )
    sim.do(before.without_noise())
    tick = before.num_ticks - 1
    applied = 0
    for index, op in enumerate(mid):
        if op.name == "TICK":
            tick += 1
        for lane, fault in enumerate(faults):
            if index != fault["instruction"]:
                continue
            targets = [q.value for q in op.targets_copy()]
            width = 2 if op.name == "DEPOLARIZE2" else 1
            if (
                op.name != fault["channel"]
                or divmod(tick, 6) != (fault["tick"], fault["layer"])
                or not any(
                    targets[i : i + width] == fault["qubits"]
                    for i in range(0, len(targets), width)
                )
            ):
                raise ValueError("physical channel changed")
            applied += 1
            for q, pauli in zip(fault["qubits"], fault["pauli"], strict=True):
                sim.set_pauli_flip(pauli, qubit_index=q, instance_index=lane)
        if op.name in ("X_ERROR", "Z_ERROR", "DEPOLARIZE2", "DEPOLARIZE1"):
            continue
        if op.name in ("M", "MX"):
            op = stim.CircuitInstruction(op.name, op.targets_copy())
        sim.do(op)
    if applied != len(faults):
        raise ValueError("missing physical channel")
    sim.do(after.without_noise())
    records = []
    for lane, fault in enumerate(faults):
        detectors, truth = _effects(sim, lane)
        addresses = [geom.vertex(*run.position(i)) for i in detectors]
        hits = [[geom.time[q], *geom.site[q]] for q in addresses]
        if vertices(geom, hits) != addresses:
            raise ValueError("detector coordinate mismatch")
        records.append(
            {**fault, "stim_detectors": detectors, "hits": hits, "truth": truth}
        )
    return records


def extract(d, *, layout=None):
    """Recover the actual sampled channels before minimizing by deletion."""
    calendar = Calendar(d, rotate=False)
    fixed = calendar.schedule()
    rotated = Calendar(d, rotate=True).schedule()
    run = compile_walk(d, calendar.windows(), p=P, idle=P / 10, layout=layout)
    g = fixed.geom
    chosen = {shot for shot, _, _ in WINDOWS[d]}
    original = {
        i: sample for i, sample in enumerate(run.sample(g, SHOTS, SEED)) if i in chosen
    }
    for shot, lo, hi in WINDOWS[d]:
        parts = split(run.circuit, lo, hi)
        faults, (detectors, truth) = sampled_channels(
            parts, shot, run.circuit.num_qubits, SEED
        )
        full = [g.vertex(*run.position(i)) for i in detectors]
        if (full, truth) != original[shot]:
            raise ValueError(
                "seeded flip simulator failed to reproduce the full sample"
            )
        records = isolate(parts, faults, run, g)
        core = minimize(fixed, records)
        hits, mask = combine(core)
        begin = parts[0].num_ticks // 6
        yield {
            "d": d,
            "shot": shot,
            "sample_truth": truth,
            "sample_hits": len(full),
            "window_start": begin,
            "window_stop": begin + parts[1].num_ticks // 6,
            "sampled_channels_in_window": len(records),
            "faults": list(core),
            "hits": hits,
            "truth": mask,
            "fixed": outcomes(fixed, core),
            "rotated": outcomes(rotated, core),
        }


def experiment(*, layouts=None):
    return {
        "stim": stim.__version__,
        "seed": SEED,
        "shots": SHOTS,
        "p": P,
        "idle": P / 10,
        "cases": [
            row
            for d in WINDOWS
            for row in extract(d, layout=None if layouts is None else layouts[d])
        ],
    }


def replay(data, *, layouts=None):
    """Check recorded physical positions, detector signatures and logical signs."""
    for d in sorted({row["d"] for row in data["cases"]}):
        cal = Calendar(d, rotate=False)
        fixed = cal.schedule()
        rotated = Calendar(d, rotate=True).schedule()
        run = compile_walk(
            d,
            cal.windows(),
            p=data["p"],
            idle=data["idle"],
            layout=None if layouts is None else layouts[d],
        )
        for row in data["cases"]:
            if row["d"] != d:
                continue
            parts = split(run.circuit, row["window_start"], row["window_stop"] - 1)
            faults = isolate(parts, row["faults"], run, fixed.geom)
            if (
                faults != row["faults"]
                or combine(faults) != (row["hits"], row["truth"])
                or outcomes(fixed, faults) != row["fixed"]
                or outcomes(rotated, faults) != row["rotated"]
            ):
                raise ValueError(f"replay mismatch at d={d}, shot {row['shot']}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay", type=argparse.FileType("r"))
    args = parser.parse_args()
    if args.replay:
        data = json.load(args.replay)
        replay(data)
        print(f"Verified {len(data['cases'])} physical witnesses")
    else:
        print(json.dumps(experiment(), indent=2))
