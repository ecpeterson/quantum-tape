"""Fixed Y station for one empty slot and its downstream guard.

The masks adapt Craig Gidney's "Inplace Access to the Surface Code Y
Basis" data at https://doi.org/10.5281/zenodo.7487893 (CC BY 4.0,
https://creativecommons.org/licenses/by/4.0/). Regenerate with

    python -m php.walk_source /tmp/gidney-y.zip

See walk_y.py for the archive retrieval command. Distances above seven
use the local rule in walk_y_scaling derived from the five and seven
masks. Neither path needs external data or Stim for playback.
Each elementary layer is synchronous with
one of the six physical gate layers of a walking round.
The three bundled schedules share the same time structure. Run the
ten-tick startup once, repeat the ten-tick ordinary mask floor(d/2)
times, then finish with a thirteen-tick transition.

Clearance for five occupied top slots on a seven-slot ring of pitch P:
during the last P rounds before alignment the moving drive starts at
6P + u modulo 7P, with 0 <= u < P. Slots 1 through 4 lie entirely left
of 5P (rightmost site 3P + u + P - 2). Slot 0 starts at or beyond 6P
and any wrapped part lands below P. The station uses [5P, 6P - 2]. Its
final square is exactly the input of slot 5 at alignment. The sixth
slot, numbered 5, and the downstream guard, numbered 6, must be empty.
"""
from dataclasses import dataclass
from functools import lru_cache
import json
from pathlib import Path
from zipfile import ZipFile

from .walk_circuit import Site, Support


_PATH = Path(__file__).with_name("web") / "y_launch.json"


@dataclass(frozen=True)
class Source:
    """Launch masks in local coordinates. All record IDs count source M gates only.

    Each detector is (expected XOR, indices). The sign of logical Y is
    (-1)**XOR(sign). Checks maps outgoing centers to their sign terms.
    """

    layers: tuple
    sign: tuple[int, ...]
    checks: dict[Site, tuple[int, ...]]
    detectors: tuple[tuple[int, tuple[int, ...]], ...]
    num_measurements: int
    footprint: Support


@lru_cache(maxsize=6)
def source(d):
    """Left-pad a fixed launch to one full pitch of elementary ticks."""
    if not isinstance(d, int) or d < 3 or d % 2 != 1:
        raise ValueError("need odd d >= 3")
    if d > 7:
        # The local rule bootstraps from source(5) and source(7).
        from .walk_y_scaling import launch
        return launch(d)
    item = json.loads(_PATH.read_text())[str(d)]
    sites = list(map(tuple, item["sites"]))
    layers = []
    startup, repeat, finish = item["layers"]
    for groups in startup + repeat*(d//2) + finish:
        layer = []
        for op, *ids in groups:
            n = 2 if op == "CZ" else 1
            for j in range(0, len(ids), n):
                layer.append((op, *(sites[i] for i in ids[j:j+n])))
        layers.append(tuple(layer))
    pad = 6*(2*d+2)-len(layers)
    if pad < 0:
        raise ValueError("the source runs past the departure of its slot")
    first, common, last = item["detectors"]
    repeated = [(s, [i + k*(d*d-1) for i in terms])
                for k in range(d//2) for s, terms in common]
    return Source(
        ((),)*pad + tuple(layers), tuple(item["sign"]),
        {(x, y): tuple(terms) for x, y, terms in item["checks"]},
        tuple((s, tuple(terms)) for s, terms in first + repeated + last),
        sum(g[0] == "M" for layer in layers for g in layer), frozenset(sites),
    )


def _compile(archive, d):
    from .walk_y import _launch

    c, ids, checks, sign = _launch(archive, d)
    reference = c.reference_sample()
    layers = [[]]
    detectors = []
    n = 0
    for op in c:
        if op.name == "TICK":
            layers.append([])
        elif op.name == "DETECTOR":
            records = [n+a.value for a in op.targets_copy()]
            expected = sum(int(reference[i]) for i in records) % 2
            detectors.append([expected, records])
        elif op.name != "QUBIT_COORDS":
            if op.name not in ("R", "H", "C_XYZ", "C_ZYX", "SQRT_X", "CZ", "M"):
                raise ValueError(f"unexpected source operation {op}")
            layers[-1].append([op.name, *(q.value for q in op.targets_copy())])
        n += op.num_measurements
    c.detector_error_model()
    startup, repeat, finish = layers[:10], layers[10:20], layers[-13:]
    if startup + repeat*(d//2) + finish != layers:
        raise ValueError("inconsistent Y preparation cycle")
    stride = d*d-1
    first = [item for item in detectors if max(item[1]) < stride]
    common = [item for item in detectors if stride <= max(item[1]) < 2*stride]
    last = [item for item in detectors if max(item[1]) >= (1 + d//2)*stride]
    repeated = [[s, [i + k*stride for i in terms]] for k in range(d//2) for s, terms in common]
    if first + repeated + last != detectors:
        raise ValueError("inconsistent Y detector cycle")
    return dict(sites=sorted(ids, key=ids.get), layers=[startup, repeat, finish],
                detectors=[first, common, last],
                sign=sorted(sign), checks=[[x, y, sorted(ms)] for (x, y), ms in sorted(checks.items())])


def main():
    import argparse
    from .walk_y import read_archive, _SHA256

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive")
    args = parser.parse_args()
    masks = dict(
        author="Craig Gidney",
        title='Data for "Inplace Access to the Surface Code Y Basis"',
        source="https://doi.org/10.5281/zenodo.7487893",
        license="CC BY 4.0 https://creativecommons.org/licenses/by/4.0/",
        archive_sha256=_SHA256,
        changes="Extract noiseless Y preparation prefix, reflect and scale coordinates, "
                "finish local Hadamards, solve new output signs, repack as site-indexed layers.",
    )
    with ZipFile(read_archive(args.archive)) as archive:
        for d in (3, 5, 7):
            masks[str(d)] = _compile(archive, d)
    lines = [json.dumps(k)+":"+json.dumps(v, separators=(',', ':')) for k, v in masks.items()]
    _PATH.write_text("{\n" + ",\n".join(lines) + "\n}\n")


if __name__ == "__main__":
    main()
