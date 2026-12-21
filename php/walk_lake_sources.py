"""Physical T and Y+ launches ending at an open walking CSS port.

The departure checks are simulation bookkeeping. Each compares the
launcher's final record stencil to a noiseless probe on the cut. XOR
with the first incoming comparison to remove the probe. Only internal
detector bits are available to the launcher's decoder.

The launchers use source-local matching in software. Neither is a Lake
plane. In particular, the non-CSS clock of the Gidney Y+ launch ends
before the translating CSS automaton starts. T growth uses the inclusive
diagonal reset pattern. Its input qubit remains unprotected.
"""

import re
import warnings
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
import pymatching
import stim

from .walk_circuit import Site, checks, data_sites, emit_basis, emit_round, step
from .walk_faults import _noisy, _probe, _recs, _representative, _wire
from .walk_lake_source_certificate import decode_checked
from .walk_lake_source_graph import check_graph, reference_matching
from .walk_source import source


def rounds(d, kind):
    if d < 3 or d % 2 != 1 or kind not in ("T", "Y"):
        raise ValueError("expected odd d >= 3 and source T or Y")
    return d + 1 if kind == "T" else 2 * d + 2


@dataclass(frozen=True)
class SourceShot:
    """Relative to ideal signs on the ordinary low lines, in Pauli notation.

    A Pauli x flips the left Z column and z flips the top X row. For Y+
    only x XOR z matters, and we put the whole sign on z. Check centers
    use doubled coordinates relative to the departing patch. The public
    x, z and checks properties include the launcher's predicted corrections.
    """

    rounds: int
    internal: tuple[int, ...]
    raw_x: int
    raw_z: int
    raw_checks: tuple[Site, ...]
    correct_x: int
    correct_z: int
    correct_checks: tuple[Site, ...]
    reject: bool = False

    @property
    def x(self):
        return self.raw_x ^ self.correct_x

    @property
    def z(self):
        return self.raw_z ^ self.correct_z

    @property
    def checks(self):
        return tuple(sorted(set(self.raw_checks) ^ set(self.correct_checks)))


def _memory(d, ids, length, previous, n=0):
    """Stationary extractions beginning after n prior measurements."""
    g = step(d, stationary=True)
    signs = [set(), set()]
    detectors = []
    body = stim.Circuit()
    for _ in range(length):
        record = {q: n + i for q, i in emit_round(body, ids, g).items()}
        for q, terms in previous.items():
            detectors.append(set(terms) ^ {record[v] for v in g.contract[q]})
        previous = {q: {record[v] for v in vs} for q, vs in g.expand.items()}
        for i, basis in enumerate("ZX"):
            signs[i] ^= {record[v] for v in g.observable[basis]}
    return str(body).splitlines(), detectors, previous, signs


def _t_preparation(d):
    """Prepare X on and above the diagonal, leaving the seed open.

    With X on just the top row, every nonseed reset on that row can
    silently flip logical X. Include the diagonal so deterministic
    first checks link the top row to a second X representative.
    See docs/walking-tip-audit.md.
    """
    return {
        (x, y): "X" if x >= y else "Z" for x, y in data_sites(d) if (x, y) != (1, 1)
    }


def _stationary(d, ids):
    """Stationary T growth with first comparisons derived from the resets."""
    seed = (1, 1)
    prep = _t_preparation(d)
    previous = {
        q: set()
        for q, (basis, sites) in checks(d).items()
        if all(prep.get(site) == basis for site in sites)
    }
    lines, detectors, previous, signs = _memory(d, ids, rounds(d, "T"), previous)
    start = stim.Circuit()
    emit_basis(start, ids, prep, "R")
    lines[1:1] = [*str(start).splitlines(), f"RT {ids[seed]}"]
    return lines, detectors, previous, signs


def _launch(d, ids):
    """Move the launch earlier within its pitch for a CSS memory suffix.

    If the matching graph opens at the non-CSS transition itself, a
    single fault can leave a wrong sign after the Lake handoff. Keep
    ceil(d/2) noisy CSS rounds inside the source to separate that
    transition from the open boundary without lengthening the pitch.
    """
    src = source(d)
    extra = (d + 1) // 2
    if any(src.layers[: 6 * extra]):
        raise ValueError("stationary extractions do not fit the launch pitch")
    lines = []
    for layer in src.layers[6 * extra :]:
        lines.append("TICK")
        for op, *sites in layer:
            lines.append(" ".join([op, *(str(ids[q]) for q in sites)]))
    tail, comparisons, previous, signs = _memory(
        d, ids, extra, src.checks, src.num_measurements
    )
    signs[1] ^= set(src.sign)
    detectors = [terms for _, terms in src.detectors] + comparisons
    return lines + tail, detectors, previous, signs


