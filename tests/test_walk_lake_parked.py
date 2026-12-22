"""Parked extraction channels and a moving–parked–moving XX experiment."""

import unittest
from importlib.util import find_spec
from itertools import product

from php.walk_circuit import Step, checks, emit_round, logical_sites, step
from php.walk_lake_rect import PARKED, Sampler, _PAULIS, _plan

HAVE = all(find_spec(name) for name in ("stim", "numpy", "pymatching"))


def _docked_xx(d, basis):
    """An independent signed Stim experiment with two different approach times.

    Two strips of circumference 3P and 4P wrap onto the bridge at x=0.
    A arrives two rounds before B. Both park during surgery, then walk
    away. Close the circuit in X to test both X outputs and the XX meter,
    or in Z to test the surviving joint Z parity including the split bit.
    """
    import stim
    from php.walk_faults import _noisy

    pitch = 2 * d + 2
    start, stop = 4, 4 + d + 1
    end = stop + 2
    circuit = stim.Circuit()
    ids, detectors = {}, []
    frames = [set(), set()]
    links = set()

    def patch(i, t):
        arrival = 2 + 2 * i
        x = (min(t - arrival, 0) + max(t - stop, 0)) % ((3 + i) * pitch)
        return x, (3 + i) * pitch

    def place(i, q):
        return q[0], q[1] + i * pitch

    def squares(t):
        out = {}
        for i in range(2):
            r, length = patch(i, t)
            for q, (b, support) in checks(d, r, circumference=length).items():
                out[place(i, q)] = b, {place(i, s) for s in support}
        return out

    def lines(i, t):
        r, length = patch(i, t)
        return {place(i, q) for q in logical_sites(d, basis, r, circumference=length)}

    previous = {q: set() for q, (b, _) in squares(0).items() if b == basis}
    for t in range(end):
        joined = start <= t < stop
        reset, measure, cx = {}, {}, [[], [], [], []]
        contract, expand, logical = {}, {}, {}
        for i in range(1 if joined else 2):
            r, length = patch(i, t)
            parked = patch(i, t + 1)[0] == r
            if joined:
                g = step(2 * d + 1, width=d, stationary=True)
            else:
                g = step(d, r, circumference=length, stationary=parked)
            # Emit gates from the sparse fault plan, but derive signs
            # separately from the actual laboratory step.
            plan = _plan(
                d, "vertical" if joined else "single", PARKED if parked else r % 2,
                basis if t == 0 else None, basis if t + 1 == end else None,
                t == start, t + 1 == stop,
            )
            for k, op, sites in plan.locations:
                qs = tuple(place(i, ((x + r) % length, y + r % 2)) for x, y in sites)
                if op == "CX":
                    cx[k - 1].append(qs)
                elif op != "I":
                    (reset if k == 0 else measure)[qs[0]] = "X" if op.endswith("X") else "Z"
            for src, dst in ((g.contract, contract), (g.expand, expand)):
                dst.update({place(i, q): {place(i, s) for s in qs} for q, qs in src.items()})
            logical[i] = {place(i, q) for q in g.observable[basis]}
        for q in sorted(reset):
            ids.setdefault(q, len(ids))
        for layer in cx:
            for a, b in layer:
                if a[1] // pitch != b[1] // pitch:
                    assert joined
                    links.add(tuple(sorted((a, b))))
        m = emit_round(circuit, ids, Step(reset, cx, measure, {}, {}, {}))
        current = {q: {m[s] for s in qs} for q, qs in contract.items()}
        detectors.extend(bits ^ current[q] for q, bits in previous.items())
        if t == start and basis == "X":
            # Move the facing-edge parity to the upper logical X line.
            meter = frames[0] ^ frames[1]
            for q in current.keys() - previous.keys():
                meter ^= current[q]
            for q, (b, _) in squares(t).items():
                if q[1] < pitch and b == "X":
                    meter ^= previous[q]
        for i, qs in logical.items():
            frames[i] ^= {m[q] for q in qs}
        previous = {q: {m[s] for s in qs} for q, qs in expand.items()}
        if t + 1 == stop:
            joint = checks(2 * d + 1, width=d)
            previous = {
                q: previous[q] ^ {m[s] for s in joint[q][1] - support}
                for q, (_, support) in squares(stop).items()
            }
            if basis == "Z":
                frames[0] ^= {m[1, pitch - 1]}

    for q, (b, support) in squares(end).items():
        if b == basis:
            detectors.append(previous[q] ^ {m[s] for s in support})
    a, b = [frames[i] ^ {m[q] for q in lines(i, end)} for i in range(2)]
    observables = [a, b, meter] if basis == "X" else [a ^ b]
    noisy, live = _noisy(str(circuit).splitlines(), 0.001, 0.0001, (), None, ())
    assert not live
    scored = stim.Circuit("\n".join(noisy))

    def records(bits):
        return [stim.target_rec(k - scored.num_measurements) for k in sorted(bits)]

    for bits in detectors:
        scored.append("DETECTOR", records(bits))
    for i, bits in enumerate(observables):
        scored.append("OBSERVABLE_INCLUDE", records(bits), i)
    opposite = "Z" if basis == "X" else "X"
    inputs = []
    for i in range(2):
        r, length = patch(i, 0)
        line = logical_sites(d, opposite, r, circumference=length)
        inputs.append([ids[place(i, q)] for q in line])
    return scored, links, opposite, inputs


