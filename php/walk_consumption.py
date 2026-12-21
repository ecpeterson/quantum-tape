"""Open-input, destructive receiver after the revised 35-lap job.

Drive the actual six layers and overlap the extrapolated Y station. Keep
an open incoming stabilizer port. On each fixed branch a signed product
of records measures X or Y of the incoming encoded patch. No final probe.
"""
import argparse
import json

import stim

from .walk_circuit import append_gate, checks, emit_basis, logical_sites, step
from .walk_drive import Drive, Window
from .walk_y_scaling import launch


def branch(info, record, x, correction=0):
    """Use the ACCEPT X frame (including the final X) and selector lift."""
    return x ^ (sum(int(record[i]) for i in info["selector"]) % 2) ^ correction


def result(info, record, x, z, correction=0):
    """Decode the terminal bit with the input frame and receiver lift sign."""
    j = int(info["negative"])
    return (sum(int(record[i]) for i in info["read"]) % 2) ^ j ^ z ^ (j & x) ^ correction


def receiver(d, install):
    """Return the circuit and signs on raw records, before frame corrections."""
    if install not in (0, 1):
        raise ValueError("expected one receiver choice")
    # Keep the old slot numbers, even when they reach physical stations 4, 5.
    a, b = 6, 0
    drive = Drive(d, slots=7, live=(b,))
    p, w, ids = drive.pitch, drive.width, drive.ids
    first, second = 5*p, 5*p+w
    y = launch(d)
    program = [
        Window(rounds=4*p), Window(prep={a:"X"}, rounds=p),
        Window(joins=((a,b),), read={b:"X"}),
        Window(rounds=w-d),
        Window(joins=((a,b),) if install else (), read={b:"X"}, load=(b,)),
        Window(read={a:"X"}),
    ]
    circuit = stim.Circuit()
    station, y_records = set(), []
    incoming, previous, rows = {}, {}, []
    sign, selector = set(), set()
    last = -1

    def place(slot, joint=False):
        return dict(offset=slot*p, circumference=w, width=2*d+1 if joint else d)

    def detector(bits, expected=0):
        rows.append((expected, tuple(sorted(bits))))
        append_gate(circuit, "DETECTOR", (i-count for i in rows[-1][1]))

    def at_dock(q):
        return (q[0]+5*p, q[1])

    def layer(t, k, active):
        if not second-p <= t < second:
            return
        for op, *sites in y.layers[(t-second+p)*6+k]:
            sites = [at_dock(q) for q in sites]
            if op == "R":
                station.update(sites)
            if not active.isdisjoint(sites):
                raise ValueError("source operation collides with walking data")
            if op == "M":
                y_records.append(circuit.num_measurements)
                station.difference_update(sites)
            append_gate(circuit, op, [ids[q] for q in sites])
        if not active.isdisjoint(station):
            raise ValueError("source storage collides with walking data")

    for window in program:
        for k, frame in enumerate(drive.run(window)):
            frame.check(w, drive.height)
            t = frame.t
            end = k+1 == (window.rounds or d)
            joint = bool(window.joins)
            if t == second:
                count = circuit.num_measurements
                if frame.load != station or len(y_records) != y.num_measurements:
                    raise ValueError("bad Y load")
                for s, items in y.detectors:
                    detector({y_records[i] for i in items}, s)
                for q, items in y.checks.items():
                    previous[at_dock(q)] = {y_records[i] for i in items}
                if install:
                    sign.symmetric_difference_update(y_records[i] for i in y.sign)
            if t == 4*p:
                for q, (axis, _) in checks(d, t, **place(a)).items():
                    if axis == "X":
                        previous[q] = set()

            g = frame.step
            append_gate(circuit, "TICK")
            emit_basis(circuit, ids, g.reset, "R")
            layer(t, 0, frame.active)
            for h, pairs in enumerate(g.cx, 1):
                append_gate(circuit, "TICK")
                append_gate(circuit, "CX", (ids[q] for pair in pairs for q in pair))
                layer(t, h, frame.active)
            append_gate(circuit, "TICK")
            meters = emit_basis(circuit, ids, g.measure, "M")
            layer(t, 5, frame.active)
            count = circuit.num_measurements

            def bits(sites):
                return {meters[q] for q in sites}

            # Pull back through the actual walking masks, matching every
            # check to its predecessor, including an immediate birth or split.
            pieces = (a,) if joint else tuple(i for i in (a,b) if frame.roles[i] != ".")
            after = {}
            for i in pieces:
                where = place(i, joint)
                h = step(d, t, **where)
                for q, part in h.contract.items():
                    if not t:
                        incoming[q] = bits(part)
                    if q in previous:
                        detector(previous.pop(q) ^ bits(part))
                after.update({q: bits(part) for q,part in h.expand.items()})
                if i == b and t >= second:  # discarded Y, no measured label
                    continue
                sign ^= bits(h.observable["X"])
                if i == b and t < first:
                    selector ^= bits(h.observable["Z"])
                if i == a and first <= t < second and install:
                    sign ^= bits(h.observable["Z"])
                if joint and k == 0:
                    # All Z checks between the two canonical columns.
                    parity = set()
                    for (x, z), (axis, _) in checks(d, t, **where).items():
                        if axis == "Z" and 0 < (x-t-a*p) % w <= p:
                            parity ^= bits(h.contract[x,z])
                    if t == first:
                        selector ^= parity
                        last = t
                    else:
                        sign ^= parity
            if previous:
                raise ValueError("lost incoming comparison")
            previous = after

            if joint and end:
                full = checks(d, t+1, **place(a,True))
                smaller = checks(d, t+1, **place(a)) | checks(d, t+1, **place(b))
                previous = {q: after[q] ^ bits(full[q][1] - sites)
                            for q, (_,sites) in smaller.items()}
                bridge = logical_sites(d, "X", t+1, **place(a,True))
                for i in (a,b):
                    bridge -= logical_sites(d, "X", t+1, **place(i))
                sign ^= bits(bridge)
            if end:
                for i in window.read:
                    for q, (axis, sites) in checks(d, t+1, **place(i)).items():
                        expansion = previous.pop(q)
                        if axis == "X":
                            detector(expansion ^ bits(sites))
                    if i == a or joint:
                        sign ^= bits(logical_sites(d, "X", t+1, **place(i)))
    if install:
        sign ^= selector
    if drive.physical or previous or drive.t != second+2*d or last != first:
        raise ValueError("receiver termination")
    return circuit, dict(incoming=incoming, selector=sorted(selector), read=sorted(sign),
                         rows=rows, ids=ids, comparisons=drive.t, last_selector=last,
                         second=second, negative=bool(install))


