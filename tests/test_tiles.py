import unittest
from php.circuit import Gate
from php.s3_faults import Family, two_faults
from php.s4_tiles import Tile, memory_capacity
from php.s4_5_memory import memory, RECOVER
from php.state import State


class TileTests(unittest.TestCase):
    def test_fault_paths(self):
        bad = two_faults(3)
        self.assertTrue(bad.avoided_by({0}))
        self.assertFalse(bad.avoided_by({1, 2, 5}))
        self.assertAlmostEqual(bad.weight(.1), .03)
        self.assertAlmostEqual(bad.compose(bad).weight(.1), bad.weight(.03))
        self.assertEqual(bad * Family([()]), bad)
        self.assertEqual(bad + bad, bad)

    def test_construction_43(self):
        tile = Tile(3, ((Gate("H", 0), Gate("X", 2)),
                        (Gate("XCHG", 0, 1),),
                        (Gate("CS", 1, 2),), (Gate("H", 1),)))
        full = State(tile.sites)
        for i in range(tile.sites):
            if i % 3 == 0:
                full.x(i)
        slot = State(3)
        slot.x(0)
        tile.follow(slot)
        for _ in tile.layers:
            tile.tick(full)
        for j in range(3):
            for actual, expected in zip(full.bloch(j), slot.bloch(j)):
                self.assertAlmostEqual(actual, expected)
        self.assertEqual(slot.probability(0), 0.0)
        self.assertAlmostEqual(slot.bloch(1)[1], 1)

    def test_swap_fault_follows_slot(self):
        tile = Tile(2, ((), (), ()))
        for layer, site in [(0, 1), (1, 3), (2, 5)]:
            s = State(tile.sites)
            tile.tick(s, faults=[(layer, site, "X")])
            self.assertEqual(s.probability(5), 1)
            self.assertEqual(sum(s.probability(i) for i in range(s.n)), 1)

    def test_incoming_crossing_at_lap_boundary(self):
        tile = Tile.from_circuit(3, [Gate("CX", 0, 2)])
        s = State(tile.sites)
        s.x(0)
        for _ in tile.layers:
            tile.tick(s)
        self.assertEqual([s.probability(i) for i in range(3)], [1, 0, 1])

    def test_every_station_of_the_recovery_ribbon(self):
        reduced = memory(trace=True)
        full = memory(trace=True, physical=True)
        self.assertEqual(full["simulated_qubits"], RECOVER.sites + 1)
        self.assertEqual(full["fidelity"], reduced["fidelity"])
        self.assertEqual([e["ones"] for e in full["events"]],
                         [e["ones"] for e in reduced["events"]])

    def test_physical_disjointness(self):
        for i, layer in enumerate(RECOVER.clock()):
            sites = [j for g in layer for j in g.targets]
            self.assertEqual(len(sites), len(set(sites)))
            if i > 0:
                self.assertEqual(set(sites), set(range(RECOVER.sites)))
        with self.assertRaises(ValueError):
            Tile(3, ((Gate("CS", 0, 2),),))
        self.assertEqual(memory_capacity(3, 5, 20), 4800)

    def test_shor_memory(self):
        for lane in range(9):
            for p in "XYZ":
                self.assertAlmostEqual(memory([(lane, p)])["fidelity"], 1)
        self.assertAlmostEqual(memory([(1, "X"), (2, "Z"), (8, "Y")])["fidelity"], 1)
        self.assertEqual(memory([[(0, "X"), (1, "X")]])["fidelity"], 0)
