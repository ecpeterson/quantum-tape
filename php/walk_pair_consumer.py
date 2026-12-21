"""Open two-lap computer channel after a T resource reaches D5.

The physical input order is D0..D5. The computer has already put parity on
D4. A first ZZ injection consumes D5. A stationary Y launch fills the empty
dock for S or discard while the host programs the same CX(0,4) return on
both branches.

Bits 0..4 and 5..9 are the output X and Z frame discrepancies. Bit 10 is
the reported input ZZ discrepancy. Write X^x Z^z for an incoming D4 frame
and X^u Z^v for the incoming D5 frame. For a fixed S installation j, add
v XOR j*x to z, propagate all five frames through CX(0,4), then add the
ten output bits. Add x XOR u to the selector discrepancy separately.
This convention takes the ideal parity a in the input frame. Up to the
returned frame and the second CNOT, the data map at the dock is
diag(r[a], i**j r[1-a]) for the incoming resource r.
"""

from dataclasses import dataclass

import stim

from .walk_address import compile_gate, decode
from .walk_circuit import logical_sites, step
from .walk_drive import Drive, Window
from .walk_program import dock_window, parallel
from .walk_source import source
from .walk_teleport_circuit import Circuit, _Build
from .walk_tile import _lower_x

TARGET, RESOURCE = 4, 5
SELECT = 1 << 10


def schedule(d, install):
    """Compute-only projection of walk_address_parity.stages, laps 36 and 37."""
    lap = 14 * (d + 1)
    yield Window(((TARGET, RESOURCE),), read={RESOURCE: "X"})
    yield Window(rounds=lap - d)
    words = list(decode(compile_gate("CX", 0, TARGET)))
    words[0] = parallel(words[0], dock_window("S" if install else "DUMP"))
    yield from words
    yield Window(rounds=lap - d * len(words))