def verify(d, install):
    c, info = receiver(d, install)
    ids = info["ids"]
    def pauli(b, sites):
        p = stim.PauliString(c.num_qubits)
        for q in sites:
            p[ids[q]] = b
        return p
    port = [stim.Flow(input=pauli(b, sites), measurements=sorted(info["incoming"][q]))
            for q, (b,sites) in checks(d).items()]
    x = pauli("X", logical_sites(d, "X"))
    z = pauli("Z", logical_sites(d, "Z"))
    observable = -1j*x*z if install else x
    flow = stim.Flow(input=observable, measurements=info["read"])
    if not c.has_all_flows([flow, *port]):
        raise ValueError("incorrect signed measurement or input port", d, install)
    # Bell-reference every physical input to check detector determinism
    # for arbitrary incoming data and count all determined measurements.
    ref = stim.Circuit()
    for i, q in enumerate(sorted(Drive(d, slots=7, live=(0,)).physical)):
        aux = c.num_qubits+i
        ref.append("H", [aux])
        ref.append("CX", [aux, ids[q]])
    full = ref+c
    full.detector_error_model()
    if full.count_determined_measurements() != c.num_detectors:
        raise ValueError("incomplete detector basis")
    sample = full.reference_sample()
    if any(sum(int(sample[i]) for i in row)%2 != s for s, row in info["rows"]):
        raise ValueError("wrong detector sign")
    return dict(d=d, branch="S" if install else "DUMP", measures="-Y" if install else "X",
                comparisons=info["comparisons"], detectors=c.num_detectors,
                incoming=len(port), raw_terms=len(info["read"]),
                selector_terms=len(info["selector"]), last_selector=info["last_selector"],
                next_dock=info["second"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--distances", nargs="+", type=int, default=[3,5,7,9])
    print(json.dumps([verify(d, j) for d in parser.parse_args().distances for j in (0,1)], indent=2))
