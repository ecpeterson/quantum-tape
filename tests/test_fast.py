"""Logical checks on §§6.1–6.6, including an uncontracted Bell chain."""

from copy import deepcopy
from itertools import permutations, product
import json
from random import Random
import unittest
from unittest.mock import patch

from php.circuit import Gate
from php.s6_6_compilation import Exchange, compile_a
from php.s6_fast import AddressPort, FastProcessor, Memory, correction, route, teleport
from php.state import State


def cx(state, a, b):
    state.h(b)
    state.cz(a, b)
    state.h(b)


def tomography(state, a, b):
    """All two-qubit Pauli correlations, including the single-qubit ones."""
    for p, q in product("IXYZ", repeat=2):
        clone = deepcopy(state)
        for axis, i in ((p, a), (q, b)):
            if axis == "Y":  # S dagger
                clone.z(i)
                clone.t(i)
                clone.t(i)
            if axis in "XY":
                clone.h(i)
        yield sum(
            weight * (-1) ** ((p != "I" and bits[a] == "1") + (q != "I" and bits[b] == "1"))
            for bits, weight in clone.probabilities().items()
        )


class TestAddressing(unittest.TestCase):
    def test_serial_hold_and_enable(self):
        port = AddressPort(3)
        self.assertEqual(port.encode(2, 1), "1001")
        for word, target in (("1001", (2, 1)), ("0110", (1, 2))):
            old = port.held
            for bit in word:
                self.assertEqual(port.selected(True), old)
                self.assertEqual(port.selected(False), (0, 0))
                port.push(int(bit))
            self.assertEqual(port.held, target)
        self.assertEqual(port.unary(), ("1100", "1110"))

    def test_all_paths(self):
        for side in (1, 2, 3, 4, 5, 8):
            port = AddressPort(side)
            for x, y in product(range(side), repeat=2):
                for bit in port.encode(x, y):
                    port.push(int(bit))
                self.assertEqual(route(*port.unary()),
                                 [(0, r) for r in range(y + 1)] +
                                 [(c, y) for c in range(1, x + 1)])

    def test_address_limits(self):
        with self.assertRaises(ValueError):
            Memory(side=5, slots=5)
        with self.assertRaises(ValueError):
            port = AddressPort(3)
            for bit in "1110":
                port.push(int(bit))
        memory = Memory(side=3)
        for cell in [(-1, 1), (3, 0)]:
            with self.assertRaises(ValueError):
                memory.exchange(*cell, [0])
        for slots in [[-1], [1, 1], [4]]:
            with self.assertRaises(ValueError):
                memory.exchange(0, 1, slots)
        self.assertEqual(memory.tick, 0)