@lru_cache(maxsize=12)
def _circuit(d, kind, p, idle, seed_z):
    ticks = 6 * rounds(d, kind)
    if not (0 <= p < 0.1 and 0 <= idle < 0.1 and 0 <= seed_z <= 1):
        raise ValueError("invalid launch noise rate")
    data = data_sites(d)
    sites = data | checks(d).keys() if kind == "T" else source(d).footprint
    ids = {q: _wire(d, q) for q in sites}
    if kind == "T":
        raw, detectors, outgoing, signs = _stationary(d, ids)
        seed = ids[1, 1]
        # Paired input and output Pauli labels leave the seed open. The
        # RX substituted for RT is just the stabilizer simulation carrier.
        start = [f"OBSERVABLE_INCLUDE({i}) {b}{seed}" for i, b in enumerate("ZX")]
        if seed_z:
            start.append(f"Z_ERROR({seed_z}) {seed}")
    else:
        raw, detectors, outgoing, signs = _launch(d, ids)
        seed, start = None, []
    noisy, live = _noisy(raw, p, idle, (), seed, start)
    if live != {ids[q] for q in data} or raw.count("TICK") != ticks:
        raise ValueError("source missed its CSS port")
    body = stim.Circuit("\n".join(noisy))
    n = body.num_measurements
    lines = ["DETECTOR " + _recs(sorted(row), n) for row in detectors]
    # Y+ has only a single signed product. Put its flip on the Z frame.
    for i, basis in enumerate("ZX"):
        tag = f"OBSERVABLE_INCLUDE({i if kind == 'T' else 1}) "
        lines.append(tag + " ".join(_representative(d, basis, 0)))
        if signs[i]:
            lines.append(tag + _recs(sorted(signs[i]), n))
    ports = tuple(sorted(outgoing))
    lines += _probe(d, ports)
    for i, q in enumerate(ports):
        row = [*sorted(outgoing[q]), n + i]
        lines.append("DETECTOR " + _recs(row, n + len(ports)))
    body += stim.Circuit("\n".join(lines))
    return body, ports


def _projected_matching(d, kind, p, idle):
    """Open the entire output face of the source's matching graph.

    Decompose while the departure probes are still nodes. Then relabel
    each of those nodes as a predicted bit, preserving the output check
    change associated with a match. This also keeps Stim's decomposition
    below its 64-observable limit on large patches.
    """
    circuit, ports = _circuit(d, kind, p or 0.001, idle, 0)
    n = circuit.num_detectors - len(ports)
    model = circuit.detector_error_model(decompose_errors=True)

    def project(m):
        i = int(m[1])
        return m[0] if i < n else f"L{i - n + 2}"

    errors = "\n".join(s for s in str(model).splitlines() if s.startswith("error("))
    opened = stim.DetectorErrorModel(re.sub(r"D(\d+)", project, errors))
    match = pymatching.Matching.from_detector_error_model(opened)
    if match.num_detectors != n or match.num_fault_ids != len(ports) + 2:
        raise ValueError("invalid source graph projection")
    return match


def _support(d, kind):
    # Enable every ordinary Pauli and report channel, even for a run with
    # zero idle rate. The probabilities are irrelevant to the lift check.
    return _circuit(d, kind, 0.001, 0.0001, 0)


@lru_cache(maxsize=12)
def _matching(d, kind, p, idle):
    """Check the preferred graph once, off the per-shot decoding path."""
    if not (0 <= p < 0.1 and 0 <= idle < 0.1):
        raise ValueError("invalid launch noise rate")
    support = _support(d, kind)
    try:
        graph = _projected_matching(d, kind, p, idle)
        check_graph(*support, graph)
    except ValueError as exc:
        warnings.warn(
            f"{kind} d={d} using unit-cost source graph ({exc})",
            RuntimeWarning,
            stacklevel=2,
        )
        return reference_matching(*support)
    return graph


def sample(d, kind, p, seed, shots=1, *, idle=None, seed_z=0):
    """Sample the noisy gates and return a list of SourceShot instances.

    Occupied idles default to p/10. The T seed has no extra preparation
    error unless seed_z is supplied. The Y launch ignores seed_z. Matching
    proposals are checked before using any output signs. An inadequate
    proposal gets an integer re-solve, with no selective source rejection.
    """
    if idle is None:
        idle = p / 10
    circuit, ports = _circuit(d, kind, p, idle, seed_z)
    comparisons, signs = circuit.compile_detector_sampler(seed=seed).sample(
        shots, separate_observables=True
    )
    n = circuit.num_detectors - len(ports)
    internal = comparisons[:, :n]
    prediction = decode_checked(_matching(d, kind, p, idle), internal)

    def active(row):
        return tuple(ports[i] for i in np.flatnonzero(row))

    return [
        SourceShot(
            rounds(d, kind),
            tuple(map(int, np.flatnonzero(hits))),
            int(raw[0]),
            int(raw[1]),
            active(out),
            int(correction[0]),
            int(correction[1]),
            active(correction[2:]),
        )
        for hits, raw, out, correction in zip(
            internal, signs, comparisons[:, n:], prediction, strict=True
        )
    ]
