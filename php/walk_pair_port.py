"""Noisy F0 to D5 channel for a successful factory lap.

All five computer inputs are on separate wires. This piece includes the
F0 walk before the Bell windows. The only ideal check probes are the cuts
at t=0 and t=lap. Their results cancel against adjoining pieces.
"""

from dataclasses import dataclass
from functools import cached_property

import stim

from .walk_circuit import checks, emit_round, step
from .walk_drive import Drive, Window
from .walk_faults import _noisy, _recs
from .walk_program import SLOTS
from .walk_ring_port import _lines, _point, _terms, path, schedule


def _patch(drive, i, t, height=None, width=None):
    d = drive.d

    def point(q):
        return _point(drive, i, q)

    return {
        point(q): (b, {point(r) for r in support})
        for q, (b, support) in checks(height or d, t, width=width or d).items()
    }


@dataclass
class BellPort:
    drive: Drive
    body: stim.Circuit
    inputs: tuple
    outputs: tuple
    positions: list
    detectors: list
    signs: dict
    live: set

    @cached_property
    def pos(self):
        return [(t, x // 2, y // 2) for t, x, y in self.positions]

    @property
    def rows(self):
        return self.drive.t

    def annotated(self, p=0.0):
        """Open Pauli discrepancies, bit 0 for an X and bit 1 for a Z error."""
        if not 0 <= p < 0.1:
            raise ValueError("bad gate rate")
        q = self.drive
        route = path()
        src, dst = route[0], route[-1]
        n = self.body.num_measurements

        def probe(slot, t, centers):
            patch = _patch(q, slot, t)
            products = []
            for site in centers:
                b, sites = patch[site]
                products.append("*".join(b + str(q.ids[v]) for v in sorted(sites)))
            return "MPP " + " ".join(products)

        def line(slot, b, t):
            return " ".join(b + str(q.ids[v]) for v in sorted(_lines(q, slot, b, t)))

        start = [probe(src, 0, self.inputs)]
        end = []
        for bit, b in enumerate("ZX"):
            tag = f"OBSERVABLE_INCLUDE({bit}) "
            start.append(tag + line(src, b, 0))
            end.append(tag + _recs(sorted(self.signs[b]), n))
            end.append(tag + line(dst, b, self.rows))
        m = len(self.outputs)
        end.extend("DETECTOR " + _recs(indices, n) for indices in self.detectors[:-m])
        end.append(probe(dst, self.rows, self.outputs))
        for j, indices in enumerate(self.detectors[-m:]):
            end.append("DETECTOR " + _recs([*indices, n + j], n + m))
        gates, live = _noisy(str(self.body).splitlines(), p, p / 10, self.live, None, ())
        if live != {q.ids[s] for s in q.physical}:
            raise ValueError("incorrect final support")
        return stim.Circuit("\n".join(start + gates + end))

    def seam_fault(self, paulis="YY"):
        """One physical two-site channel crossing W5–D5 at the link launch."""
        if len(paulis) != 2 or set(paulis) - set("IXYZ") or paulis == "II":
            raise ValueError("expected a nonidentity two-qubit Pauli")
        p = self.drive.pitch
        control = self.drive.ids[4 * p + 1, 2 * p - 1]
        target = self.drive.ids[4 * p + 2, 2 * p]
        return (6 * (self.rows - p) + 5, "DEPOLARIZE2", (control, target), paulis)

    def witness(self, paulis="YY"):
        """Return the detector and sign changes to XOR into a background draw."""
        from .walk_filter_witness import _force

        return _force(self.annotated(0.001), [self.seam_fault(paulis)])

    def verify(self):
        """Check both signed transfers, deterministic comparisons and their count."""
        q = self.drive
        route = path()

        def rep(i, b, t):
            result = stim.PauliString(len(q.ids))
            for v in _lines(q, i, b, t):
                result[q.ids[v]] = b
            return result

        flows = [
            stim.Flow(
                input=rep(route[0], b, 0),
                output=rep(route[-1], b, self.rows),
                measurements=sorted(self.signs[b]),
            )
            for b in "XZ"
        ]
        if not self.body.has_all_flows(flows):
            raise ValueError("bad signed Bell transfer")
        # A reference for each physical input removes assumptions on its
        # stabilizers when counting deterministic internal measurements.
        ref = stim.Circuit()
        for i, v in enumerate(sorted(self.live)):
            ref.append("H", [len(q.ids) + i])
            ref.append("CX", [len(q.ids) + i, v])
        (ref + self.annotated()).detector_error_model()
        count = (ref + self.body).count_determined_measurements()
        # Also exclude a duplicate row masking a missing comparison.
        pivots = {}
        interior = self.detectors[len(self.inputs) : -len(self.outputs)]
        for row in interior:
            remaining = set(row)
            while remaining:
                k = max(remaining)
                if k not in pivots:
                    pivots[k] = remaining
                    break
                remaining ^= pivots[k]
        if count != len(interior) or count != len(pivots):
            raise ValueError("incomplete internal comparison basis")
        return dict(signed_flows=len(flows), determined=count, reports=self.body.num_measurements)


def build(d=7):
    route = path()
    src, dst = route[0], route[-1]
    q = Drive(d, slots=SLOTS, rows=4, live=(src,))
    live = {q.ids[v] for v in q.physical}
    inputs = tuple(sorted(_patch(q, src, 0)))
    prev = {s: {i - len(inputs)} for i, s in enumerate(inputs)}
    signs = {dst: dict(X=set(), Z=set())}
    positions, detectors = [], []
    body = stim.Circuit()

    def detect(t, center, terms):
        positions.append((t, *center))
        detectors.append(sorted(terms))

    for win in (Window(rounds=q.width - q.pitch), *schedule(d)):
        for i, b in win.prep.items():
            for center, (basis, _) in _patch(q, i, q.t).items():
                if b == basis:
                    prev[center] = set()
        singles = (q.live | win.prep.keys()) - {s for pair in win.joins for s in pair}
        parts = [*win.joins, *((i, None) for i in sorted(singles))]
        begin, end = q.t, q.t + (win.rounds or d)
        for fr in q.run(win):
            fr.check(q.width, q.height)
            t, last = fr.t, fr.t + 1 == end
            measured = emit_round(body, q.ids, fr.step)
            _terms(q, win, fr, t == begin, last, measured, signs, route)

            def bits(sites):
                return {measured[r] for r in sites}

            current, following = {}, {}
            for i, j in parts:
                h = 2 * d + 1 if j == i + SLOTS else d
                w = 2 * d + 1 if j is not None and h == d else d
                g = step(h, t, width=w)
                for rows, dest in ((g.contract, current), (g.expand, following)):
                    for center, support in rows.items():
                        dest[_point(q, i, center)] = bits(_point(q, i, v) for v in support)
                if last and j is not None:
                    # Remove the bridge. A shortened check includes the
                    # last measurements of the discarded part of its support.
                    large = _patch(q, i, t + 1, h, w)
                    split = _patch(q, i, t + 1) | _patch(q, j, t + 1)
                    for center in large.keys() - split.keys():
                        del following[center]
                    for center, (_, sites) in split.items():
                        following[center] ^= bits(large[center][1] - sites)
            for center in sorted(prev):
                detect(t, center, prev[center] ^ current[center])
            prev = following
            if last:
                for i, b in win.read.items():
                    for center, (basis, sites) in sorted(_patch(q, i, t + 1).items()):
                        old = prev.pop(center)
                        if basis == b:
                            detect(t, center, old ^ bits(sites))

    outputs = tuple(sorted(_patch(q, dst, q.t)))
    if (
        q.t != q.width
        or q.live != {dst}
        or q.physical != q.data(dst)
        or tuple(sorted(prev)) != outputs
    ):
        raise ValueError("incomplete Bell lap")
    for center in outputs:
        detect(q.t, center, prev[center])
    return BellPort(q, body, inputs, outputs, positions, detectors, signs[dst], live)