class TestBellNetwork(unittest.TestCase):
    def test_conditional_channel_against_explicit_bell_pairs(self):
        # Keep q0 as a reference. The measured outcomes steer the contracted
        # simulation, so even incorrect phases before fixup are observable.
        path = [(0, 0), (0, 1), (0, 2), (1, 2), (2, 2)]
        for hops in range(1, len(path)):
            full = State(2 + 2 * hops, seed=hops)
            reduced = State(2)
            for state in (full, reduced):
                state.h(0)
                state.h(1)
                state.t(0)
                state.cs(0, 1)
                state.h(1)
                state.t(1)
            for i in range(hops):
                a = 2 + 2 * i
                full.h(a)
                cx(full, a, a + 1)
            bits = []
            for i in range(hops):
                a = 1 + 2 * i
                cx(full, a, a + 1)
                full.h(a)
                bits.extend((full.measure(a), full.measure(a + 1)))
            rng = Random()
            rng.getrandbits = lambda k, stream=iter(bits): next(stream)
            reports = teleport(reduced, 1, path[:hops + 1], rng)
            self.assertEqual([(m["xx"], m["zz"]) for m in reports],
                             list(zip(bits[::2], bits[1::2])))
            explicit = tomography(full, 0, 1 + 2 * hops)
            for expected, observed in zip(explicit, tomography(reduced, 0, 1)):
                self.assertAlmostEqual(expected, observed)

    def test_two_buses_and_tree(self):
        # Two writes to one wire OR together before the peripheral tree XOR.
        reports = [{"cell": [0, 2], "xx": 1, "zz": 0},
                   {"cell": [0, 2], "xx": 1, "zz": 0},
                   {"cell": [1, 2], "xx": 1, "zz": 1}]
        self.assertEqual(correction(3, 2, reports), [1, 0])

    def test_partial_row_exchange_and_delayed_corrections(self):
        memory = Memory(side=3, slots=5, seed=13)
        remote = memory.index(2, 2, 0)
        memory.state.h(0)
        memory.state.t(0)
        memory.state.x(remote + 2)
        memory.state.x(1)  # an unselected slot
        before = memory.state.bloch(0)
        memory.exchange(2, 2, [0, 2, 4])
        self.assertEqual(memory.state.bloch(remote), before)
        self.assertEqual(memory.state.probability(1), 1)
        self.assertEqual(memory.state.probability(2), 1)
        self.assertEqual(memory.state.probability(remote + 2), 0)
        self.assertEqual([e["tick"] for e in memory.trace], [0, 4, 5, 7, 9, 10, 12])
        self.assertEqual([e["slot"] for e in memory.trace[1:]], [4, 0, 2] * 2)
        for exchange, fixup in zip(memory.trace[1:4], memory.trace[4:]):
            self.assertEqual(fixup["tick"] - exchange["tick"], memory.slots)
            path = exchange["path"]
            self.assertEqual([m["cell"] for m in exchange["to_primary"]], path[:0:-1])
            self.assertEqual([m["cell"] for m in exchange["to_remote"]], path[:-1])
        self.assertEqual(json.loads(json.dumps(memory.snapshot())), memory.snapshot())

    def test_bad_classical_bit_changes_the_payload(self):
        def wrong_x(*args):
            x, z = correction(*args)
            return [1 - x, z]

        memory = Memory(3)
        with patch("php.s6_fast.correction", wrong_x):
            memory.exchange(2, 1, [0])
        self.assertEqual(memory.state.probability(0), 1)
        self.assertEqual(memory.state.probability(memory.index(2, 1, 0)), 1)

    def test_long_chain_has_no_live_link_registers(self):
        memory = Memory(side=257, trace=False, max_terms=2)
        far = memory.index(256, 256, 0)
        memory.state.h(far)
        memory.state.t(far)
        before = memory.state.bloch(far)
        memory.exchange(256, 256, [0])
        self.assertEqual(memory.state.bloch(0), before)
        self.assertEqual(memory.state.peak_terms, memory.state.n + 1)
        self.assertFalse(memory.trace)


class TestCompilationA(unittest.TestCase):
    def test_initialization_groups_slots_and_respects_partial_rows(self):
        p = FastProcessor(3)
        p.state.h(7)
        p.state.h(28)
        p.state.t(28)
        untouched = p.state.bloch(28)
        p.initialize(27)
        self.assertTrue(all(p.state.probability(i) == 1 for i in range(27)))
        self.assertEqual(p.state.probability(27), 0)
        self.assertEqual(p.state.bloch(28), untouched)
        self.assertEqual(sum(e["kind"] == "address" for e in p.trace), 12)
        self.assertEqual(sum(e.get("op") == "RESET" for e in p.trace), 27)
        with self.assertRaises(ValueError):
            p.initialize(37)

    def test_placement_for_every_ordered_pair(self):
        for side, slots in ((2, 2), (3, 4)):
            p = FastProcessor(side, slots)
            for a, b in permutations(range(p.state.n), 2):
                moves, local = compile_a([p.address(a), p.address(b)], slots)
                locations = list(range(p.state.n))
                for action in moves:
                    if isinstance(action, Exchange):
                        for i in action.slots:
                            j = p.index(*action.cell, i)
                            locations[i], locations[j] = locations[j], locations[i]
                    else:
                        i, j = action.a, action.b
                        self.assertEqual(abs(i - j), 1)
                        locations[i], locations[j] = locations[j], locations[i]
                self.assertEqual([locations[i] for i in local], [a, b])
                self.assertEqual(abs(local[0] - local[1]), 1)

    def test_nonlocal_program_matches_direct_state(self):
        p = FastProcessor(3, seed=8)
        direct = State(p.state.n, seed=8)
        # Include both target orders for a primary/remote column collision,
        # a collision of two remote operands, nonadjacent slots and a batch.
        gates = [("H", 0), ("H", 32), ("T", 32), ("CS", 32, 0), ("CX", 0, 32),
                 ("X", 24), ("CX", 32, 24), ("Z", 0), ("H", 35), ("S", 35),
                 ("CZ", 35, 32), ("SWAP", 0, 35), ("H", 24), ("CX", 24, 32)]
        for op, *args in gates:
            p.apply(op, *args)
            if op == "CX":
                cx(direct, *args)
            elif op == "S":
                direct.t(*args)
                direct.t(*args)
            else:
                getattr(direct, op.lower())(*args)
        for a, b in [(0, 32), (24, 32), (24, 35)]:
            for expected, observed in zip(tomography(direct, a, b), tomography(p.state, a, b)):
                self.assertAlmostEqual(expected, observed)
        for i in range(p.state.n):
            self.assertAlmostEqual(p.state.probability(i), direct.probability(i))
        for event in p.trace:
            if event["kind"] == "gate":
                self.assertEqual(min(event["slots"]), event["tick"] % p.slots)
                if event["op"] == "CS":
                    a, b = event["slots"]
                    self.assertEqual(abs(a - b), 1)

    def test_remote_measure_and_reset(self):
        for seed in range(8):
            p = FastProcessor(3, seed=seed)
            p.apply("H", 4)
            p.apply("CX", 4, 34)
            a = p.apply("M", 4)
            self.assertEqual(p.apply("M", 34), a)
            self.assertEqual(p.state.probability(4), 1)
            self.assertEqual(p.state.probability(34), 1)
            self.assertIsNone(p.apply("RESET", 5))
            self.assertEqual(p.state.probability(5), 1)
            self.assertEqual([e["result"] for e in p.trace if e.get("op") == "M"], [a, a])

    def test_invalid_gate_does_not_move_memory(self):
        p = FastProcessor(2)
        for args in [("M", 0, 1), ("CX", 3, 3), ("CS", 0, 8), ("H", -1), ("V", 1)]:
            with self.assertRaises(ValueError):
                p.apply(*args)
        self.assertEqual(p.tick, 0)


