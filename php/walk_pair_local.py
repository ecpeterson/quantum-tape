"""All-weight local signed correctability of the two-ring handoff.

Run python -m php.walk_pair_local. A cube refers to *all detector endpoints*
of the chosen columns, before any cancellations. Scan every integer translation
of each cube, keeping time open and the horizontal tape coordinate periodic.
"""

import argparse
import ctypes as ct
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
import stim

from .walk_pair import cx
from .walk_pair_audit import _sign
from .walk_pair_graph import Tape
from .walk_pair_parts import part, noisy


@lru_cache(maxsize=1)
def _checker():
    cpp = Path(__file__).with_suffix(".cpp")
    folder = cpp.parents[1] / "build" / "pair"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"local-{sha256(cpp.read_bytes()).hexdigest()[:16]}.so"
    if not path.exists():
        with TemporaryDirectory(dir=folder) as tmp:
            out = Path(tmp) / path.name
            subprocess.run(
                ["c++", "-std=c++17", "-O3", "-fPIC", "-shared", str(cpp), "-o", str(out)],
                check=True,
            )
            out.replace(path)
    fn = ct.CDLL(str(path)).check_local
    n, p = ct.c_int, ct.c_void_p
    fn.argtypes = [n, n, n, p, n, p, p]
    fn.restype = n
    return fn


@lru_cache(maxsize=6)
def _rows(d, name):
    piece = part(d, name)
    edges = np.array([(min(e.detectors), max(e.detectors), e.label) for e in piece.edges], np.int32)
    elementary = np.full((len(edges), 5), -1, np.int32)
    elementary[:, [0, 1, 4]] = edges
    elementary[edges[:, 0] == edges[:, 1], 1] = -1
    pages = piece.pages
    data = np.frombuffer(pages.data, dtype="<u2").reshape(-1, 4)
    counts = np.diff(np.asarray(pages.offsets)) // pages.entry.size
    anchors = np.repeat(np.arange(len(counts), dtype=np.int32), counts)
    physical = np.full((len(data), 5), -1, np.int32)
    physical[:, :3] = anchors[:, None] - data[:, :3]
    physical[:, 3] = anchors
    physical[:, 4] = data[:, 3]
    physical[:, 1:4][physical[:, :3] == physical[:, 1:4]] = -1
    # The dictionary omits empty syndromes. Any nontrivial one in the
    # undecomposed model must stop the certificate before a spatial test.
    dem = noisy(d, name, 0.001).detector_error_model(decompose_errors=False)
    if dem.num_errors != len(physical):
        raise ValueError(f"unaccounted physical mechanism in {name}")
    return elementary, physical


