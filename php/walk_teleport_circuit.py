"""Two walking laps from the ACCEPT port to a returned, entangled data qubit.

Compile physical gates with Drive. Construct comparisons and signed Pauli
products independently, using the constituent rectangles of each window.
The only perfect checks are open port variables and final scoring probes.
"""

from dataclasses import dataclass

import stim

from .walk_circuit import checks, emit_basis, logical_sites, step
from .walk_drive import Drive, Window
from .walk_faults import _noisy
from .walk_tile import _lower_x
from .walk_y_scaling import launch

A, T = 6, 0
# In order: the pre-branch ZZ selector and three final signed correlations.
SELECT, ZZ, Z, X = 1, 2, 4, 8


def route(links):
    """Odd horizontal run, one vertical edge. All addresses move with the tape."""
    if links not in (1, 2, 3):
        raise ValueError("one, two or three Bell links fit on this pair of tapes")
    return (*range(14 - 2 * links, 14), A)


def matching(path, prepare):
    i = int(prepare)
    pairs, basis = [], {}
    for a, b in zip(path[i::2], path[i + 1 :: 2]):
        a, b = sorted((a, b))
        pairs.append((a, b))
        basis[a] = basis[b] = "Z" if b - a == 7 else "X"
    return Window(tuple(pairs), prep=basis) if prepare else Window(tuple(pairs), read=basis)


def schedule(d, links, reference, install):
    """install=None runs the identity control for exactly the same duration."""
    path = route(links)
    p, data = 2 * d + 2, path[0]
    ref = data - 1
    if reference == "tape":
        yield "Reference pair", Window(((ref, data),), {ref: "X", data: "X"})
        yield "Memory", Window(rounds=4 * p - d)
    elif reference == "ideal":
        yield "Memory", Window(rounds=4 * p)
    else:
        raise ValueError("expected tape or ideal reference")
    yield "Prepare links", matching(path, True)
    yield "Bell read", matching(path, False)
    yield "Arrival", Window(rounds=2)
    if install is None:
        yield "Memory", Window(rounds=8 * p)
    else:
        yield "T injection", Window(((A, T),), read={T: "X"})
        yield "Feedback", Window(rounds=6 * p - d)
        yield "Y launch", Window(rounds=p)
        yield (
            "S correction" if install else "Discard Y",
            Window(((A, T),) if install else (), read={T: "X"}, load=(T,)),
        )
        yield "Alignment", Window(rounds=p - d)
    yield "Return links", matching(path[::-1], True)
    yield "Return read", matching(path[::-1], False)
    yield "Home", Window(rounds=2)