class TestCompilationB(unittest.TestCase):
    def test_triangle_requires_second_color_batch(self):
        # A triangle needs three colors. With R=2 the final edge therefore
        # belongs to a new batch. The last pair is a self-loop in cell 3.
        gates = [Gate("CX", 1, 2), Gate("CS", 3, 5), Gate("SWAP", 4, 0), Gate("CZ", 7, 6)]
        p = FastProcessor(2)
        direct = State(8)
        for state in (p.state, direct):
            for i in (0, 1, 3, 5, 6, 7):
                state.h(i)
                state.t(i)
            state.cs(0, 6)
        p.apply_layer(gates)
        cx(direct, 1, 2)
        direct.cs(3, 5)
        direct.swap(4, 0)
        direct.cz(7, 6)
        for a, b in [(1, 2), (3, 5), (4, 6), (6, 7)]:
            for expected, observed in zip(tomography(direct, a, b), tomography(p.state, a, b)):
                self.assertAlmostEqual(expected, observed)
        for prev, cur in zip(p.trace, p.trace[1:]):
            self.assertLessEqual(prev["tick"] + prev["duration"], cur["tick"])

    def test_dense_parallel_edges_and_shared_rotations(self):
        # Reversed partner order forces long-range routing in Compilation A.
        # Choosing R=8 here amortizes the sorting overhead of B.
        serial = FastProcessor(2, 8, trace=False)
        dense = FastProcessor(2, 8, trace=False)
        rng = Random(7)
        initial = [rng.randrange(2) for _ in range(32)]
        for i, bit in enumerate(initial):
            if bit:
                serial.state.x(i)
                dense.state.x(i)
        gates = [Gate("CX", base + i, base + 15 - i) for base in (0, 16) for i in range(8)]
        for g in gates:
            serial.apply(g.op, *g.targets)
        dense.apply_layer(gates)
        self.assertEqual(dense.state.probabilities(), serial.state.probabilities())
        self.assertLess(dense.tick, serial.tick)

        p = FastProcessor(2, 4)
        p.apply_layer([Gate("CS", 0, 1), Gate("CS", 2, 3)])
        self.assertEqual([e["tick"] for e in p.trace], [0, 2])
        self.assertEqual(p.tick, 4)

    def test_preflight(self):
        p = FastProcessor(2)
        p.apply_layer([])
        for layer in [[Gate("H", 0)], [Gate("CZ", 1, 2), Gate("CX", 3, 2)], [Gate("CS", 0, 9)]]:
            with self.assertRaises(ValueError):
                p.apply_layer(layer)
        self.assertEqual(p.tick, 0)


if __name__ == "__main__":
    unittest.main()
