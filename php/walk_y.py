"""Test the handoff from a fixed Y preparation to the walking surface code.

With requirements-walk.txt installed, run from the repository root

    curl -fL https://zenodo.org/api/records/7487893/files/circuits.zip/content -o /tmp/gidney-y.zip
    python -m php.walk_y /tmp/gidney-y.zip --distances 3 5 7 9 --rounds 2

Input by Craig Gidney, "Inplace Access to the Surface Code Y Basis",
https://doi.org/10.5281/zenodo.7487893 (CC BY 4.0,
https://creativecommons.org/licenses/by/4.0/). The archive stays external.
We strip noise, keep only the preparation, transform coordinates, finish
local basis changes, replace the observable and append walking rounds.

The final joint Pauli measurements are ideal probes. This tests signed
flows and detector bookkeeping, leaving circuit distance, noisy decoding
and simultaneous operation on a populated tape to separate experiments.
"""

import argparse
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import stim

from .walk_circuit import checks, emit_round, logical_sites, step


_SHA256 = "2ded3a58aae29c209a19d539ae7be85659b503f48e899c60449e3336d17596ce"


def _prepare(archive, d):
    if d not in range(3, 18, 2):
        raise ValueError("The archive covers odd distances 3 through 17")
    name = f"r={d},d={d},p=0.003,noise=SI1000,b=Y,rb={d//2},q={2*d*d+d-2}.stim"
    source = stim.Circuit(archive.read(name).decode()).without_noise().flattened()
    # End on the transition's measurements. Its original observable uses
    # the author's logical representative, so solve afresh for ours below.
    cut = next(i for i, op in enumerate(source) if op.name == "OBSERVABLE_INCLUDE")
    c = stim.Circuit()
    ids, hadamards = {}, []
    for op in source[:cut]:
        if op.name not in ("QUBIT_COORDS", "DETECTOR"):
            c.append(op)
            continue
        x, y, *rest = op.gate_args_copy()
        site = int(2*x+1), int(2*d-1-2*y)
        c.append(op.name, op.targets_copy(), [*site, *rest])
        if op.name == "QUBIT_COORDS":
            q = op.targets_copy()[0].value
            ids[site] = q
            # CZ compilation leaves some data in locally rotated axes.
            # This pattern is specific to this pinned archive and cut.
            if x.is_integer() and (x == 0 or ((x+y) % 2 and y != d-1)):
                hadamards.append(q)
    c.append("TICK")
    c.append("H", hadamards)
    return c, ids


def _operators(d, t, ids):
    def pauli(basis, support):
        p = stim.PauliString(len(ids))
        for q in support:
            p[ids[q]] = basis
        return p

    stabilizers = {q: pauli(b, s) for q, (b, s) in checks(d, t).items()}
    x, z = (pauli(b, logical_sites(d, b, t)) for b in "XZ")
    return stabilizers, 1j*x*z


def _check_boundary(c, operators, previous, y_sign):
    stabilizers, y = operators
    flows = [stim.Flow(output=p, measurements=sorted(previous[q]))
             for q, p in stabilizers.items()]
    flows.append(stim.Flow(output=y, measurements=sorted(y_sign)))
    if not c.has_all_flows(flows):
        raise ValueError("A signed stabilizer or logical Y flow failed")


def _read_pauli(c, p):
    targets = []
    for i, b in enumerate(p):
        if b:
            targets.extend([stim.target_pauli(i, b), stim.target_combiner()])
    c.append("MPP", targets[:-1])
    return c.num_measurements - 1


def _check_complete(c):
    c.detector_error_model()  # Reject nondeterministic detectors or observables.
    # Verify independence as well as counting the deterministic parities.
    pivots = {}
    n = 0
    for op in c:
        n += op.num_measurements
        if op.name not in ("DETECTOR", "OBSERVABLE_INCLUDE"):
            continue
        row = 0
        for m in op.targets_copy():
            row ^= 1 << (n + m.value)
        while row and row.bit_length() in pivots:
            row ^= pivots[row.bit_length()]
        if not row:
            raise ValueError("Redundant detector or observable")
        pivots[row.bit_length()] = row
    if len(pivots) != c.count_determined_measurements():
        raise ValueError("Incomplete detector basis")


def _launch(archive, d):
    c, ids = _prepare(archive, d)
    operators = _operators(d, 0, ids)
    stabilizers, y = operators
    # Restrict the solve to the transition, avoiding arbitrary combinations
    # with earlier detectors. All signs then use only transition records.
    start = max(i for i, op in enumerate(c) if op.name == "R")
    offset = c[:start].num_measurements
    solutions = c[start:].solve_flow_measurements(
        [stim.Flow(output=p) for p in [*stabilizers.values(), y]])
    if None in solutions:
        raise ValueError("No transition-local solution for this cut")
    signs = [{offset+i for i in s} for s in solutions]
    previous = dict(zip(stabilizers, signs[:-1]))
    y_sign = signs[-1]
    _check_boundary(c, operators, previous, y_sign)
    return c, ids, previous, y_sign


def experiment(archive, distance, rounds=2):
    """Return a checked Stim circuit and the launch sign record counts."""
    if rounds < 0:
        raise ValueError("Walking rounds must be nonnegative")
    d = distance
    c, ids, previous, y_sign = _launch(archive, d)
    sizes = max(map(len, previous.values())), len(y_sign)

    def record(indices):
        return [stim.target_rec(i-c.num_measurements) for i in sorted(indices)]

    for t in range(rounds):
        a = step(d, t)
        for site in sorted(a.reset):
            if site not in ids:
                ids[site] = len(ids)
                c.append("QUBIT_COORDS", [ids[site]], site)
        m = emit_round(c, ids, a)
        for q, before in previous.items():
            parity = before ^ {m[v] for v in a.contract[q]}
            c.append("DETECTOR", record(parity), [*q, d//2+2+t])
        previous = {q: {m[v] for v in sites} for q, sites in a.expand.items()}
        for b in "XZ":
            y_sign ^= {m[v] for v in a.observable[b]}
        operators = _operators(d, t+1, ids)
        _check_boundary(c, operators, previous, y_sign)

    c.append("TICK")
    stabilizers, y = operators
    for q, p in stabilizers.items():
        parity = previous[q] ^ {_read_pauli(c, p)}
        c.append("DETECTOR", record(parity), [*q, d//2+2+rounds])
    parity = y_sign ^ {_read_pauli(c, y)}
    c.append("OBSERVABLE_INCLUDE", record(parity), 0)
    _check_complete(c)
    return c, sizes


def read_archive(path):
    data = Path(path).read_bytes()
    if sha256(data).hexdigest() != _SHA256:
        raise ValueError("Expected circuits.zip from Zenodo record 7487893")
    return BytesIO(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--distances", nargs="+", type=int, default=[3, 5, 7, 9])
    parser.add_argument("--rounds", type=int, default=2)
    args = parser.parse_args()
    with ZipFile(read_archive(args.archive)) as archive:
        for d in args.distances:
            c, (width, weight) = experiment(archive, d, args.rounds)
            print(f"d={d}  signed flows OK at launch and after each of {args.rounds} steps"
                  f"  launch records per check ≤{width}, Y={weight}"
                  f"  independent parities={c.num_detectors} detectors + 1 observable")


if __name__ == "__main__":
    main()
