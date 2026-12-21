"""Execute long NARROW schedules as circuits in translating coordinates.

Use the existing signed compiler to make a short NARROW with the same
sequence of transitions. Sort the measurement record in a coordinate
system translating by two half-cells every two rounds. The interior of
each fixed geometry then repeats exactly every two comparisons, including
the record offsets and observable taps. No detector error model is used
for sampling.
"""

from bisect import bisect_right
from collections import defaultdict
from dataclasses import dataclass, replace
from itertools import accumulate
from pathlib import Path
from tempfile import TemporaryDirectory

import stim

from .walk_faults import _noisy
from .walk_lake_spaced import _layout, windows
from .walk_program import SLOTS


def _roll(width, height):
    """Noiseless simulator index change x -> x-1, two reflections.

    These permute all labels including unused wires. They are not gates
    issued to the processor and consume no TICK or noise opportunity.
    """
    c = stim.Circuit()
    for k in (0, -1):
        swaps = []
        for y in range(height):
            for x in range(width):
                b = (k - x) % width
                if x < b:
                    swaps.extend((width * y + x, width * y + b))
        c.append("SWAP", swaps)
    return c


def _records(line):
    return [int(x[4:-1]) for x in line.split()[1:]]


def _annotation(name, indices):
    return name + " " + " ".join(f"rec[{i}]" for i in indices)


