"""Four-fault audit of the mixed-basis consumer and both legal incoming joins.

Run python -m php.walk_pair_fix_distance. No CSS or graphlike projection
is made. We test every undecomposed one-slot signature, even allowing
incompatible faults at the same slot in a sum. An empty syndrome with
nonzero sign would witness a potential failure. Passing excludes any such
sum of at most four terms, hence a wrong two-term repair of two actual faults.

Take a smallest counterexample. Its rows are connected by shared hits,
since otherwise one component is a smaller silent counterexample. A single
row must be invisible. Two rows must coincide in support. Three rows
split into an adjacent pair and a single. Four rows either split into
two adjacent pairs, or form a star. In each split the two sides have
equal nonempty syndrome and unequal signs. In a star, three disjoint
leaves partition the center. Its arity is at most four, so at least two
leaves are singletons. These cases exhaust the native search.
"""

import ctypes as ct
from functools import lru_cache
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
import stim

from .walk_pair_audit import _sign, _wires
from .walk_pair_graph import Tape
from .walk_pair_parts import noisy, part


@lru_cache(maxsize=1)
def _checker():
    source = Path(__file__).with_suffix(".cpp")
    with TemporaryDirectory() as root:
        path = Path(root) / "check.so"
        subprocess.run(
            ["c++", "-std=c++17", "-O3", "-shared", "-fPIC", str(source), "-o", str(path)],
            check=True,
        )
        fn = ct.CDLL(str(path)).check_four
    fn.argtypes = [ct.c_int, ct.c_int, ct.c_void_p, ct.c_void_p, ct.c_void_p]
    fn.restype = ct.c_int
    return fn


def check(n, rows):
    """Rows are sorted hits padded with -1 to length four, then a sign mask."""
    rows = np.ascontiguousarray(rows, dtype=np.int32)
    if rows.ndim != 2 or rows.shape[1] != 5:
        raise ValueError("bad row width")
    hidden = np.flatnonzero(rows[:, 0] < 0)
    for i in hidden:
        if np.any(rows[i, :4] != -1):
            raise ValueError("malformed empty support")
        if rows[i, 4]:
            return dict(witness=[int(i)])
    if len(hidden):
        raise ValueError("remove the trivial all-zero signature")
    witness = np.full(4, -1, dtype=np.int32)
    counts = np.zeros(2, dtype=np.uint64)
    status = _checker()(n, len(rows), rows.ctypes.data, witness.ctypes.data, counts.ctypes.data)
    if status < 0:
        raise ValueError("malformed physical support")
    if status:
        ids = [int(i) for i in witness if i >= 0]
        odd = set()
        label = 0
        for i in ids:
            odd.symmetric_difference_update(v for v in rows[i, :4] if v >= 0)
            label ^= rows[i, 4]
        if odd or not label:
            raise ValueError("fingerprint collision or invalid search witness")
        return dict(witness=ids)
    return dict(lower_bound=5, adjacent_pairs=int(counts[0]), star_tests=int(counts[1]))


@lru_cache(maxsize=5)
def _physical(d, name):
    """Read Stim directly, retaining even zero-endpoint signatures."""
    c = noisy(d, name, 0.001)
    expected = 2 if name == "PORT" else 11 if name.startswith("FIX") else 10
    if c.num_observables != expected or c.num_detectors != len(part(d, name).pos):
        raise ValueError("wrong physical interface")
    dem = c.detector_error_model(decompose_errors=False).flattened()
    rows = np.full((dem.num_errors, 5), -1, dtype=np.int32)
    i = 0
    for op in dem:
        if op.type in ("detector", "logical_observable"):
            continue
        if op.type != "error":
            raise ValueError("unexpected DEM instruction")
        hits, mask = [], 0
        for t in op.targets_copy():
            if t.is_relative_detector_id():
                hits.append(t.val)
            elif t.is_logical_observable_id():
                mask ^= 1 << t.val
            else:
                raise ValueError("decomposed physical row")
        if len(hits) > 4:
            raise ValueError("arity above four")
        rows[i, : len(hits)] = sorted(hits)
        rows[i, 4] = mask
        i += 1
    if i != dem.num_errors:
        raise ValueError("wrong mechanism count")
    return rows


