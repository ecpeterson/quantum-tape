"""Bell preparation on two one-panel loops with independent walking exits."""

import unittest
from importlib.util import find_spec
from itertools import product

from php.walk_circuit import Step, checks, emit_round, logical_sites, step
from php.walk_lake_rect import WEST, _plan
from php.walk_lake_shuttle import west_template
from php.walk_lake_turnout import address

HAVE = all(find_spec(name) for name in ("stim", "numpy", "pymatching"))


def _score_bell(d, basis, start, stop, end, place, check_edge, *, position=int):
    """Score ZZ on two fresh zeros, or XX against the random opening sign."""
    import stim
    from php.walk_faults import _noisy
    from php.walk_tile import _lower_x

    pitch = 2 * d + 2
    circuit = stim.Circuit()
    ids, live, detectors = {}, {}, []

    def squares(t):
        return {
            (x, y + h): (b, {(u, v + h) for u, v in support})
            for h in (0, pitch)
            for (x, y), (b, support) in checks(d, position(t)).items()
        }

    previous = {q: set() for q, (b, _) in squares(0).items() if b == "Z"}
    sign = set()
    for t in range(end):
        joined = start <= t < stop
        reset, measure, cx = {}, {}, [[], [], [], []]
        contract, expand, update = {}, {}, set()
        # Derive all check and logical flows on the unrolled walking strip.
        # Each layout supplies its placement and audits the actual CX endpoints.
        x0 = position(t)
        dx = position(t + 1) - x0
        assert abs(dx) == 1 and x0 % 2 == t % 2
        height = 2 * d + 1 if joined else d
        if dx == 1:
            g = step(height, x0, width=d)
            ox = oy = 0
        else:
            g = west_template(height, d, 1 - 2 * (t % 2))
            ox, oy = x0, t % 2
        plan = _plan(
            d, "vertical" if joined else "single", t % 2 + (WEST if dx < 0 else 0),
            "Z" if t == 0 else None, basis if t + 1 == end else None,
            t == start, t + 1 == stop,
        )
        physical = {}
        for h in ((0,) if joined else (0, pitch)):
            for k, op, sites in plan.locations:
                if op == "I":
                    continue
                qs = []
                for x, y in sites:
                    q = x + x0, y + h + t % 2
                    i = q[1] // pitch  # Split on the physical row, including gait.
                    physical[q] = place(i, t, x, y + h - i * pitch)
                    qs.append(q)
                if op == "CX":
                    cx[k - 1].append(qs)
                    a, b = sorted(map(physical.get, qs))
                    check_edge(t, a, b)
                else:
                    (reset if k == 0 else measure)[qs[0]] = "X" if op.endswith("X") else "Z"
            for src, dst in ((g.contract, contract), (g.expand, expand)):
                for (x, y), support in src.items():
                    dst[x + ox, y + h + oy] = {(u + ox, v + h + oy) for u, v in support}
            if t >= start or basis == "Z":
                update.update((x + ox, y + h + oy) for x, y in g.observable[basis])
        if joined and basis == "X":
            if dx == 1:
                update.update((x + x0 - t % 2, y) for x, y in _lower_x(d, t % 2))
            else:
                for x, y in logical_sites(d, "X"):
                    if g.measure.get((x, y + pitch)) == "X":
                        update.add((x + ox, y + pitch + oy))

        assert live.keys().isdisjoint(reset)
        assert physical.keys() == live.keys() | reset.keys()
        assert len(set(physical.values())) == len(physical)
        assert all(physical[q] == p for q, p in live.items())
        live = {q: p for q, p in physical.items() if q not in measure}
        wires = {q: ids.setdefault(p, len(ids)) for q, p in physical.items()}
        m = emit_round(circuit, wires, Step(reset, cx, measure, {}, {}, {}))
        current = {q: {m[s] for s in qs} for q, qs in contract.items()}
        detectors.extend(bits ^ current[q] for q, bits in previous.items())
        if t == start and basis == "X":
            # The new seam checks give the facing X lines. Move the upper
            # one to its canonical first row before transporting both.
            for q in current.keys() - previous.keys():
                sign ^= current[q]
            for q, (b, _) in checks(d, position(t)).items():
                if b == "X":
                    sign ^= previous[q]
        sign ^= {m[q] for q in update}
        previous = {q: {m[s] for s in qs} for q, qs in expand.items()}
        if t + 1 == stop:
            joint = checks(2 * d + 1, position(stop), width=d)
            previous = {
                q: previous[q] ^ {m[s] for s in joint[q][1] - support}
                for q, (_, support) in squares(stop).items()
            }
            if basis == "Z":
                sign ^= {m[position(stop) + 1, pitch - 1]}

    for q, (b, support) in squares(end).items():
        if b == basis:
            detectors.append(previous[q] ^ {m[s] for s in support})
    for h in (0, pitch):
        sign ^= {m[x, y + h] for x, y in logical_sites(d, basis, position(end))}
    noisy, remaining = _noisy(str(circuit).splitlines(), 0.001, 0.0001, (), None, ())
    assert not remaining and not live
    scored = stim.Circuit("\n".join(noisy))

    def records(bits):
        return [stim.target_rec(k - scored.num_measurements) for k in sorted(bits)]

    for bits in detectors:
        scored.append("DETECTOR", records(bits))
    scored.append("OBSERVABLE_INCLUDE", records(sign), 0)
    return scored, ids


