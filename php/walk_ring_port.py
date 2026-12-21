"""Off-board plan for sending the factory output into an adjacent compute ring.

Both two-row strips have seven columns and the same clock and gait. The
factory work row carries the transfer. Optional empty rows separate the
machines. Run python -m php.walk_ring_port to regenerate the physical audit.
"""

from dataclasses import dataclass
import json
from pathlib import Path

import stim

from .walk_circuit import checks, emit_round, logical_sites, step
from .walk_drive import Drive, Window
from .walk_program import DOCK, SLOTS, windows
from .walk_tile import _lower_x


def path(extra=0):
    """Slot numbers in F, W, optional empty rows, D, V order."""
    if type(extra) is not int or extra < 0 or extra % 2:
        raise ValueError("use an even number of extra rows for an even-length path")
    return (0, SLOTS, 2 * SLOTS - 1, *(i * SLOTS + DOCK for i in range(1, 3 + extra)))


def inputs(extra=0):
    first = path(extra)[-1] - DOCK
    return (0, *range(first, first + DOCK))


def _join(a, b):
    """Return geometric order and the individual initialization/read basis."""
    if b == a + SLOTS:
        return (a, b), "Z"
    return (b, a), "X"  # Both horizontal moves go west, including the wrap.


def schedule(d=7, extra=0, *, bell=True):
    """One pitch for Bell transport. The comparison route uses one window per hop."""
    if type(d) is not int or d < 3 or d % 2 == 0:
        raise ValueError("use an odd distance of at least three")
    route = path(extra)
    if not bell:
        for a, b in zip(route, route[1:]):
            pair, basis = _join(a, b)
            yield Window((pair,), {b: basis}, {a: basis})
        return
    for offset in (1, 0):
        pairs, both = [], {}
        for a, b in zip(route[offset::2], route[offset + 1 :: 2]):
            pair, basis = _join(a, b)
            pairs.append(pair)
            both[a] = both[b] = basis
        yield Window(tuple(pairs), prep=both) if offset else Window(tuple(pairs), read=both)
    yield Window(rounds=2)


@dataclass
class Port:
    circuit: stim.Circuit
    drive: Drive
    records: list
    signs: dict
    flows: list
    report: dict


def _point(drive, slot, q):
    y, x = divmod(slot, drive.slots)
    return (x * drive.pitch + q[0]) % drive.width, y * drive.pitch + q[1]


def _lines(drive, slot, basis, t):
    return [_point(drive, slot, q) for q in logical_sites(drive.d, basis, t)]


def _terms(drive, win, fr, first, last, measured, signs, route):
    """Propagate both logical products over the live part of the path.

    At a window boundary multiply the Q representatives of every live path
    slot. Each prepared link adds Q*Q, each measured link removes Q*Q.
    The opposite basis is the single through-line of the joint rectangle.
    """
    t, d = fr.t, drive.d
    joined = {slot for pair in win.joins for slot in pair}
    singles = sorted(set(drive.live) - joined)
    for i, j in [*win.joins, *((i, None) for i in singles)]:
        line = signs[route[-1] if i in route else i]
        vert = j == i + SLOTS
        h = 2 * d + 1 if vert else d
        w = 2 * d + 1 if j is not None and not vert else d
        g = step(h, t, width=w)

        def bits(sites):
            return {measured[_point(drive, i, q)] for q in sites}

        if j is None:
            for b in "XZ":
                line[b] ^= bits(g.observable[b])
            continue

        same, other = ("X", "Z") if vert else ("Z", "X")
        if first:
            # The seam reads the far edge of the first patch. Bring it to
            # the top/left representative with that patch's own checks.
            def patch(slot):
                return {_point(drive, slot, q): b for q, (b, _) in checks(d, t).items()}

            left, right = patch(i), patch(j)
            for q, sites in g.contract.items():
                site = _point(drive, i, q)
                if site not in right and (site not in left or left[site] == same):
                    line[same] ^= bits(sites)
        if i not in win.read:
            line[same] ^= bits(g.observable[same])
        if j not in win.read:
            update = (
                ((x + t - t % 2, y) for x, y in _lower_x(d, t % 2)) if vert else g.observable["ZR"]
            )
            line[same] ^= bits(update)
        line[other] ^= bits(g.observable[other])
        if last:
            x, y = (1, 2 * d + 1) if vert else (2 * d + 1, 1)
            line[other] ^= bits([(x + t + 1, y + (t + 1) % 2)])
    if last:
        for slot, b in win.read.items():
            signs[route[-1]][b] ^= {measured[q] for q in _lines(drive, slot, b, t + 1)}


