"""Local circuit templates for a stack of synchronized walking rings.

The cache contains geometry, noisy gate text and local incidence, never
sampled outcomes. Coordinates at the ports are doubled physical positions.
"""

from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import re
from tempfile import NamedTemporaryFile

import numpy as np
import stim

from .walk_box_decoder import Boxes
from .walk_incidence import ordered_signatures, probe_components
from .walk_port_rank import layout
from .walk_stream_channels import Book, _ordered
from .walk_stream_check import Edge
from .walk_teleport_factory import _cache_dir, _geometry, _physical, cached_book


@dataclass
class Part:
    name: str
    rows: int
    pos: list
    inputs: tuple
    outputs: tuple
    edges: list
    pages: Book
    text: str = ""

    def __post_init__(self):
        for centers, start, t in (
            (self.inputs, 0, 0),
            (self.outputs, len(self.pos) - len(self.outputs), self.rows),
        ):
            if len(centers) != len(set(centers)):
                raise ValueError("duplicate check center")
            for i, (x, y) in enumerate(centers, start):
                if self.pos[i] != (t, x // 2, y // 2):
                    raise ValueError(f"bad {self.name} check order at {self.pos[i]}")
        self.adj = Boxes(self.pos, self.edges).adj


def _custom(d, name):
    if name == "CX":
        from .walk_address_noise import Job
        from .walk_circuit import checks

        job = Job(d, [("CX", 0, 4)])
        job.rows = 14 * (d + 1)
        job.inputs = job.outputs = tuple(
            sorted(q for i in range(5) for q in checks(d, offset=i * (2 * d + 2)))
        )
        # Job.pos already includes the padded decoder bin map at d=5.
        # Undo it here so the joint decoder aligns every template once.
        if job.period != job.rows // 2:
            old = job.rows // 2
            inverse = {x * job.period // old: x for x in range(old)}
            job.pos = [(t, inverse[x], y) for t, x, y in job.pos]
        return job
    if name == "PORT":
        from .walk_pair_port import build

        return build(d)
    from .walk_pair_consumer import build

    return build(d, int(name == "FIX1"))


def _path(d, name):
    root = Path(__file__).resolve().parent
    h = sha256(_cache_dir().name.encode())
    suffix = {
        "CX": "address_noise",
        "PORT": "pair_port",
        "FIX0": "pair_consumer",
        "FIX1": "pair_consumer",
    }[name]
    for part in ("pair_parts", suffix, "teleport_circuit", "teleport_noise"):
        h.update((root / f"walk_{part}.py").read_bytes())
    return root.parent / "build" / "pair" / f"{name}-{d}-{h.hexdigest()[:12]}.npz"


def _write(d, name, path):
    c = _custom(d, name)
    physical = c.annotated(0.001)
    graph = (
        c.elementary()
        if name.startswith("FIX")
        else probe_components(physical.without_noise(), c.live, d, 6 * c.rows)[0]
    )
    edges = []
    for hits, mask in ordered_signatures(graph):
        if not hits:
            raise ValueError(f"silent {name} elementary fault {mask}")
        edges.append((hits[0], hits[-1], mask))
    pages = Book(len(c.pos), _ordered(physical))
    if physical.num_detectors != len(c.pos) or physical.num_observables > 14:
        raise ValueError("bad template layout")
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as fp:
        np.savez_compressed(
            fp,
            rows=c.rows,
            pos=np.asarray(c.pos, dtype=np.int32),
            inputs=c.inputs,
            outputs=c.outputs,
            edges=np.asarray(edges, dtype=np.int32),
            offsets=np.asarray(pages.offsets, dtype=np.uint32),
            data=np.frombuffer(pages.data, dtype=np.uint8),
            circuit=np.frombuffer(str(physical).encode(), dtype=np.uint8),
        )
    Path(fp.name).replace(path)


@lru_cache(maxsize=36)
def part(d, name):
    if name in ("CX", "PORT", "FIX0", "FIX1"):
        path = _path(d, name)
        if not path.exists():
            _write(d, name, path)
        with np.load(path, allow_pickle=False) as data:
            pages = Book(0, ())
            pages.offsets.extend(data["offsets"][1:].tolist())
            pages.data = bytearray(data["data"])
            edges = [Edge((a,) if a == b else (a, b), m) for a, b, m in data["edges"].tolist()]
            return Part(
                name,
                int(data["rows"]),
                list(map(tuple, data["pos"].tolist())),
                tuple(map(tuple, data["inputs"].tolist())),
                tuple(map(tuple, data["outputs"].tolist())),
                edges,
                pages,
                data["circuit"].tobytes().decode(),
            )
    pos, edges, rows, _, _ = _geometry(d, name)
    inputs, outputs, _ = layout(d, name)
    return Part(name, rows, pos, tuple(inputs), tuple(outputs), edges, cached_book(d, name))


@lru_cache(maxsize=42)
def noisy(d, name, p):
    if not 0 <= p < 0.1:
        raise ValueError("expected active error probability in [0,.1)")
    piece = part(d, name)
    if not piece.text:
        return _physical(d, name, p)

    def rate(m):
        return f"({p if m[1] == '0.001' else p / 10})"

    c = stim.Circuit(re.sub(r"\((0\.001|0\.0001)\)", rate, piece.text))
    return c if p else c.without_noise()