def _verify_interface(d, tape, gate, install):
    """Compare check supports and the binary Pauli transfer at the six inputs.

    The carrier of an X and Z factor is one Y. Global phases do not
    affect Pauli fault signs. Ideal phases are checked by Consumer.verify.
    """
    sources = [noisy(d, b.piece.name, 0.001) for b in tape.blocks]
    port, computer, tail = sources
    if gate == "CX":
        wires = _wires(d, *sources)
    elif gate == "WAIT":
        # WAIT and FIX use the same local numbering. Move the delivered
        # patch back into the computer strip in the PORT numbering.
        shift = 2 * (2 * d + 2) * 7 * (d + 1)
        wires = (
            range(-shift, port.num_qubits - shift),
            range(computer.num_qubits),
            range(tail.num_qubits),
        )
    else:
        raise ValueError("unknown predecessor")

    def pauli(group, wire):
        result = set()
        for t in group:
            if t.is_combiner:
                continue
            if not (t.is_x_target or t.is_z_target or t.is_y_target):
                raise ValueError("bad probe")
            if not t.is_z_target:
                result.symmetric_difference_update([(wire[t.value], "X")])
            if not t.is_x_target:
                result.symmetric_difference_update([(wire[t.value], "Z")])
        return result

    checks, signs = {}, [set() for _ in range(11)]
    for i, (wire, c) in enumerate(zip(wires, sources, strict=True)):
        before = i != 2
        block = tape.blocks[i].piece
        probes = [op for op in c if op.name == "MPP"]
        if len(probes) != 2:
            raise ValueError("bad physical cut probes")
        groups = probes[-1 if before else 0].target_groups()
        start = len(block.pos) - len(block.outputs) if before else 0
        for j, group in enumerate(groups, start):
            address = tape.address(i, j)
            if before:
                checks[address] = pauli(group, wire)
            elif checks.pop(address) != pauli(group, wire):
                raise ValueError("different check supports")
        tick = 0
        for op in c:
            if op.name == "TICK":
                tick += 1
            if op.name != "OBSERVABLE_INCLUDE" or bool(tick) != before:
                continue
            targets = op.targets_copy()
            if targets[0].is_measurement_record_target:
                continue
            label = _sign(i, 1 << int(op.gate_args_copy()[0]), install)
            support = pauli(targets, wire)
            for bit in range(11):
                if label >> bit & 1:
                    signs[bit] ^= support
    if checks or any(signs):
        raise ValueError("check or transported logical support mismatch")


def _join(d, gate, install):
    names = ("PORT", gate, f"FIX{install}")
    tape = Tape(d)
    n = 0
    groups = []
    start = part(d, gate).rows
    for i, name in enumerate(names):
        piece = part(d, name)
        tape.add(piece, start if i == 2 else 0, ((), 0), compute=i != 0)
        rows = _physical(d, name).copy()
        lookup = np.array([_sign(i, m, install) for m in range(2048)], dtype=np.int32)
        rows[:, 4] = lookup[rows[:, 4]]
        if i < 2:
            ids = np.arange(n, n + len(piece.pos), dtype=np.int32)
            n += len(piece.pos)
            groups.append(ids)
        else:
            if len(tape.next) != 6 * (d * d - 1):
                raise ValueError("incomplete consumer handoff")
            _verify_interface(d, tape, gate, install)
            ids = np.empty(len(piece.pos), dtype=np.int32)
            for j in range(len(piece.inputs)):
                b, old = tape.address(i, j)
                ids[j] = groups[b][old]
            k = len(piece.pos) - len(piece.inputs)
            ids[len(piece.inputs) :] = np.arange(n, n + k, dtype=np.int32)
            n += k
        # Sort again after the remap, preserving -1 padding on the right.
        hits = rows[:, :4]
        hits[:] = np.where(hits < 0, n, ids[hits])
        hits.sort(axis=1)
        hits[hits == n] = -1
        yield n, rows


def audit(d, install, gate=None):
    name = f"FIX{install}"
    if gate is None:
        n = len(part(d, name).pos)
        rows = _physical(d, name)
    else:
        pieces = list(_join(d, gate, install))
        n = pieces[-1][0]
        rows = np.vstack([r for _, r in pieces])
        name = f"(PORT+{gate})->{name}"
    counts = np.bincount(np.count_nonzero(rows[:, :4] >= 0, axis=1), minlength=5)
    result = check(n, rows)
    if "witness" in result:
        result["signed_rows"] = rows[result["witness"]].tolist()
    return dict(
        template=name,
        detectors=n,
        shared_checks=6 * (d * d - 1) if gate else 0,
        signatures=len(rows),
        arity_counts=counts.tolist(),
        **result,
    )


def main():
    data = dict(d=7, stim=stim.__version__, p=0.001, signs=11, max_terms=4, audits=[])
    for j in (0, 1):
        for gate in (None, "CX", "WAIT"):
            out = audit(7, j, gate)
            data["audits"].append(out)
            print(out, flush=True)
    path = Path(__file__).resolve().parents[1] / "docs" / "walk-pair-fix-distance.json"
    path.write_text(json.dumps(data, indent=2) + "\n")


if __name__ == "__main__":
    main()