def build_port(d=7, extra=0, *, bell=True):
    """Compile an open channel ending at the next factory lap origin."""
    route = path(extra)
    commands = tuple(schedule(d, extra, bell=bell))
    duration = sum(w.rounds or d for w in commands)
    lap = SLOTS * (2 * d + 2)
    start = lap - duration
    if start < 0:
        raise ValueError("route does not fit in the ACCEPT lap")
    live = inputs(extra)
    q = Drive(d, slots=SLOTS, start=start, live=live, rows=4 + extra)
    c = stim.Circuit()
    records, stats = [], []
    expected = {i: route[-1] if i == route[0] else i for i in live}
    signs = {j: {"X": set(), "Z": set()} for j in expected.values()}
    for win in commands:
        begin, end = q.t, q.t + (win.rounds or d)
        peak = reports = 0
        for fr in q.run(win):
            fr.check(q.width, q.height)
            measured = emit_round(c, q.ids, fr.step)
            records.extend((fr.t, *site) for site in measured)
            _terms(q, win, fr, fr.t == begin, fr.t + 1 == end, measured, signs, route)
            peak = max(peak, len(fr.active))
            reports = max(reports, len(measured))
        if q.physical != frozenset(site for i in q.live for site in q.data(i)):
            raise ValueError("unfinished bridge at a window boundary")
        stats.append(dict(start=begin, stop=end, joins=win.joins, sites=peak, reports=reports))
    if q.t != lap or q.live != frozenset(expected.values()):
        raise ValueError("wrong arrival time or slots")

    def rep(i, b, t):
        op = stim.PauliString(len(q.ids))
        for site in _lines(q, i, b, t):
            op[q.ids[site]] = b
        return op

    flows = [
        stim.Flow(input=rep(i, b, start), output=rep(j, b, q.t), measurements=sorted(signs[j][b]))
        for i, j in expected.items()
        for b in "XZ"
    ]
    if not c.has_all_flows(flows):
        bad = next(f for f in flows if not c.has_flow(f))
        raise ValueError(f"wrong signed transfer {str(bad)[:110]}")
    report = dict(
        d=d,
        extra=extra,
        method="bell" if bell else "step",
        path=route,
        windows=stats,
        comparisons=duration,
        layers=c.num_ticks,
        signed_flows=len(flows),
        readouts=c.num_measurements,
        signal_terms={b: len(signs[route[-1]][b]) for b in "XZ"},
    )
    return Port(c, q, records, signs, flows, report)


def check_successor(port):
    """Check the next INIT and first T dock window against two independent drives.

    This checks the gate layout of the first coupled consumer operation. Its
    correction branch and decoding are outside this open channel experiment.
    """
    from copy import copy
    from .walk_program import parallel

    q = copy(port.drive)
    base = (q.rows - 2) * q.slots
    dock = base + DOCK
    if q.t != q.width or q.live != frozenset(range(base, dock + 1)):
        raise ValueError("need a ready dock at lap origin")
    init = next(windows(q.d, "INIT"))
    inject = Window(((DOCK - 1, DOCK),), read={DOCK: "X"})
    pair = parallel(init, Window(((dock - 1, dock),), read={dock: "X"}))
    factory = Drive(q.d, q.slots, start=q.t)
    compute = Drive(q.d, q.slots, start=q.t, live=range(DOCK + 1))
    shift = q.height - compute.height

    def moved(site):
        return site[0], site[1] + shift

    peak = 0
    for fr, a, b in zip(q.run(pair), factory.run(init), compute.run(inject), strict=True):
        fr.check(q.width, q.height)
        peak = max(peak, len(fr.step.measure))
        for op in ("reset", "measure"):
            upper, lower = getattr(a.step, op), getattr(b.step, op)
            if getattr(fr.step, op) != upper | {moved(p): axis for p, axis in lower.items()}:
                raise ValueError("different single-site operations on joined strips")
        for layer, upper, lower in zip(fr.step.cx, a.step.cx, b.step.cx, strict=True):
            if set(layer) != set(upper) | {(moved(u), moved(v)) for u, v in lower}:
                raise ValueError("different CNOT operations on joined strips")
    if q.live != factory.live | {base + i for i in compute.live}:
        raise ValueError("work or resource bay retained")
    return dict(phase=0, comparisons=q.d, peak_reports=peak, live=sorted(q.live))


def audit():
    rows = []
    for d in (3, 5, 7):
        if list(windows(d, "ACCEPT")) != [Window(rounds=SLOTS * (2 * d + 2))]:
            raise ValueError("factory schedule changed")
        for extra in (0, 2, 4):
            for bell in (True, False):
                port = build_port(d, extra, bell=bell)
                row = {**port.report, "successor": check_successor(port)}
                rows.append(row)
                print(d, extra, row["method"], row["comparisons"], row["signed_flows"], flush=True)
    return dict(stim=stim.__version__, rows=rows)


if __name__ == "__main__":
    out = Path(__file__).resolve().parents[1] / "docs" / "walk-ring-port.json"
    out.write_text(json.dumps(audit(), indent=2) + "\n")
