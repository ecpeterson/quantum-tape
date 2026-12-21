"""A slower NARROW on the same two moving tapes.

Each surgery lasts hold rounds, and successive joins have gap disconnected
rounds between them. The initial and final walks align both ideal ports to
the same lab sites. All six gate layers remain noisy during storage.
"""

from functools import lru_cache
from itertools import pairwise

import stim

from .walk_drive import Window
from .walk_dual import _sheet_graph
from .walk_faults import (
    _effects,
    _noisy,
    _patches,
    _probe,
    _recs,
    _representative,
    _wire,
)
from .walk_lake_faults import _single_faults
from .walk_program import SLOTS
from .walk_route import SOURCES, _narrow, _narrow_correction
from .walk_tile import _compile

KEY = ("NARROW", False, "")
_P = 0.001
_IDLE = 0.0001


def _steps(d, hold, gap, pad):
    """Timed, named windows in the local 5 × 2 patch numbering."""
    if any(type(v) is not int for v in (d, hold, gap, pad)):
        raise ValueError("expected integer distances and durations")
    if d < 3 or d % 2 == 0 or hold < 1 or pad < 0 or 2 * pad > gap:
        raise ValueError("need odd d >= 3, positive hold, and 0 <= 2*pad <= gap")
    route = tuple(_narrow())
    work = len(route) * hold + (len(route) - 1) * gap
    width = SLOTS * (2 * d + 2)
    # Allow at least 21 rounds at each end and at least 42 from the
    # last merge start to the perfect output probes.
    head, tail = 21 + pad, max(21 + pad, 42 - hold)
    total = ((work + head + tail + width - 1) // width) * width
    first = max(head, min((total - work) // 2, total - work - tail))
    cursor = 0
    for i, (pairs, prep, read) in enumerate(route):
        t = first + i * (hold + gap)
        before = t - pad if prep else t
        if cursor < before:
            yield [], {}, {}, before - cursor
        if prep and pad:
            yield [], prep, {}, pad
        yield pairs, {} if pad else prep, {} if pad else read, hold
        cursor = t + hold
        if read and pad:
            yield [], {}, read, pad
            cursor += pad
    yield [], {}, {}, total - cursor


def windows(d, hold=18, gap=18, pad=0):
    """Return timed walk_drive.Windows in physical 7 × 2 slot numbering.

    A positive pad prepares new patches this many rounds before their join
    and delays destructive readout by that many rounds after the split.
    """

    def slot(i):
        return i % 5 + SLOTS * (i // 5)

    return tuple(
        Window(
            tuple((slot(i), slot(j)) for i, j, _ in pairs),
            {slot(i): basis for i, basis in prep.items()},
            {slot(i): basis for i, (basis, _) in read.items()},
            rounds=n,
        )
        for pairs, prep, read, n in _steps(d, hold, gap, pad)
    )


@lru_cache(maxsize=2)
def _layout(d, hold, gap, pad, *, css_check=False):
    """Compile and verify the signed open channel once for each schedule."""
    tile = _compile(
        d,
        labels="01234",
        windows=_steps(d, hold, gap, pad),
        timed_windows=True,
        css_check=css_check,
        correction=_narrow_correction,
        outputs=lambda i, b: tuple(j for j, row in enumerate(SOURCES[b]) if i in row),
        circumference=SLOTS * (2 * d + 2),
    )
    ports = tuple(sorted(tile.incoming))
    if ports != tuple(sorted(tile.outgoing)):
        raise ValueError("lap failed to restore five open patches")

    # The tile numbers sites by first use. Preserve its measurement order
    # while replacing these IDs with the physical two-tape wire numbers.
    ids, lines, n = {}, [], 0
    rows = [[] for _ in range(tile.rounds)]
    detectors = []
    for op in tile.circuit:
        if op.name == "QUBIT_COORDS":
            (target,) = op.targets_copy()
            ids[target.value] = _wire(d, tuple(map(int, op.gate_args_copy())))
        elif op.name == "DETECTOR":
            x, y, _, _ = map(int, op.gate_args_copy())
            terms = [n + r.value for r in op.targets_copy()]
            # Transversal readouts use the last physical layer of the
            # preceding window, even when their check position has advanced.
            t = max(tile.measurements[k][0] for k in terms)
            rows[t].append((x, y))
            detectors.append((t, terms))
        elif op.name == "TICK":
            lines.append("TICK")
        else:
            n += op.num_measurements
            lines.append(
                op.name + " " + " ".join(str(ids[q.value]) for q in op.targets_copy())
            )
    if n != len(tile.measurements) or any(a[0] > b[0] for a, b in pairwise(detectors)):
        raise ValueError("out-of-order detector stream")

    # Close the open signed Clifford flows exactly as on the packed lap.
    signs = {name.lower(): terms for name, terms in tile.byproducts.items()}
    initial, final = _probe(d, ports), []
    for bit, before, terms, after in _effects("NARROW", signs, False):
        tag = f"OBSERVABLE_INCLUDE({bit}) "
        for b, i in before:
            initial.append(tag + " ".join(_representative(d, b, i)))
        if terms:
            final.append(tag + _recs(terms, n))
        for b, i in after:
            final.append(tag + " ".join(_representative(d, b, i)))
    rows[0][:0] = ports
    for j, q in enumerate(ports):
        final.append("DETECTOR " + _recs([*tile.incoming[q], j - len(ports)], n))
    for _, terms in detectors:
        final.append("DETECTOR " + _recs(terms, n))
    final.extend(_probe(d, ports))
    for j, q in enumerate(ports):
        final.append("DETECTOR " + _recs([*tile.outgoing[q], n + j], n + len(ports)))
    sites = {_wire(d, q) for v in ports for q in _patches(d)[v][1]}
    return initial, lines, final, sites, ports, rows


@lru_cache(maxsize=2)
def _experiment(d, hold, gap, pad, p, idle):
    if not 0 <= p < 0.1 or not 0 <= idle < 0.1:
        raise ValueError("expected gate probabilities in [0,.1)")
    initial, lines, final, sites, ports, rows = _layout(d, hold, gap, pad)
    layers, live = _noisy(lines, p, idle, sites, None, ())
    if live != sites:
        raise ValueError("misaligned data sites at output")
    return stim.Circuit("\n".join(initial + layers + final)), ports, rows


def circuit(d, hold=18, gap=18, pad=0, *, p=_P, idle=_IDLE):
    """A noisy Stim circuit with ideal endpoint probes and ten packet bits.

    As in walk_faults.slab, p applies to gates, reset and readout. The idle
    channel applies to every occupied, untouched site in each physical layer.
    Changing rates reuses the signed circuit and its record indices.
    """
    return _experiment(d, hold, gap, pad, p, idle)[0].copy()


@lru_cache(maxsize=2)
def sheet(d, hold=18, gap=18, pad=0):
    """The signed walk_dual.Sheet at the reference rates, in comoving coordinates."""
    c, ports, rows = _experiment(d, hold, gap, pad, _P, _IDLE)
    return _sheet_graph(d, KEY, c, ports, ports, rows)


def single_faults(d, hold=18, gap=18, pad=0):
    """Distinct intact detector footprints and masks, including port hits."""
    yield from _single_faults(_experiment(d, hold, gap, pad, _P, _IDLE)[0])