class ParkedTests(unittest.TestCase):
    def test_every_parked_fault_against_forward_propagation(self):
        """No movement means each check ancilla supplies both half-rows."""
        d, pitch = 3, 8
        for shape in ("single", "vertical", "horizontal"):
            h = 2 * d + 1 if shape == "vertical" else d
            w = 2 * d + 1 if shape == "horizontal" else d
            square = shape == "single"
            prep = "Z" if square else ("X", None)
            read = "X" if square else (None, "Z")
            plan = _plan(d, shape, PARKED, prep, read, not square, not square)
            g = step(h, width=w, stationary=True)
            checks_in = checks(h, width=w)
            for loc in plan.locations:
                for label in _PAULIS[loc[1]]:
                    f = plan.fault(loc, label)
                    x = {q for q, p in zip(f.sites, label) if p in "XY"}
                    z = {q for q, p in zip(f.sites, label) if p in "ZY"}
                    for layer in g.cx[f.layer:]:
                        x ^= {b for a, b in layer if a in x}
                        z ^= {a for a, b in layer if b in z}
                    u, v = [], []
                    for (i, j), (b, support) in checks_in.items():
                        anti = z if b == "X" else x
                        if (i, j) in anti:
                            u.append((i // 2, j // 2))
                        if ((i, j) in anti) ^ (len(support & anti) % 2):
                            v.append((i // 2, j // 2))
                    top = len(logical_sites(h, "X", width=w) & z) % 2
                    left = len(logical_sites(h, "Z", width=w) & x) % 2
                    second = 0
                    if shape == "vertical":
                        second = sum((i, j + pitch) in z for i, j in logical_sites(d, "X")) % 2
                    elif shape == "horizontal":
                        second = len(logical_sites(h, "ZR", width=w) & x) % 2
                    self.assertEqual(
                        (f.u, f.v, f.x, f.z, f.b), (tuple(u), tuple(v), top, left, second), f
                    )

    def test_sparse_and_dense_parking(self):
        self.assertEqual(list(Sampler(7, 0, seed=5).batch(0, 10**9, stationary=True)), [])
        for p in (0.001, 0.25, 1):
            a, b = (Sampler(3, p, seed=42, idle=p) for _ in range(2))
            for shape, n in product(("single", "vertical", "horizontal"), (0, 1, 2, 7)):
                joined = shape != "single"
                block = a.batch(3, n, shape, join=joined, split=joined, stationary=True)
                direct = [
                    (t, f) for t in range(3, 3 + n)
                    for f in b.sample(t, shape, join=joined and t == 3,
                                      split=joined and t == n + 2, stationary=True)
                ]
                self.assertEqual(list(block), direct)
                self.assertEqual(a.sample(12), b.sample(12))

    @unittest.skipUnless(HAVE, "walking dependencies")
    def test_walk_to_bridge_and_back(self):
        for d, basis in product((3, 5, 7), "XZ"):
            with self.subTest(d=d, basis=basis):
                c, links, opposite, inputs = _docked_xx(d, basis)
                self.assertEqual(len(links), 2 * d - 1)
                dem = c.detector_error_model(decompose_errors=True)
                self.assertEqual(len(dem.shortest_graphlike_error()), d)
                k = next(i for i, op in enumerate(c) if op.name == "CX")
                for a, b in product((0, 1), repeat=2):
                    altered = c[:k]
                    for bit, sites in zip((a, b), inputs):
                        if bit:
                            altered.append(opposite, sites)
                    altered += c[k:]
                    checks_out, signs = altered.reference_detector_and_observable_signs()
                    self.assertFalse(checks_out.any())
                    expected = [a, b, a ^ b] if basis == "X" else [a ^ b]
                    self.assertEqual(signs.tolist(), expected)