def _canonical(d, layout, p, idle):
    """Reindex a short signed physical circuit with local comparisons."""
    if not (0 <= p < 0.1 and 0 <= idle < 0.1):
        raise ValueError("bad channel probabilities")
    initial, raw, final, sites, ports, rows = layout
    noisy, live = _noisy(raw, p, idle, sites, None, ())
    if live != sites:
        raise ValueError("open port mismatch")
    w = SLOTS * (d + 1)
    nt = len(rows)
    bodies = [[] for _ in rows]
    record = []
    cuts = [0]
    tick = -1
    high = 0
    for line in noisy:
        if line == "TICK":
            tick += 1
            if tick and tick % 6 == 0:
                cuts.append(len(record))
            bodies[tick // 6].append(line)
            continue
        t = tick // 6
        op, *ids = line.split()
        base = op.split("(")[0]
        wires = []
        for i in ids:
            y, x = divmod(int(i), w)
            wires.append(y * w + (x - t // 2) % w)
            high = max(high, y)
        if base in ("M", "MX"):
            # Each synchronous basis group has distinct output sites.
            at = len(record)
            order = {q: at + i for i, q in enumerate(sorted(wires))}
            record.extend(order[q] for q in wires)
        if base in ("CX", "DEPOLARIZE2"):
            pairs = sorted(zip(wires[::2], wires[1::2], strict=True))
            wires = [q for pair in pairs for q in pair]
        else:
            wires.sort()
        bodies[t].append(op + " " + " ".join(map(str, wires)))
    n = len(record)
    cuts.append(n)
    if tick + 1 != 6 * nt or len(cuts) != nt + 1 or nt % (2 * w):
        raise ValueError("expected integral physical turns")

    def rename(i):
        return record[i] if 0 <= i < n else i

    # Include each output sign contribution in its own round. The input
    # and output Pauli representatives stay at the two open ports.
    after = []
    observers = defaultdict(list)
    terms = []
    for line in final:
        if line.startswith("DETECTOR "):
            terms.append(line)
        elif line.startswith("MPP "):
            after.append(line)
        elif "rec[" in line:
            name = line.partition(" ")[0]
            for i in _records(line):
                a = rename(n + i)
                t = bisect_right(cuts, a) - 1
                observers[t, name].append(a - cuts[t + 1])
        else:
            after.append(line)
    for (t, name), indices in sorted(observers.items()):
        bodies[t].append(_annotation(name, sorted(indices)))
    tail = terms[-len(ports) :]
    comparisons = iter(terms[: -len(ports)])
    addresses = []
    for t, row in enumerate(rows):
        taps = []
        for x, y in row:
            # Same comoving address as walk_dual._sheet_graph, including
            # the additional half-step of transversal readout detectors.
            xy = (((x - t) // 2) % w, (y - x % 2) // 2)
            rec = tuple(
                sorted(rename(n + j) - cuts[t + 1] for j in _records(next(comparisons)))
            )
            if not rec or max(rec) >= 0 or (t and min(rec) < cuts[t - 1] - cuts[t + 1]):
                raise ValueError("detector outside two-round stencil")
            taps.append((xy, rec))
        taps.sort()
        addresses.append(tuple(xy for xy, _ in taps))
        bodies[t].extend(_annotation("DETECTOR", rec) for _, rec in taps)
    if next(comparisons, None) is not None:
        raise ValueError("missing detector address")
    end = n + len(ports)
    for line in tail:
        after.append(
            _annotation("DETECTOR", [rename(end + i) - end for i in _records(line)])
        )
    addresses.append(tuple((x // 2, y // 2) for x, y in ports))
    return initial, bodies, after, addresses, _roll(w, high + 1)


@dataclass
class Run:
    circuit: stim.Circuit
    rows: list
    cuts: list

    def position(self, v):
        if not 0 <= v < self.cuts[-1]:
            raise ValueError("detector outside circuit")
        t = bisect_right(self.cuts, v) - 1
        return t, *self.rows[t][v - self.cuts[t]]

    def sample(self, geom, shots, seed):
        """Stream sparse intact samples so long rests need no dense matrix."""
        if geom.times != len(self.rows):
            raise ValueError("decoder and circuit row counts differ")
        with TemporaryDirectory() as dest:
            path = Path(dest) / "hits"
            sampler = self.circuit.compile_detector_sampler(seed=seed)
            sampler.sample_write(
                shots, filepath=str(path), format="dets", append_observables=True
            )
            count = 0
            with path.open() as handle:
                for line in handle:
                    key, *hits = line.split()
                    if key != "shot":
                        raise ValueError("unexpected Stim record")
                    events = []
                    mask = 0
                    for h in hits:
                        if h[0] == "D":
                            events.append(geom.vertex(*self.position(int(h[1:]))))
                        elif h[0] == "L":
                            mask ^= 1 << int(h[1:])
                        else:
                            raise ValueError("unexpected Stim target")
                    count += 1
                    yield events, mask
            if count != shots:
                raise ValueError("missing samples")


def compile_walk(d, plan, *, p, idle, layout=None):
    """Expand only the periodic interiors, leaving every transition intact."""
    ref = windows(d, 4, 12, 4)
    if layout is None:
        layout = _layout(d, 4, 12, 4, css_check=True)
    initial, bodies, after, addresses, roll = _canonical(d, layout, p, idle)
    c = stim.Circuit("\n".join(initial))
    rows = []

    def body(t):
        b = stim.Circuit("\n".join(bodies[t]))
        if t % 2:
            b += roll
        return b

    j = 0
    for old, new in zip(ref, plan, strict=True):
        if old != replace(new, rounds=old.rounds) or new.rounds % 2 or new.rounds < 4:
            raise ValueError("need the padded NARROW transitions and even windows >=4")
        last = j + old.rounds - 1
        for k in range(j + 3, last):
            if bodies[k] != bodies[k - 2] or addresses[k] != addresses[k - 2]:
                raise ValueError(("nonperiodic interior", k))
        count = (new.rounds - 2) // 2
        c += body(j)
        c += (body(j + 1) + body(j + 2)) * count
        c += body(last)
        rows.append(addresses[j])
        rows.extend(addresses[j + 1 : j + 3] * count)
        rows.append(addresses[last])
        j = last + 1
    c += stim.Circuit("\n".join(after))
    rows.append(addresses[-1])
    cuts = list(accumulate(map(len, rows), initial=0))
    if (
        (len(rows) - 1) % (2 * SLOTS * (d + 1))
        or c.num_ticks != 6 * (len(rows) - 1)
        or c.num_detectors != cuts[-1]
        or c.num_observables != 10
    ):
        raise ValueError("wrong port or stream length")
    return Run(c, rows, cuts)
