"""Open factory for a receiver on the walking tape.

Each signed packet is a difference relative to ideal logical measurements.
The arbitrary output is returned *in the frame estimated by the controller*.
Shared check probes cancel before the syndrome reaches the decoder. Neither
PARK nor an ideal terminal readout is inserted at the receiver boundary.
"""

from bisect import bisect_right
from dataclasses import dataclass, replace
from functools import lru_cache
from hashlib import sha256
from math import sqrt
from pathlib import Path
from random import Random
from tempfile import NamedTemporaryFile
import re

import numpy as np
import stim

from .walk_box_decoder import Boxes
from .walk_factory_theory import accept_amplitudes, mass, signature
from .walk_lap import name as lap_name
from .walk_port_rank import layout
from .walk_program import early_y_program
from .walk_stream_channels import Book, _ordered
from .walk_stream_check import Edge
from .walk_stream_inputs import InputSlab, _samples, _template


@lru_cache(maxsize=1)
def _cache_dir():
    """Index generated geometry by the physical generator and Stim version."""
    src = Path(__file__).resolve().parent
    digest = sha256(stim.__version__.encode())
    for path in sorted(src.glob("walk_*.py")):
        if not path.name.startswith(("walk_teleport", "walk_pair")):
            digest.update(path.name.encode())
            digest.update(path.read_bytes())
    return src.parent / "build" / "teleport-factory" / digest.hexdigest()[:16]


@lru_cache(maxsize=24)
def _geometry(d, name):
    """Persist only numerical arrays and the annotated physical circuit."""
    path = _cache_dir() / f"d{d}-{name}.npz"
    if not path.exists():
        pos, edges, c = _template(d, name, 0.001)
        _, outgoing, rows = layout(d, name)
        data = [(min(e.detectors), max(e.detectors), e.label) for e in edges]
        path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=path.parent, delete=False) as f:
            np.savez_compressed(
                f,
                pos=np.asarray(pos, dtype=np.int32),
                edges=np.asarray(data, dtype=np.int32),
                rows=len(rows),
                outgoing=len(outgoing),
                circuit=np.frombuffer(str(c).encode(), dtype=np.uint8),
            )
        Path(f.name).replace(path)
    with np.load(path, allow_pickle=False) as data:
        pos = list(map(tuple, data["pos"].tolist()))
        edges = [Edge((u, v) if u != v else (u,), label) for u, v, label in data["edges"].tolist()]
        return (
            pos,
            edges,
            int(data["rows"]),
            int(data["outgoing"]),
            data["circuit"].tobytes().decode(),
        )


@lru_cache(maxsize=24)
def _physical(d, name, p):
    # Use one simultaneous substitution. Sequential replacement could
    # accidentally reduce active faults a second time when p == 0.0001.
    text = _geometry(d, name)[-1]

    def rate(m):
        return f"({p if m[1] == '0.001' else p / 10})"

    c = stim.Circuit(re.sub(r"\((0\.001|0\.0001)\)", rate, text))
    return c if p else c.without_noise()


@lru_cache(maxsize=32)
def cached_book(d, name):
    """All intact physical signatures in the resident decoder's tie order.

    The cache stores exactly the compact per-detector offsets and encoded
    records of Book. No serialized Python objects or sampled outcomes.
    """
    path = _cache_dir() / f"book-d{d}-{name}.npz"
    if not path.exists():
        c = _physical(d, name, 0.001)
        result = Book(c.num_detectors, _ordered(c))
        path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=path.parent, delete=False) as f:
            np.savez_compressed(
                f,
                offsets=np.asarray(result.offsets, dtype=np.uint32),
                records=np.frombuffer(result.data, dtype=np.uint8),
            )
        Path(f.name).replace(path)
        return result
    with np.load(path, allow_pickle=False) as data:
        offsets, records = data["offsets"], data["records"]
        if (
            offsets.dtype != np.uint32
            or records.dtype != np.uint8
            or offsets.ndim != 1
            or records.ndim != 1
            or not offsets.size
            or offsets[0]
            or offsets[-1] != records.size
            or np.any(offsets[1:] < offsets[:-1])
            or np.any(offsets % Book.entry.size)
        ):
            raise ValueError(f"invalid physical channel cache {path}")
        result = Book(0, ())
        result.offsets.extend(offsets[1:].tolist())
        result.data = bytearray(records)
        return result