def assembled(d, gate, install):
    """Joint columns in the five output frames and interpreted ZZ sign."""
    if gate not in ("WAIT", "CX") or install not in (0, 1):
        raise ValueError("bad branch")
    tape = Tape(d)
    lap = 14 * (d + 1)
    names = ["WAIT_OUT", "WAIT", "PORT", gate, f"FIX{install}"]
    for k, name in enumerate(names):
        tape.add(part(d, name), (k // 2) * lap, ((), 0), compute=k in (1, 3, 4))
    if len(tape.ports) != 5 * (d * d - 1):
        raise ValueError("unmatched cut")
    positions, labels, blocks = [], {}, [[], []]
    for k, block in enumerate(tape.blocks):

        def transport(m):
            if k == 0:
                if m & ~33:
                    raise ValueError("unexpected WAIT_OUT frame")
                return _sign(0, (m & 1) | ((m >> 4) & 2), install)
            if k == 1 and gate == "CX":
                m = cx(m)
            return _sign((0, 1, 0, 1, 2)[k], m, install)

        ids = []
        for i in range(len(block.piece.pos)):
            v = tape.address(k, i)
            if v not in labels:
                labels[v] = len(positions)
                positions.append(tape.raw(v))
            ids.append(labels[v])
        ids = np.array(ids + [-1], np.int32)
        for family, rows in zip(blocks, _rows(d, block.piece.name), strict=True):
            mapped = np.empty_like(rows)
            # A shared port permutes ids. Sort before basis elimination.
            mapped[:, :4] = ids[rows[:, :4]]
            mapped[:, :4][mapped[:, :4] < 0] = 2**30
            mapped[:, :4].sort(axis=1)
            mapped[:, :4][mapped[:, :4] == 2**30] = -1
            unique = np.unique(rows[:, 4])
            table = np.zeros(int(unique[-1]) + 1, np.int32)
            for m in unique:
                table[m] = transport(int(m))
            mapped[:, 4] = table[rows[:, 4]]
            family.append(mapped)
    n = sum(map(len, blocks[0]))
    return np.array(positions, np.int32), np.concatenate(blocks[0] + blocks[1]), n


def check(width, side, pos, cols):
    pos = np.ascontiguousarray(pos, np.int32)
    cols = np.ascontiguousarray(cols, np.int32)
    if pos.ndim != 2 or pos.shape[1] != 3 or cols.ndim != 2 or cols.shape[1] != 5:
        raise ValueError("wrong matrix shape")
    output = np.zeros(4, np.int32)
    result = _checker()(
        width, side, len(pos), pos.ctypes.data, len(cols), cols.ctypes.data, output.ctypes.data
    )
    if result < 0:
        raise ValueError("bad cube or column")
    return (None if result else output[:3].tolist()), int(output[3])


def witness(width, side, pos, cols, origin, elementary):
    """Independently reconstruct and check the failed linear combination."""
    delta = pos - origin
    delta[:, 1] %= width
    inside = np.append(((delta >= 0) & (delta < side)).all(axis=1), True)
    subset = np.flatnonzero(inside[cols[:, :4]].all(axis=1))
    basis = {}
    for i in subset:
        *hits, mask = cols[i].tolist()
        row = set(hits) - {-1}
        proof = {int(i)}
        while row:
            k = max(row)
            if k not in basis:
                basis[k] = row, mask, proof
                break
            r, m, p = basis[k]
            row ^= r
            mask ^= m
            proof ^= p
        if not row and mask:
            entries = []
            odd, label = set(), 0
            for j in sorted(proof):
                *vs, w = cols[j].tolist()
                coords = {v: pos[v].tolist() for v in vs if v >= 0}
                odd.symmetric_difference_update(coords)
                label ^= w
                entries.append(
                    dict(family="edge" if j < elementary else "physical", hits=coords, mask=w)
                )
            if odd or label != mask:
                raise ValueError("invalid witness")
            return dict(side=side, origin=origin, mask=mask, columns=entries)
    raise ValueError("reported cube has no silent discrepancy")


def audit(d, gate, install):
    width = 7 * (d + 1)
    pos, cols, n = assembled(d, gate, install)
    tests = []
    for side in range(1, d + 2):
        origin, solves = check(width, side, pos, cols)
        print(d, gate, install, side, solves, origin, flush=True)
        tests.append(dict(side=side, systems=solves))
        if origin is not None:
            return dict(
                d=d,
                gate=gate,
                install=install,
                detectors=len(pos),
                physical=len(cols) - n,
                elementary=n,
                clean_side=side - 1,
                tests=tests,
                obstruction=witness(width, side, pos, cols, origin, n),
            )
    raise ValueError("increase search limit")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--distances", nargs="+", type=int, default=[3, 5, 7])
    p.add_argument(
        "-o", type=Path, default=Path(__file__).resolve().parents[1] / "docs/walk-pair-local.json"
    )
    args = p.parse_args()
    cases = [audit(d, g, j) for d in args.distances for g in ("CX", "WAIT") for j in (0, 1)]
    args.o.write_text(json.dumps(dict(stim=stim.__version__, cases=cases), indent=2) + "\n")
