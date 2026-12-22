"""Load the installed station or regenerate it from a trusted, pinned checkout."""
import argparse
from dataclasses import dataclass
from functools import lru_cache
import hashlib
from pathlib import Path
import sys

import stim

from .walk_lake_cultivation import D, FILES, REFERENCE, checks, open_face, position, station

ROM = Path(__file__).with_name("msc_ls_d7.stim")


@dataclass(frozen=True)
class Installation:
    body: stim.Circuit
    coords: dict
    detectors: tuple
    x: tuple
    z: tuple
    face: tuple


def generate(root):
    src = root.resolve() / "src"
    for name, digest in FILES.items():
        if hashlib.sha256((src / name).read_text().rstrip().encode()).hexdigest() != digest:
            raise ValueError(f"unexpected {name}, check out {REFERENCE}")
    sys.path.insert(0, str(src))
    import lattice_surgery_complementary_gap as ref
    full, coords = station(ref, "Y")
    body, _, both = open_face(full, coords)
    masks = []
    for basis in "ZX":  # the sign of logical Z determines the X correction
        probe, mapping = station(ref, basis)
        short, _, terms = open_face(probe, mapping)
        offset = body.num_measurements - short.num_measurements
        masks.append([v + offset for v in terms])
    if sorted(sum(masks, [])) != sorted(both):
        raise ValueError("inconsistent transfer signs")
    used = {t.value for op in body if op.name != "QUBIT_COORDS"
            for t in op.targets_copy() if t.is_qubit_target}
    out = stim.Circuit()
    for q in sorted(used):
        out.append("QUBIT_COORDS", [q], coords[q])
    for op in body:
        if op.name != "QUBIT_COORDS":
            out.append(op)
    for k, terms in enumerate(masks):
        out.append("OBSERVABLE_INCLUDE", [stim.target_rec(v-body.num_measurements) for v in terms], k)
    return (f"# Adapted from yutakahirano/msc-ls {REFERENCE}, Apache-2.0.\n"
            "# See NOTICE.md and docs/msc-ls-LICENSE.txt. Removed terminal tests, pruned\n"
            "# coordinates and separated the X and Z byproducts. S_DAG/S mark T/T_DAG.\n"
            + str(out) + "\n")


@lru_cache(None)
def installed():
    c = stim.Circuit.from_file(str(ROM))
    coords = {i: tuple(map(int, xy)) for i, xy in c.get_final_qubit_coordinates().items()}
    body = c[:-2]
    n = 0
    detectors = []
    for op in body:
        if op.name in ("M", "MX"):
            n += len(op.targets_copy())
        elif op.name == "DETECTOR":
            detectors.append(tuple(n + t.value for t in op.targets_copy()))
    signs = [tuple(n + t.value for t in op.targets_copy()) for op in c[-2:]]
    # The last 48 measurements are the last real surface check extraction.
    ids = [t.value for op in body if op.name in ("M", "MX") for t in op.targets_copy()]
    face = {position(coords[i]): k for k, i in enumerate(ids) if k >= n-len(checks(D))}
    if (n != 304 or len(detectors) != 269 or set(face) != set(checks(D))
            or len(signs) != 2 or any(len(v) != 3 for v in signs)):
        raise ValueError("station interface changed")
    return Installation(body, coords, tuple(detectors), *signs, tuple(face[q] for q in sorted(face)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    text = generate(args.reference)
    if args.check:
        if text != ROM.read_text():
            raise SystemExit("installed station differs from the pinned generator")
    else:
        ROM.write_text(text)
    installed()