def _schedule(branches):
    j = 0
    for request in early_y_program():
        op = lap_name(request.name, request.source, request.wait_for)
        if op.startswith("FIX"):
            op = ("S" if branches >> j & 1 else "DUMP") + op[3:]
            j += 1
        yield "ACCEPT" if op == "EXIT" else op
    if j != 15:
        raise ValueError("wrong number of factory selectors")


@dataclass(frozen=True)
class Output:
    """Actual qubit after applying the estimated frame, up to overall phase.

    x and z are the final *discrepancies*, already included in amplitudes.
    They need not describe the full error if a wrong rotation occurred.
    """

    accepted: bool
    amplitudes: tuple[complex, ...]
    probability: float
    fidelity: float | None
    x: int
    z: int
    selector: int


@dataclass(frozen=True)
class Prefix:
    slabs: tuple[InputSlab, ...]
    branches: int
    coin: float
    period: int | None = None

    def stretch(self, period):
        """Match the optional extra x bins used by a receiver's top level."""
        width = self.slabs[0].rows // 2
        if period == (self.period or width):
            return self
        if period < width or self.period is not None:
            raise ValueError("invalid or repeated coordinate stretch")
        pos = {}
        for s in self.slabs:
            if s.name not in pos:
                pos[s.name] = [(t, x * period // width, y) for t, x, y in s.pos]
        slabs = tuple(replace(s, pos=pos[s.name]) for s in self.slabs)
        return replace(self, slabs=slabs, period=period)

    @property
    def offset(self):
        """First detector ID of the receiver, including the shared port."""
        return sum(len(s.pos) - s.outgoing for s in self.slabs)

    @property
    def rows(self):
        return sum(s.rows for s in self.slabs)

    @property
    def physical(self):
        return sum(s.mask << (14 * i) for i, s in enumerate(self.slabs))

    def state(self, decode_word):
        """Joint decoded packet word, possibly including higher receiver bits."""
        delta = self.physical ^ decode_word
        packets = [(delta >> (14 * i)) & 16383 for i in range(35)]
        return self.from_packets(packets, self.branches, self.coin)

    @staticmethod
    def from_packets(packets, branches, coin):
        """Score a factory attempt from its local discrepancy packets."""
        sig = signature(packets, branches)
        prob, damage = mass(sig, branches)
        if coin >= prob:
            return Output(False, (), float(prob), None, sig.x0, sig.z & 1, sig.selector)
        # The final known X converts the nominal T dagger state to T.
        a, b = accept_amplitudes(sig, branches)
        norm = sqrt(512 * float(prob))
        out = (a / norm, b * (1 - 1j) / (sqrt(2) * norm))
        if not sig.x0:
            out = out[::-1]
        return Output(
            True, out, float(prob), float(1 - damage / prob), sig.x0, sig.z & 1, sig.selector
        )

    def verify_prefixes(self, decode_word, scales, period, *, prefer_count=True, preprocess=None):
        """Independently replay all 16 decision deadlines with the future removed.

        Cut before each S or discard. Only the selector (bit 10) of the
        current T lap and earlier packets can affect the branch. Cut before
        ACCEPT to check the full packets through CHECK. The terminal probes
        at each cut are dropped along with every edge incident on them.
        """
        for i in (*range(2, 32, 2), 33):
            last = self.slabs[i]
            n = len(last.pos) - last.outgoing
            partial = replace(
                last,
                pos=last.pos[:n],
                outgoing=0,
                hits=tuple(v for v in last.hits if v < n),
                edges=[e for e in last.edges if max(e.detectors) < n],
            )
            cut = (*self.slabs[:i], partial)
            initial = 0
            if preprocess is not None:
                cut, initial, _, _ = preprocess(cut, period)
            word, _, _ = decode_joined(cut, scales, period, prefer_count=prefer_count, trace=False)
            word ^= initial
            used = (1 << (14 * i)) - 1
            if i != 33:
                used |= 1 << (14 * i + 10)
            if (word ^ decode_word) & used:
                raise ValueError(f"future changed factory decisions at lap {i + 1}")
        return 16

    def margins(self, scales):
        """Lower bounds on comparison slack for the geometric decoder.

        At half-width b the core occupies four cells, with halo h=b//4.
        A packet edge at t can be used by a core centered as late as
        t+2b+h, whose competitors center no later than t+5b+h. Their
        entire padded graphs end before t+7b+2h. Sum over nested scales
        to cover the hit dependencies of the lower stages. This bounds
        data lookahead only, excluding any logic and signal transit.
        """
        lap = self.slabs[2]
        latest = max(lap.pos[v][0] for e in lap.edges if e.label & 1024 for v in e.detectors)
        lookahead = sum(7 * (t // 2) + 2 * (t // 8) for t in scales)
        return dict(
            selector_last=latest,
            lookahead=lookahead,
            selector_slack=lap.rows - latest - 1 - lookahead,
            check_slack=lap.rows - 1 - lookahead,
        )


def factory_prefix(d, p, seed):
    """Sample an open 35-lap continuation and a uniform CHECK variate.

    Each T resource has equal computational-basis populations. Thus each
    ideal ZZ injection parity is a fresh fair bit even conditioned on the
    previous injections. The installed branch is that parity XOR a shift
    fixed by the prior state and the local detector record. Equivalently,
    sample the installed bit uniformly and recover the true direction by
    XORing the decoded selector discrepancy. This is a distributional
    sampler, not a simulation of individual pin or gauge records.

    Generate the ACCEPT continuation speculatively. Its noise cannot
    influence the corrected CHECK data when the lookahead bound holds.
    Retain the state only for successful CHECK and complete resolution.
    """
    if d < 3 or not d % 2 or not 0 <= p < 0.1:
        raise ValueError("need odd distance >= 3 and 0 <= p < .1")
    rng = Random(seed)
    branches = rng.getrandbits(15)
    slabs = []
    for name in _schedule(branches):
        pos, edges, rows, n, _ = _geometry(d, name)
        ((hits, mask),) = _samples(_physical(d, name, p), rng.getrandbits(63), 1)
        slabs.append(InputSlab(name, pos, edges, rows, n, hits, mask))
    if len(slabs) != 35 or slabs[-1].outgoing != d * d - 1:
        raise ValueError("expected open ACCEPT port")
    return Prefix(tuple(slabs), branches, rng.random())


def batch_prefixes(d, p, seed, shots):
    """Group equivalent physical circuits across jobs, keeping independent draws."""
    if not 0 <= p < 0.1 or shots <= 0:
        raise ValueError("invalid noise or shot count")
    rng = Random(seed)
    branches = [rng.getrandbits(15) for _ in range(shots)]
    schedules = [tuple(_schedule(j)) for j in branches]
    draws = {}
    for name in sorted({name for row in schedules for name in row}):
        count = sum(row.count(name) for row in schedules)
        draws[name] = iter(_samples(_physical(d, name, p), rng.getrandbits(63), count))
    for row, j in zip(schedules, branches, strict=True):
        slabs = []
        for name in row:
            pos, edges, rows, n, _ = _geometry(d, name)
            hits, mask = next(draws[name])
            slabs.append(InputSlab(name, pos, edges, rows, n, hits, mask))
        yield Prefix(tuple(slabs), j, rng.random())


@lru_cache(maxsize=12)
def _adjacency(d, name):
    pos, edges, *_ = _geometry(d, name)
    return edges, Boxes(pos, edges).adj


class _Index:
    """Small random-access view, with a bounded cache of recently used IDs."""

    def __init__(self, length, lookup):
        self.length = length
        self._get = lru_cache(maxsize=32768)(lookup)

    def __len__(self):
        return self.length

    def __getitem__(self, i):
        if isinstance(i, slice):
            return [self[k] for k in range(*i.indices(self.length))]
        if i < 0:
            i += self.length
        if not 0 <= i < self.length:
            raise IndexError(i)
        return self._get(i)


class _Joined(Boxes):
    """Share template adjacency across laps, preserving every global ID.

    A full d=7 unrolling allocates several million Python edge objects.
    The inherited decoder only visits neighborhoods with live hits. Let
    it use exact views of the same graph, including both sides of cuts.
    """

    def __init__(self, slabs, period, trace):
        self.period = period
        self.trace = trace
        starts, ends, times, edge_ids, graphs = [], [], [], [], []
        shared = {}
        base = t = edge = 0
        hits = set()
        prev = None
        for s in slabs:
            if prev is not None and prev.outgoing:
                n = prev.outgoing
                if prev.pos[-n:] != [(prev.rows + dt, x, y) for dt, x, y in s.pos[:n]]:
                    raise ValueError("wrong handoff geometry or check order")
            hits.symmetric_difference_update(base + v for v in s.hits)
            starts.append(base)
            ends.append(base + len(s.pos))
            times.append(t)
            edge_ids.append(edge)
            if id(s.edges) not in shared:
                view = None
                if s.name != "RECEIVER" and s.rows % 14 == 0:
                    edges0, adj = _adjacency(s.rows // 14 - 1, s.name)
                    if edges0 is s.edges:
                        view = adj
                shared[id(s.edges)] = view if view is not None else Boxes(s.pos, s.edges).adj
            graphs.append(shared[id(s.edges)])
            edge += len(s.edges)
            t += s.rows
            base = ends[-1] - s.outgoing
            prev = s

        def position(u):
            i = bisect_right(starts, u) - 1
            dt, x, y = slabs[i].pos[u - starts[i]]
            return times[i] + dt, x, y

        def column(k):
            i = bisect_right(edge_ids, k) - 1
            e = slabs[i].edges[k - edge_ids[i]]
            return Edge(tuple(starts[i] + u for u in e.detectors), e.label << (14 * i))

        def neighbors(u):
            # A port vertex belongs to both slabs. Retain the older edge
            # first, just as in walk_stream_check.Edges.
            return tuple(
                (None if v is None else starts[i] + v, edge_ids[i] + k)
                for i in range(bisect_right(ends, u), bisect_right(starts, u))
                for v, k in graphs[i].get(u - starts[i], ())
            )

        self.hits = tuple(sorted(hits))
        self.pos = _Index(ends[-1], position)
        self.columns = _Index(edge, column)
        self.adj = _Index(ends[-1], neighbors)


def decode_joined(
    slabs, scales, period, *, prefer_count=True, trace=True, return_boxes=False, on_commit=None
):
    """Decoder, with 14 bits per lap and unbounded bits for the last slab."""
    decoder = _Joined(tuple(slabs), period, trace)
    result = decoder.decode(decoder.hits, scales, prefer_count=prefer_count, on_commit=on_commit)
    return (*result, decoder, decoder.hits) if return_boxes else result


def _post_cx(circuit, tick, control, target, paulis):
    """Apply one two-wire depolarizing alternative with certainty."""
    body = circuit.copy()
    t = 0
    for i, op in enumerate(body):
        t += op.name == "TICK"
        if t == tick and op.name == "CX":
            wires = [q.value for q in op.targets_copy()]
            if (control, target) in zip(wires[::2], wires[1::2]):
                body.insert(i + 1, stim.Circuit(f"E(1) {paulis[0]}{control} {paulis[1]}{target}"))
                return _samples(body, 0, 1)[0]
    raise ValueError(f"missing CX {control} {target} at tick {tick}")


def handoff_pair(prefix, circuit):
    """Two explicit faults on a clean ACCEPT and receiver with an on-tape reference.

    The faults both touch the same bottom-left port of the upper magic
    patch. The contributions to that check cancel. The remaining hits
    cross the port and one radius-two box lifts signs on *both* sides.
    Supply a noiseless factory_prefix and either compiled receiver branch.
    """
    old = prefix.slabs[-1]
    d, width = circuit.d, circuit.period
    if (
        old.rows != 2 * width
        or circuit.reference != "tape"
        or circuit.install is None
        or any(s.hits or s.mask for s in prefix.slabs)
    ):
        raise ValueError("need a matching clean factory and an on-tape T receiver")
    corner = (2 * d - 1) * width
    hits, mask = _post_cx(_physical(d, "ACCEPT", 0), 6 * old.rows - 2, corner, corner - width, "ZX")
    new = replace(old, hits=hits, mask=mask)
    draw = _post_cx(circuit.annotated(), 4, corner - width + 1, corner, "YZ")
    return replace(prefix, slabs=(*prefix.slabs[:-1], new)), draw