@dataclass
class Consumer:
    d: int
    install: int
    channel: Circuit
    pos: list
    inputs: tuple
    outputs: tuple
    live: set
    rows: int

    def annotated(self, p=0):
        return self.channel.annotated(p)

    def elementary(self):
        """Independent data and readout probes for the decoder graph.

        The Y source has a ten-layer clock before its final transition.
        Outside this region the cut follows every sixth elementary layer.
        """
        pitch = self.channel.pitch
        handoff = 6 * 7 * pitch
        cuts = {handoff - 13 - 10 * i for i in range(self.d // 2 + 1)}
        out = stim.Circuit()
        tick = 0
        live = set(self.live)

        def close():
            if tick == 0 or (tick % 6 and tick not in cuts):
                return
            sites = []
            for q in live:
                row, col = divmod(q, self.channel.period)
                stationary = (
                    handoff - 6 * pitch < tick <= handoff
                    and row < pitch
                    and 5 * pitch <= 2 * col < 6 * pitch
                )
                cut = (tick in cuts or tick == handoff) if stationary else tick % 6 == 0
                if cut:
                    sites.append(q)
            for axis in "XZ":
                if sites:
                    out.append(axis + "_ERROR", sorted(sites), 0.001)

        ideal = self.annotated().without_noise()
        closed = False
        for op in ideal:
            if op.name == "TICK":
                close()
                tick += 1
            elif tick == 2 * handoff and op.name == "OBSERVABLE_INCLUDE" and not closed:
                close()
                closed = True
            if op.name in ("R", "RX"):
                live.update(q.value for q in op.targets_copy())
            if op.name in ("M", "MX"):
                sites = op.targets_copy()
                live.difference_update(q.value for q in sites)
                out.append(op.name, sites, 0.001)
            else:
                out.append(op)
        if not closed or tick != 6 * self.rows or out.without_noise() != ideal:
            raise ValueError("invalid consumer cuts")
        return out

    def verify(self):
        """Signed channel checks, prefix causality and independent detector rank count."""
        c = self.channel
        flows = []
        for mask, old, _, new, negative in c.flows:
            before, after = c.pauli(old, 0), c.pauli(new, self.rows)
            flow = stim.Flow(
                input=-before if negative else before,
                output=after,
                measurements=sorted(c.signs[mask]),
            )
            if mask == SELECT:
                if not c.body[: c.cut].has_flow(flow):
                    raise ValueError("selector unavailable at the first comparison")
            flows.append(flow)
        # All input checks must be read in the opening comparison, even
        # at the D4-D5 seam. These signs stitch to the preceding lap.
        checks = []
        for i, (axis, sites) in enumerate(c.inputs.values()):
            op = stim.PauliString(len(c.ids))
            for q in sites:
                op[c.ids[q]] = axis
            checks.append(stim.Flow(input=op, measurements=sorted(c.detectors[i] - {-i - 1})))
        if not c.body[: c.cut].has_all_flows(checks):
            raise ValueError("incorrect incoming consumer check")
        if not c.body.has_all_flows(flows):
            bad = next(
                mask
                for flow, (mask, *_) in zip(flows, c.flows, strict=True)
                if not c.body.has_flow(flow)
            )
            raise ValueError(f"bad consumer sign mask {bad}")
        if {c.records[i][0] for i in c.signs[SELECT]} != {0}:
            raise ValueError("late selector report")
        self.annotated().detector_error_model()
        ref = stim.Circuit()
        for k, q in enumerate(sorted(self.live)):
            ref.append("H", [len(c.ids) + k])
            ref.append("CX", [len(c.ids) + k, q])
        determined = (ref + c.body).count_determined_measurements()
        if determined != len(self.pos) - len(self.inputs) - len(self.outputs):
            raise ValueError("missing internal comparisons")
        return dict(
            d=self.d,
            install=self.install,
            flows=len(flows),
            rows=self.rows,
            reports=len(c.records),
            determined=determined,
            detectors=len(self.pos),
            selector_terms=len(c.signs[SELECT]),
        )


class _Computer(_Build):
    """Reuse the receiver's physical gate emitter and moving rectangle geometry."""

    def __init__(self, d, install):
        self.drive = Drive(d, slots=7, live=range(6))
        self.d, self.p, self.w = d, self.drive.pitch, self.drive.width
        self.install = install
        self.c = stim.Circuit()
        self.inputs = {q: v for i in range(6) for q, v in sorted(self.patch(i, 0).items())}
        self.prev = {q: {-1 - i} for i, q in enumerate(self.inputs)}
        self.trans = {i: dict(X=set(), Z=set()) for i in range(6)}
        self.pos, self.records, self.detectors, self.frames = [], [], [], []
        self.source, self.occupied, self.yrecords = source(d), set(), []
        self.selector = None
        self.split = self.control = None

    def layer(self, t, k, active):
        if not self.w - self.p <= t < self.w:
            return
        for op, *sites in self.source.layers[6 * (t - self.w + self.p) + k]:
            mapped = [(x + RESOURCE * self.p, y) for x, y in sites]
            if not active.isdisjoint(mapped):
                raise ValueError("collision with the stationary Y source")
            if op == "R":
                self.occupied.update(mapped)
            if op == "M":
                self.yrecords.append(self.c.num_measurements)
                self.records.append((t, *mapped[0]))
                self.occupied.difference_update(mapped)
            self.c.append(op, [self.drive.ids[q] for q in mapped])
        if not active.isdisjoint(self.occupied):
            raise ValueError("collision with Y storage")

    def load_y(self, fr):
        if fr.load != self.occupied or self.source.num_measurements != len(self.yrecords):
            raise ValueError("wrong Y interface")

        def bits(row):
            return {self.yrecords[i] for i in row}

        for _, row in self.source.detectors:
            terms = bits(row)
            t, x, y = self.records[max(terms)]
            self.detect(t, (x, y), terms)
        for (x, y), row in self.source.checks.items():
            self.prev[x + RESOURCE * self.p, y] = bits(row)
        self.trans[RESOURCE] = dict(X=bits(self.source.sign), Z=set())
        self.occupied.clear()

    def window(self, win):
        start, d = self.drive.t, self.d
        for i, b in win.prep.items():
            self.trans[i] = dict(X=set(), Z=set())
            self.prev.update(
                {q: set() for q, (axis, _) in self.patch(i, start).items() if axis == b}
            )
        seams = {}
        for fr in self.drive.run(win):
            fr.check(self.w, 2 * self.p)
            t = fr.t
            first, last = t == start, t == start + (win.rounds or d) - 1
            if fr.load:
                self.load_y(fr)
            meters = self.emit(fr)
            live = sorted(self.trans)
            self.frames.append(
                dict(
                    live=live,
                    joins=win.joins,
                    prep=win.prep if first else {},
                    read=win.read if last else {},
                )
            )
            singles = sorted(set(live) - {i for pair in win.joins for i in pair})
            after = {}

            def bits(sites):
                return {meters[q] for q in sites}

            for i, j in [*((s, None) for s in singles), *win.joins]:
                joint = j is not None
                vert = joint and j - i == 7
                same, other = ("X", "Z") if vert else ("Z", "X")
                h, w = (2 * d + 1 if vert else d), (2 * d + 1 if joint and not vert else d)
                g = step(h, t, width=w)

                def moved(sites):
                    return bits(self.point(i, q) for q in sites)

                current = {self.point(i, q): moved(s) for q, s in g.contract.items()}
                after.update({self.point(i, q): moved(s) for q, s in g.expand.items()})
                if first and joint:
                    left, right = self.patch(i, t), self.patch(j, t)
                    parity = self.trans[i][same] ^ self.trans[j][same]
                    for q in current.keys() - left.keys() - right.keys():
                        parity ^= current[q]
                    for q, (axis, _) in left.items():
                        if axis == same:
                            parity ^= current[q]
                    seams[i, j] = parity
                if not t:
                    for q in self.inputs:
                        if q in current:
                            self.detect(t, q, self.prev.pop(q) ^ current[q])
                for q in sorted(current.keys() & self.prev.keys()):
                    self.detect(t, q, self.prev.pop(q) ^ current[q])
                for axis in "XZ":
                    self.trans[i][axis] ^= moved(g.observable[axis])
                if joint:
                    extra = (
                        ((x + t - t % 2, y) for x, y in _lower_x(d, t % 2))
                        if vert
                        else g.observable["ZR"]
                    )
                    self.trans[j][same] ^= moved(extra)
                if last and joint:
                    large = self.patch(i, t + 1, h, w)
                    small = self.patch(i, t + 1) | self.patch(j, t + 1)
                    for q in large.keys() - small.keys():
                        del after[q]
                    for q, (_, sites) in small.items():
                        after[q] ^= bits(large[q][1] - sites)
                    x, y = (1, 2 * d + 1) if vert else (2 * d + 1, 1)
                    bridge = self.point(i, (x + t + 1, y + (t + 1) % 2))
                    self.trans[i][other] ^= bits([bridge])
            if self.prev:
                raise ValueError("lost stabilizer at consumer cut")
            if t == 0:
                self.cut = len(self.c)
            self.prev = after
            if last:
                reads = {}
                for i, b in win.read.items():
                    for q, (axis, sites) in self.patch(i, t + 1).items():
                        previous = self.prev.pop(q)
                        if b == axis:
                            self.detect(t, q, previous ^ bits(sites))
                    line = (self.point(i, q) for q in logical_sites(d, b, t + 1))
                    reads[i] = self.trans.pop(i)[b] ^ bits(line)
                self.finish_window(seams, reads)

    def finish_window(self, seams, reads):
        # Every quantity in trans is the signed increment on the indicated
        # logical representative. Z contributes an X error and vice versa.
        for (i, j), parity in seams.items():
            if (i, j) == (TARGET, RESOURCE):
                if self.selector is None:
                    self.selector = parity
                else:
                    self.trans[i]["X"] ^= parity
                self.trans[i]["X"] ^= reads[j]
            elif i not in reads and j not in reads:
                self.split = parity
            elif self.split is not None and j - i == 1:
                self.control = parity
                self.trans[i]["X"] ^= reads[j]
            elif self.control is not None:
                self.trans[i]["X"] ^= self.split ^ parity
                self.trans[i]["Z"] ^= self.control ^ reads[j]
                self.split = self.control = None
            else:
                src, dst = (i, j) if i in reads else (j, i)
                same, other = ("X", "Z") if j - i == 7 else ("Z", "X")
                self.trans[dst][same] ^= parity
                self.trans[dst][other] ^= reads[src]

    def finish(self):
        t = self.drive.t
        if t != 2 * self.w or set(self.trans) != set(range(5)) or self.split is not None:
            raise ValueError("incomplete consumer")
        outputs = {q: v for i in range(5) for q, v in sorted(self.patch(i, t).items())}
        if outputs.keys() != self.prev.keys():
            raise ValueError("incorrect final stabilizers")
        for q in outputs:
            self.detect(t, q, self.prev[q])
        # Restore time order after adding stationary source comparisons.
        order = sorted(range(len(self.pos)), key=lambda i: self.pos[i][0])
        positions = [self.pos[i] for i in order]
        detectors = [self.detectors[i] for i in order]
        signs = {SELECT: self.selector}
        flows = [(SELECT, [(TARGET, "Z"), (RESOURCE, "Z")], [], [], False)]
        for i in range(5):
            for axis, bit in (("Z", i), ("X", 5 + i)):
                before = [(i, axis)]
                if i == TARGET and axis == "Z":
                    before.append((0, "Z"))
                if i == 0 and axis == "X":
                    before.append((TARGET, "X"))
                negative = False
                if (TARGET, "X") in before:
                    before.remove((TARGET, "X"))
                    before.extend([(TARGET, "Y" if self.install else "X"), (RESOURCE, "X")])
                    negative = bool(self.install)
                flows.append((1 << bit, before, [], [(i, axis)], negative))
                signs[1 << bit] = self.trans[i][axis]
        c = Circuit(
            self.d,
            0,
            "computer",
            self.install,
            self.c,
            self.drive.ids,
            self.inputs,
            outputs,
            detectors,
            positions,
            self.records,
            self.frames,
            signs,
            flows,
            self.cut,
            set(),
        )
        live = {c.ids[q] for _, sites in c.inputs.values() for q in sites}
        return Consumer(self.d, self.install, c, c.pos, tuple(c.inputs), tuple(outputs), live, t)


def build(d, install):
    if install not in (0, 1):
        raise ValueError("expected discard (0) or S (1)")
    builder = _Computer(d, install)
    for win in schedule(d, install):
        builder.window(win)
    return builder.finish()
