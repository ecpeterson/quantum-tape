"""Circuit, geometry and report-order checks for the integrated replay."""

import unittest
from collections import Counter
from importlib.util import find_spec

HAVE = all(find_spec(lib) for lib in ("numpy", "stim", "pymatching"))
if HAVE:
    from php.walk_circuit import checks, data_sites
    from php.walk_lap import compile_lap
    from php.walk_meter_rtl import _key
    from php.walk_program import DOCK
    from php.walk_scope_chip import build
    from php.walk_syndrome import _record_order


@unittest.skipUnless(HAVE, "requires walking dependencies")
class ScopeChip(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = 3
        cls.library = build(cls.d)
        cls.width = cls.library["width"]

    def physical(self, site, t):
        return (site + t) % self.width, site // self.width

    def kernel(self, name, t):
        row = self.library["lookup"][name][t]
        return self.library["kernels"][row["k"]]

    def test_measurement_addresses(self):
        """Invert every displayed site back into exact lap measurement order."""
        for name, rows in self.library["lookup"].items():
            if name == "PARK":
                continue
            with self.subTest(name=name):
                key = _key(name)
                code = compile_lap(self.d, *key)
                moving, fixed, cuts = _record_order(code, self.d, key[1])
                pitch = self.library["pitch"]
                order = {(t, 5, q): i for (t, q), i in moving.items()}
                order.update(
                    {
                        (self.width - pitch + l // 6, l % 6, (DOCK * pitch + x, y)): i
                        for l, (x, y), i in fixed
                    }
                )
                self.assertEqual(len(rows), self.width)
                for t, row in enumerate(rows):
                    k = self.kernel(name, t)
                    self.assertEqual((row["start"], row["n"]), (cuts[t], cuts[t + 1] - cuts[t]))
                    self.assertEqual(len(k["read"]), row["n"])
                    for j, (layer, site, basis) in enumerate(k["read"]):
                        self.assertIn(site, k["layers"][layer]["MX" if basis == "X" else "M"])
                        self.assertEqual(order[t, layer, self.physical(site, t)], cuts[t] + j)

    def test_gate_coverage(self):
        for name, rows in self.library["lookup"].items():
            if name == "PARK":
                continue
            with self.subTest(name=name):
                code = compile_lap(self.d, *_key(name))
                counts = Counter()
                previous = None
                for t in range(len(rows)):
                    k = self.kernel(name, t)
                    self.assertEqual(k["role"], code.schedule[t])
                    self.assertEqual(len(k["layers"]), 6)
                    moving = set(k["active"]) - set(k["source"])
                    if previous is not None:
                        entering = {self.physical(v, t) for v in moving}
                        resets = {
                            self.physical(v, t)
                            for op, sites in k["layers"][0].items()
                            if op in ("RX", "R", "RT")
                            for v in sites
                            if v in moving
                        }
                        self.assertEqual(entering - resets, previous)
                    for j, layer in enumerate(k["layers"]):
                        active = moving | set(k["sourceLayers"][j])
                        for op, sites in layer.items():
                            self.assertTrue(set(sites) <= active)
                            paired = op in ("CX", "CZ")
                            counts[op] += len(sites) // (1 + int(paired))
                            if paired:
                                for a, b in zip(sites[::2], sites[1::2], strict=True):
                                    x, y = self.physical(a, t)
                                    u, v = self.physical(b, t)
                                    self.assertIn((x - u) % self.width, (1, self.width - 1))
                                    self.assertEqual(abs(y - v), 1)
                    previous = {self.physical(v, t) for v in k["live"] if v in moving}
                self.assertEqual(counts, code.counts)
                self.assertEqual({self.physical(v, t) for v in k["live"]}, code.output)

    def test_sources_and_handoff(self):
        d = self.d
        pitch = self.library["pitch"]
        dock = DOCK * pitch
        t0 = self.kernel("T", 0)
        self.assertEqual(t0["prep"], {DOCK: "T"})
        self.assertEqual(t0["layers"][0]["RT"], [self.width + dock + d + 2])
        self.assertEqual(self.kernel("T", d + 1)["role"][4:6], "EW")
        self.assertEqual(self.kernel("DUMP", 0)["role"][4:6], "II")
        self.assertEqual(self.kernel("S", 0)["role"][4:6], "EW")
        self.assertEqual(self.kernel("SWAP1", d)["role"].count("E"), 2)
        last = self.kernel("WAIT+Y", self.width - 1)
        y_out = {self.physical(v, self.width - 1) for v in last["live"] if v in last["source"]}
        self.assertEqual(y_out, data_sites(d, offset=dock))
        self.assertEqual(len(self.library["lookup"]["PARK"]), d)
        for t in range(d):
            k = self.kernel("PARK", t)
            self.assertEqual([self.physical(v, t) for layer, v, b in k["read"]], sorted(checks(d)))
            self.assertEqual({self.physical(v, t) for v in k["live"]}, data_sites(d))

    def test_face_contractions(self):
        """Transport each drawn Pauli through the actual physical CX layers.

        Its product with the matching reset at the check center must reduce
        entirely to same-basis measurements on the final physical layer.
        """
        d = self.d
        for k in self.library["kernels"]:
            with self.subTest(role=k["role"]):
                layers = k["layers"]
                resets = {
                    v: op for op, sites in layers[0].items() if op.startswith("R") for v in sites
                }
                done = {v: b for j, v, b in k["read"] if j == 5}
                occupied = set(k["active"]) - set(k["source"])
                counts = Counter(k["role"])
                merged = counts["E"] + counts["S"]
                single = counts["I"] + counts["P"]
                self.assertEqual(
                    len(k["faces"]), single * (d * d - 1) + merged * (d * (2 * d + 1) - 1)
                )
                moves = []
                for layer in layers[1:5]:
                    v = layer.get("CX", [])
                    pairs = list(zip(v[::2], v[1::2], strict=True))
                    moves.append({"X": dict(pairs), "Z": {t: c for c, t in pairs}})
                fresh = set()
                for center, basis, neighbors in k["faces"]:
                    self.assertEqual(resets[center], "RX" if basis == "X" else "R")
                    self.assertIn(len(neighbors), (2, 4))
                    self.assertEqual(len(set(neighbors)), len(neighbors))
                    if any(q in resets for q in neighbors):
                        fresh.add(center)
                    pauli = {center, *neighbors}
                    self.assertLessEqual(pauli, occupied)
                    for layer in moves:
                        spread = layer[basis]
                        pauli ^= {spread[q] for q in pauli if q in spread}
                    self.assertTrue(pauli)
                    self.assertTrue(all(done.get(q) == basis for q in pauli))
                self.assertEqual(set(k["nominal"]), fresh)

    def test_face_positions(self):
        """Check the time anchor of both fixed patches in the moving frame."""
        d = self.d
        pitch = self.library["pitch"]
        dock = DOCK * pitch + d + 1
        for name, start, rounds in (("PARK", 0, d), ("T", dock, d + 1)):
            for t in range(rounds):
                k = self.kernel(name, t)
                observed = {
                    self.physical(c, t): (basis, frozenset(self.physical(v, t) for v in sites))
                    for c, basis, sites in k["faces"]
                    if self.physical(c, t)[0] >= start
                }
                self.assertEqual(observed, checks(d, offset=start))
                self.assertEqual(len(k["nominal"]), d * d - 1 if name == "T" and not t else 0)


if __name__ == "__main__":
    unittest.main()