@dataclass
class Circuit:
    d: int
    links: int
    reference: str
    install: int | None
    body: stim.Circuit
    ids: dict
    inputs: dict
    outputs: dict
    detectors: list
    positions: list
    records: list
    frames: list
    signs: dict
    # (bit mask, input lines, intermediate lines, output lines, constant sign)
    flows: list
    cut: int
    reference_step: set

    @property
    def pitch(self):
        return 2 * self.d + 2

    @property
    def period(self):
        return 7 * (self.d + 1)

    @property
    def pos(self):
        return [(t, x // 2, y // 2) for t, x, y in self.positions]

    def line(self, i, b, t):
        return {
            (q[0], q[1] + (i // 7) * self.pitch)
            for q in logical_sites(
                self.d, b, t, offset=(i % 7) * self.pitch, circumference=2 * self.period
            )
        }

    def factors(self, i, b, t):
        if b != "Y":
            return [(b, q) for q in sorted(self.line(i, b, t))]
        x, z = self.line(i, "X", t), self.line(i, "Z", t)
        return [("Y" if q in x & z else "X" if q in x else "Z", q) for q in sorted(x | z)]

    def pauli(self, lines, t):
        result = stim.PauliString(len(self.ids))
        for i, b in lines:
            for axis, q in self.factors(i, b, t):
                result[self.ids[q]] = axis
        return result

    def verify(self, *, check_inputs=True):
        """Check signed flows on the emitted gates, including the S branch's minus."""
        flows = []
        t = len(self.frames)
        for mask, old, mid, new, negative in self.flows:
            if mid:
                # R is disjoint from the T seam. Transport it through the
                # very first comparison and verify the measured selector
                # with all subsequent T and S instructions removed.
                flow = stim.Flow(
                    input=self.pauli(old, 0),
                    output=self.pauli(mid, 5 * self.pitch + 1),
                    measurements=sorted(self.signs[mask] ^ self.reference_step),
                )
                if not self.body[: self.cut].has_flow(flow):
                    raise ValueError("incorrect pre-branch selector")
                continue
            a, b = self.pauli(old, 0), self.pauli(new, t)
            flows.append(
                stim.Flow(
                    input=-a if negative else a, output=b, measurements=sorted(self.signs[mask])
                )
            )
        for i, (q, (b, sites)) in enumerate(self.inputs.items()):
            if not check_inputs:
                break
            op = stim.PauliString(len(self.ids))
            for v in sites:
                op[self.ids[v]] = b
            flows.append(stim.Flow(input=op, measurements=sorted(self.detectors[i] - {-i - 1})))
        if not self.body.has_all_flows(flows):
            bad = next(f for f in flows if not self.body.has_flow(f))
            raise ValueError(f"incorrect teleportation flow {str(bad)[:120]}")
        # Determinism of every detector AND of the intermediate annotated
        # selector is checked by Stim in the signed, open-port circuit.
        tagged = self.annotated()
        tagged.detector_error_model()
        # Bell-reference every input data site to count deterministic
        # measurement constraints with no assumptions on incoming checks.
        ref = stim.Circuit()
        data = {q for _, sites in self.inputs.values() for q in sites}
        for i, q in enumerate(sorted(data)):
            ref.append("H", [len(self.ids) + i])
            ref.append("CX", [len(self.ids) + i, self.ids[q]])
        determined = (ref + self.body).count_determined_measurements()
        if determined != len(self.detectors) - len(self.inputs) - len(self.outputs):
            raise ValueError("incomplete internal comparison basis")
        if self.install is not None:
            last = max(self.records[i][0] for i in self.signs[SELECT])
            if last != 5 * self.pitch:
                raise ValueError("selector not available at start of T surgery")
        return dict(
            links=self.links,
            d=self.d,
            reference=self.reference,
            install=self.install,
            comparisons=t,
            determined=determined,
            ports=len(self.inputs),
            output_checks=len(self.outputs),
            reports=len(self.records),
            verified_inputs=check_inputs,
        )

    def _probe(self, checks):
        products = [
            "*".join(b + str(self.ids[q]) for q in sorted(sites)) for b, sites in checks.values()
        ]
        return ["MPP " + " ".join(products)] if products else []

    def annotated(self, p=0.0):
        """Non-invasive OBSERVABLE_INCLUDE Pauli targets define error labels.

        No intermediate logical measurement or logical feedback gate is
        inserted. Negative detector indices identify the ordered input checks.
        """
        if not 0 <= p < 0.1:
            raise ValueError("bad probability")
        a, b, c = [], [], []
        for mask, old, mid, new, _ in self.flows:
            for lines, when, dest in (
                (old, 0, a),
                (mid, 5 * self.pitch, b),
                (new, len(self.frames), c),
            ):
                terms = [
                    axis + str(self.ids[q])
                    for i, basis in lines
                    for axis, q in self.factors(i, basis, when)
                ]
                if terms:
                    dest.append(f"OBSERVABLE_INCLUDE({mask.bit_length() - 1}) " + " ".join(terms))
        live = {self.ids[q] for _, sites in self.inputs.values() for q in sites}
        body, live = _noisy(str(self.body).splitlines(), p, p / 10, live, None, ())
        if live != {self.ids[q] for _, sites in self.outputs.values() for q in sites}:
            raise ValueError("scoring port mismatch")
        if b:
            k = [i for i, line in enumerate(body) if line == "TICK"][30 * self.pitch]
            body[k:k] = b
        n = len(self.records)

        def rec(indices):
            return " ".join(
                f"rec[{i - n if i >= 0 else -i - 1 - len(self.inputs) - n}]"
                for i in sorted(indices)
            )

        for mask, indices in self.signs.items():
            c.append(f"OBSERVABLE_INCLUDE({mask.bit_length() - 1}) " + rec(indices))
        c += ["DETECTOR " + rec(indices) for indices in self.detectors[: -len(self.outputs)]]
        c += self._probe(self.outputs)
        for j, indices in enumerate(self.detectors[-len(self.outputs) :]):
            terms = [
                *(f"rec[{i - n - len(self.outputs)}]" for i in sorted(indices)),
                f"rec[{j - len(self.outputs)}]",
            ]
            c.append("DETECTOR " + " ".join(terms))
        return stim.Circuit("\n".join(self._probe(self.inputs) + a + body + c))


class _Build:
    def __init__(self, d, links, reference, install):
        self.d, self.p, self.w = d, 2 * d + 2, 7 * (2 * d + 2)
        self.links = links
        self.path = route(links)
        self.data = self.path[0]
        self.ref = self.data - 1 if reference == "tape" else None
        self.install, self.reference = install, reference
        initial = ([T] if install is not None else []) + ([self.data] if self.ref is None else [])
        self.drive = Drive(d, slots=7, live=initial)
        self.c = stim.Circuit()
        self.inputs = {q: v for i in initial for q, v in sorted(self.patch(i, 0).items())}
        self.prev = {q: {-k - 1} for k, q in enumerate(self.inputs)}
        self.order = list(self.inputs)
        self.trans = {i: dict(X=set(), Z=set()) for i in initial}
        self.pos, self.records, self.detectors, self.frames = [], [], [], []
        self.source, self.occupied, self.yrecords = launch(d), set(), []
        self.selector, self.cut, self.reference_step = set(), 0, set()

    def point(self, i, q):
        return ((i % 7 * self.p + q[0]) % self.w, (i // 7) * self.p + q[1])

    def patch(self, i, t, h=None, w=None):
        return {
            self.point(i, q): (b, {self.point(i, r) for r in sites})
            for q, (b, sites) in checks(h or self.d, t, width=w or self.d).items()
        }

    def detect(self, t, q, terms):
        self.pos.append((t, *q))
        self.detectors.append(terms)

    def layer(self, t, k, active):
        if self.install is None or not 11 * self.p <= t < 12 * self.p:
            return
        for op, *sites in self.source.layers[6 * (t - 11 * self.p) + k]:
            mapped = [(x + 5 * self.p, y) for x, y in sites]
            if not active.isdisjoint(mapped):
                raise ValueError("Y launch overlaps moving patch")
            if op == "R":
                self.occupied.update(mapped)
            if op == "M":
                self.yrecords.append(self.c.num_measurements)
                self.records.append((t, *mapped[0]))
                self.occupied.difference_update(mapped)
            self.c.append(op, [self.drive.ids[q] for q in mapped])
        if not active.isdisjoint(self.occupied):
            raise ValueError("Y storage overlaps data")

    def emit(self, fr):
        meters = {}
        for k in range(6):
            self.c.append("TICK")
            g = fr.step
            if k == 0:
                emit_basis(self.c, self.drive.ids, g.reset, "R")
            elif k < 5:
                gates = g.cx[k - 1]
                self.c.append("CX", [self.drive.ids[q] for pair in gates for q in pair])
            else:
                meters = emit_basis(self.c, self.drive.ids, g.measure, "M")
                self.records.extend((fr.t, *q) for q in meters)
            self.layer(fr.t, k, fr.active)
        if self.c.num_measurements != len(self.records):
            raise ValueError("out of order records")
        return meters

    def load_y(self, fr):
        if fr.load != self.occupied or self.source.num_measurements != len(self.yrecords):
            raise ValueError("wrong Y interface")

        def ys(row):
            return {self.yrecords[i] for i in row}

        for _, row in self.source.detectors:
            terms = ys(row)
            t, x, y = self.records[max(terms)]
            self.detect(t, (x, y), terms)
        for (x, y), row in self.source.checks.items():
            self.prev[x + 5 * self.p, y] = ys(row)
        self.trans[T] = dict(X=ys(self.source.sign), Z=set())
        self.occupied.clear()

    def window(self, phase, win):
        """Carry line signs on surviving squares, and telescope them on each path."""
        start, d = self.drive.t, self.d
        for i, b in win.prep.items():
            self.trans[i] = dict(X=set(), Z=set())
            self.prev.update(
                {q: set() for q, (basis, _) in self.patch(i, start).items() if b == basis}
            )
        prep = phase in ("Prepare links", "Return links")
        read = phase in ("Bell read", "Return read")
        if prep:
            self.bell = dict(X=set(), Z=set())
        towards = phase in ("Prepare links", "Bell read")
        for fr in self.drive.run(win):
            fr.check(self.w, 2 * self.p)
            t = fr.t
            first, last = t == start, t == start + (win.rounds or d) - 1
            if fr.load:
                self.load_y(fr)
            live = sorted(self.trans)
            self.frames.append(
                dict(
                    phase=phase,
                    live=live,
                    joins=list(win.joins),
                    prep=list(win.prep) if first else [],
                    read=list(win.read) if last else [],
                )
            )
            singles = sorted(set(live) - {x for pair in win.joins for x in pair})
            if t == 5 * self.p:
                if self.ref is not None:
                    # Choose the incoming data frame relative to R at the
                    # instant the selector is measured. R keeps walking.
                    self.trans[A]["Z"] ^= self.trans[self.ref]["Z"]
                    self.trans[self.ref]["Z"] = set()
            meters = self.emit(fr)

            def bits(sites):
                return {meters[q] for q in sites}

            after = {}
            for i, j in [*((i, None) for i in singles), *win.joins]:
                joint = j is not None
                vert = joint and j - i == 7
                b = "X" if vert else "Z"
                other = "Z" if vert else "X"
                h, w = (2 * d + 1 if vert else d), (2 * d + 1 if joint and not vert else d)
                g = step(h, t, width=w)

                def moved(sites):
                    return bits(self.point(i, q) for q in sites)

                current = {self.point(i, q): moved(s) for q, s in g.contract.items()}
                after.update({self.point(i, q): moved(s) for q, s in g.expand.items()})
                if first and joint:
                    left, right = self.patch(i, t), self.patch(j, t)
                    parity = self.trans[i][b] ^ self.trans[j][b]
                    for q in current.keys() - left.keys() - right.keys():
                        parity ^= current[q]
                    for q, (axis, _) in left.items():
                        if axis == b:
                            parity ^= current[q]
                    if prep or read:
                        self.bell[b] ^= parity
                    elif phase == "Reference pair":
                        self.trans[j][b] ^= parity
                    elif phase == "T injection":
                        self.selector = parity
                    elif phase == "S correction":
                        self.trans[A]["X"] ^= parity
                    else:
                        raise ValueError(phase)
                if not t:
                    # The receiver must expose the ACCEPT probes first,
                    # even with a simultaneous independent Bell birth.
                    for q in list(self.order):
                        if q in current:
                            self.order.remove(q)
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
                    self.trans[j][b] ^= moved(extra)
                if last and joint:
                    large = self.patch(i, t + 1, h, w)
                    small = self.patch(i, t + 1) | self.patch(j, t + 1)
                    for q in large.keys() - small.keys():
                        del after[q]
                    for q, (_, sites) in small.items():
                        after[q] ^= bits(large[q][1] - sites)
                    bridge = (1 if vert else 2 * d + 1, 2 * d + 1 if vert else 1)
                    site = self.point(i, (bridge[0] + t + 1, bridge[1] + (t + 1) % 2))
                    self.trans[i][other] ^= bits([site])
            if self.prev or self.order:
                raise ValueError("lost comparison across cut")
            self.prev = after
            if t == 5 * self.p and self.ref is not None:
                self.cut = len(self.c)
                self.reference_step = self.trans[self.ref]["Z"].copy()
            if last:
                for i, b in win.read.items():
                    for q, (axis, sites) in self.patch(i, t + 1).items():
                        old = self.prev.pop(q)
                        if axis == b:
                            self.detect(t, q, old ^ bits(sites))
                    line = (self.point(i, q) for q in logical_sites(d, b, t + 1))
                    sign = self.trans.pop(i)[b] ^ bits(line)
                    if read:
                        self.bell[b] ^= sign
                    elif phase != "Discard Y":
                        self.trans[A][b] ^= sign
                if read:
                    dest = A if towards else self.data
                    for b in "XZ":
                        self.trans[dest][b] ^= self.bell[b]

    def finish(self):
        d, t = self.d, self.drive.t
        if t != 14 * self.p or set(self.trans) != {
            i for i in (self.ref, self.data) if i is not None
        }:
            raise ValueError("wrong returning bays")
        outputs = {q: v for i in sorted(self.trans) for q, v in sorted(self.patch(i, t).items())}
        if outputs.keys() != self.prev.keys():
            raise ValueError("unmatched output stabilizers")
        for q in outputs:
            self.detect(t, q, self.prev[q])
        r = self.trans.get(self.ref, dict(X=set(), Z=set()))
        data = self.trans[self.data]
        # The measured logical instrument has three closed comparisons:
        # ZZ_out, Z_T -> Z_R, and X_T (or -Y_T) -> X_R X_D.  With an
        # ideal external reference, move R through the input Bell state.
        signs = {ZZ: r["Z"] ^ data["Z"], X: r["X"] ^ data["X"]}
        flows = []

        def add(mask, before, after, ref_basis, intermediate=False, negative=False):
            mid = []
            if self.ref is None:
                before.append((self.data, ref_basis))
            else:
                (mid if intermediate else after).append((self.ref, ref_basis))
            flows.append((mask, before, mid, after, negative))

        add(ZZ, [], [(self.data, "Z")], "Z")
        old = []
        if self.install is not None:
            signs[SELECT] = self.selector
            signs[Z] = self.selector ^ r["Z"]
            add(SELECT, [(T, "Z")], [], "Z", intermediate=True)
            add(Z, [(T, "Z")], [], "Z")
            old = [(T, "Y" if self.install else "X")]
            if self.install:
                signs[X] ^= self.selector
        add(X, old, [(self.data, "X")], "X", negative=bool(self.install))
        return Circuit(
            d,
            self.links,
            self.reference,
            self.install,
            self.c,
            self.drive.ids,
            self.inputs,
            outputs,
            self.detectors,
            self.pos,
            self.records,
            self.frames,
            signs,
            flows,
            self.cut,
            self.reference_step,
        )


def compile_receiver(d, install, *, links=2, reference="tape"):
    if install not in (None, 0, 1):
        raise ValueError("install must be None (memory), 0 or 1")
    build = _Build(d, links, reference, install)
    for phase, window in schedule(d, links, reference, install):
        build.window(phase, window)
    return build.finish()
