"""Check physical composition of a route and an independent Y-dock operation."""

import unittest
from collections import Counter
from importlib.util import find_spec
from itertools import product

HAVE = find_spec("stim") and find_spec("pymatching")
if HAVE:
    import stim

    from php.walk_circuit import logical_sites
    from php.walk_drive import Drive
    from php.walk_gate_audit import _gate, _verify
    from php.walk_lap import compile_lap
    from php.walk_program import BODY, DATA, DOCK, SLOTS, windows
    from php.walk_readout import _rows
    from php.walk_route import MACROS
    from php.walk_syndrome import _plan, _record_order


def _gates(d, action):
    """One multiset per absolute round, using lab sites and oriented CXs."""
    drive = Drive(d, SLOTS, live=DATA)
    for window in windows(d, action):
        for f in drive.run(window):
            f.check(drive.width, drive.height)
            gates = Counter(("R", q, b) for q, b in f.step.reset.items())
            gates.update(("M", q, b) for q, b in f.step.measure.items())
            for layer, pairs in enumerate(f.step.cx):
                gates.update((layer, c, t) for c, t in pairs)
            yield gates


def _comparisons(action):
    """Use physical report coordinates to compare independently numbered XORs."""
    code = compile_lap(3, action)
    plan = _plan(3, action, False, "")
    reports, _, _ = _record_order(code, 3, False)
    sites = {i: address for address, i in reports.items()}
    rows = Counter()
    for t, group in enumerate(plan.rounds):
        for j, terms in enumerate(_rows(group)):
            if j < len(group.labels):
                kind, axis, site = group.labels[j]
                port = "entry" if kind == "interface" else "check"
            else:
                port, axis = "exit", None
                site = plan.outgoing[j - len(group.labels)]
            rows[
                t, port, axis, site, group.expected[j], tuple(sorted(sites[i] for i in terms))
            ] += 1
    return rows


@unittest.skipUnless(HAVE, "needs walk extras")
class PhysicalOverlapTests(unittest.TestCase):
    def test_same_sites_and_layers(self):
        # Both standalones already walk the unused data. The exact excess
        # over a memory lap should add, even where the tape wraps.
        for d, dock, route in product((3, 5, 7), ("S", "DUMP"), MACROS):
            with self.subTest(d=d, dock=dock, route=route):
                actions = dock, route, "WAIT", dock + "+" + route
                rounds = zip(*(_gates(d, action) for action in actions), strict=True)
                for t, (a, b, idle, both) in enumerate(rounds):
                    self.assertTrue(both + idle == a + b, f"gate mismatch at round {t}")

    def test_same_detector_supports(self):
        # Covers every bridge term across the split, including the D4
        # ports whose expansion was empty in the standalone route.
        idle = _comparisons("WAIT")
        for dock, route in product(("S", "DUMP"), MACROS):
            with self.subTest(dock=dock, route=route):
                actual = _comparisons(dock + "+" + route) + idle
                expected = _comparisons(dock) + _comparisons(route)
                self.assertTrue(actual == expected, list((actual - expected).items())[:1])

    def test_signed_open_channel(self):
        drive = Drive(3, SLOTS)

        def line(i, basis):
            return [drive.ids[q] for q in logical_sites(3, basis, offset=i * drive.pitch)]

        for dock, route in product(("S", "DUMP"), MACROS):
            with self.subTest(dock=dock, route=route):
                code = compile_lap(3, dock + "+" + route)
                frame = {(b, i): set(code.signs[b.lower() + str(i)]) for b in "XZ" for i in DATA}
                tableau = stim.Tableau(6)
                if dock == "S":
                    # Controlled Y gives a Z byproduct exactly for a negative
                    # Y resource. Verify both Y sectors with the dock open.
                    tableau.append(stim.Tableau.from_named_gate("CY"), [4, DOCK])
                    tableau.append(stim.Tableau.from_named_gate("S"), [4])
                    frame["X", 3] ^= set(code.signs["x"])
                    frame["Z", 3] ^= set(code.signs["a"]) ^ set(code.signs["b"])
                for gate in BODY[:-1]:
                    _gate(tableau, gate[:-1], int(gate[-1]))
                words = ("_" * i + b + "_" * (5 - i) for i in DATA for b in "XYZ")
                self.assertEqual(_verify(code.circuit, tableau, frame, line, line, words), 15)