def _bell(d, basis):
    pitch = 2 * d + 2
    # The W5 and D5 vacancies start at columns -2 and 5. They reach panel
    # zero on different rounds of the guard. Use a short isolated schedule.
    lengths, exits = (8, 9), (2 * pitch, 4 * pitch)
    start, stop, end = 2, pitch + 2, 5 * pitch + 2
    cut, turnouts = set(), [set(), set()]

    def place(i, t, x, y):
        return i, *address(d, lengths[i], exits[i], t, x, y)

    def check_edge(t, a, b):
        if a[0] != b[0]:
            assert start <= t < stop and not (a[1] or b[1])
            cut.add((a, b))
        elif a[1] != b[1]:
            assert exits[a[0]] <= t < exits[a[0]] + pitch
            turnouts[a[0]].add((a, b))

    scored, ids = _score_bell(d, basis, start, stop, end, place, check_edge)
    # A logical flip on either half between the exits must toggle the sign.
    # W5 is in main panel 1. D5 is still in its loop, at the same gait.
    opposite = "Z" if basis == "X" else "X"
    line = logical_sites(d, opposite)
    probes = ([ids[0, 1, pitch + x, y] for x, y in line],
              [ids[1, 0, x, y] for x, y in line])
    return scored, cut, turnouts, opposite, probes


@unittest.skipUnless(HAVE, "walking dependencies")
class WalkingBellTests(unittest.TestCase):
    def test_bell_signs_after_independent_exits(self):
        for d, basis in product((3, 5, 7), "XZ"):
            with self.subTest(d=d, basis=basis):
                c, cut, exits, opposite, probes = _bell(d, basis)
                self.assertEqual(len(cut), 2 * d + 2)
                self.assertEqual([len(links) for links in exits], [2 * d + 1] * 2)
                ticks = [i for i, op in enumerate(c) if op.name == "TICK"]
                k = ticks[6 * 3 * (2 * d + 2)]
                for a, b in product((0, 1), repeat=2):
                    altered = c[:k]
                    for bit, sites in zip((a, b), probes):
                        if bit:
                            altered.append(opposite, sites)
                    altered += c[k:]
                    detectors, signs = altered.reference_detector_and_observable_signs()
                    self.assertFalse(detectors.any())
                    self.assertEqual(signs.tolist(), [a ^ b])
                dem = c.detector_error_model(decompose_errors=True)
                self.assertEqual(len(dem.shortest_graphlike_error()), d)
