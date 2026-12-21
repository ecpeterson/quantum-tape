"""Gate-level cross-checks of the compressed physical Pauli trajectories."""

from copy import deepcopy
from itertools import product
from random import Random
import unittest

from php.s3_locations import Fault
from php.s4_3_gadgets import Gadgets, encoder_images
from php.s4_3_reference import SteaneReference, _cx, _decode
from php.s4_3_steane import encoder


def encoder_schedule(levels):
    """Expand the nested encoder in forward time, outermost node first."""
    n = 7**levels
    gates = []
    locations = [(0, i) for i in range(n)]
    for level in reversed(range(levels)):
        width = 7**level
        for start in range(0, n, 7 * width):
            for op, *args in encoder():
                lanes = tuple(start + width * i for i in args)
                gates.append((op, lanes))
                locations.extend((len(gates), i) for i in lanes)
    return gates, locations


def propagate(gates, x, z):
    """Brute force one fault through its entire Clifford suffix."""
    for op, lanes in gates:
        a = lanes[0]
        if op == "H":
            if (x ^ z) >> a & 1:
                x ^= 1 << a
                z ^= 1 << a
        else:
            b = lanes[1]
            x ^= ((x >> a) & 1) << b
            z ^= ((z >> b) & 1) << a
    return x, z


def pauli(state, lane, op):
    if op in "XY":
        state.x(lane)
    if op in "ZY":
        state.z(lane)


def paired_chips(faults, seed=0):
    """Prepare a phase-sensitive input with all three Bloch components nonzero."""
    compact = Gadgets(["data"], seed=seed, trace=True,
                      faults=[Fault(1, "data", *f) for f in faults])
    physical = SteaneReference(1, seed=seed)
    for chip in (compact, physical):
        chip.h(0)
        chip.t(0)
        chip.h(0)
        chip.t(0)
    compact.loc.tick = 1
    compact.noise(0, "input")
    for site, lane, op in faults:
        if site == "input":
            physical.fault(0, lane, op)
    return compact, physical


class DirectedDraw:
    """Select one supported branch of a physical computational measurement."""

    def __init__(self, outcome):
        self.outcome = outcome

    def random(self):
        return 0.0 if self.outcome else 1.0 - 2**-53


class GadgetTests(unittest.TestCase):
    def assert_frame(self, compact, physical):
        """Undo the reported frame on physical leaves, then inverse encode."""
        unframed = deepcopy(physical)
        unframed._apply(0, *compact.frame(0))
        decoded = unframed.decoded()
        self.assertTrue(all(key[1:] == "0" * 13 for key in decoded.probabilities()))
        for actual, expected in zip(decoded.bloch(0), compact.state.bloch(0)):
            self.assertAlmostEqual(actual, expected)
        # The observer's diagnostic performs a perfect recovery instead.
        physical.recover(0)
        for actual, expected in zip(physical.bloch(0), compact.bloch(0)):
            self.assertAlmostEqual(actual, expected)
        compact.loc.finish()

    def test_each_encoder_location(self):
        for levels in range(4):
            gates, locations = encoder_schedule(levels)
            images = encoder_images(levels)
            self.assertEqual(len(images), len(locations))
            indices = range(len(images))
            if levels == 3:
                indices = Random(13).sample(indices, 32)
            for k in indices:
                first, lane = locations[k]
                suffix = gates[first:]
                self.assertEqual(images[k], (propagate(suffix, 1 << lane, 0),
                                             propagate(suffix, 0, 1 << lane)),
                                 (levels, k))

    def test_clean_joint_state_and_concatenation(self):
        physical = SteaneReference(2, seed=9)
        compact = [Gadgets(["a", "b"], levels=l, seed=l) for l in range(5)]
        for chip in [physical, *compact]:
            chip.h(0)
            chip.h(1)
            chip.t(1)
            chip.cs(0, 1)
            chip.h(1)
        decoded = physical.decoded()
        for chip in compact:
            self.assertEqual(chip.stats["injections"], 4)
            self.assertEqual(chip.stats["branch_changes"], 0)
            self.assertEqual((chip.frame(0), chip.frame(1)), ((0, 0), (0, 0)))
        # Product Pauli measurements check the joint phase as well as the marginals.
        for bases in product("XYZ", repeat=2):
            expected = deepcopy(decoded)
            actual = [deepcopy(chip.state) for chip in compact]
            for q, basis in enumerate(bases):
                for state, lane in [(expected, 7*q), *((s, q) for s in actual)]:
                    if basis == "Y":
                        for _ in range(6):
                            state.t(lane)
                    if basis != "Z":
                        state.h(lane)
            hist = expected.probabilities()
            self.assertTrue(all(w[1:7] + w[8:] == "0" * 19 for w in hist))
            target = {w[0] + w[7]: p for w, p in hist.items()}
            for state in actual:
                self.assertEqual(state.probabilities(), target)

    def test_noisy_extraction_on_both_planes(self):
        cases = [
            [("input", 0, "Y"), ("input", 4, "X"), ("x.prepare", 5, "Y"),
             ("z.prepare", 3, "X"), ("z.extract", 4, "Y")],
            [("x.ancilla", 0, "X"), ("x.extract", 2, "Y"), ("x.correct", 4, "Z"),
             ("z.ancilla", 5, "Z"), ("z.correct", 6, "X")],
            [("input", 0, "Z"), ("x.prepare", 4, "Z"), ("x.measure", 1, "X"),
             ("z.prepare", 5, "Y"), ("z.measure", 4, "X")],
        ]
        for seed, faults in enumerate(cases):
            compact, physical = paired_chips(faults, seed)

            def hook(stage, data, aux):
                plane, action = stage.split(".")
                for site, lane, op in faults:
                    if site == stage:
                        base = aux if action == "prepare" else data
                        pauli(physical.state, base + lane, op)
                    if action == "extract" and site == plane + ".ancilla":
                        pauli(physical.state, aux + lane, op)
                    if action == "extract" and site == plane + ".measure":
                        pauli(physical.state, aux + lane, plane.upper())
                    if stage == "z.prepare" and site == "x.correct":
                        pauli(physical.state, data + lane, op)

            expected = physical.recover(0, hook=hook)
            for site, lane, op in faults:
                if site == "z.correct":
                    physical.fault(0, lane, op)
            corrections, checks = compact.recover(0, trace=True)
            self.assertEqual(corrections, expected)
            self.assertEqual([check[0]["correction"] for check in checks], list(expected))
            self.assert_frame(compact, physical)

    def physical_injection(self, chip, record, faults):
        """Replay the compact record's branch using actual ancilla amplitudes.

        Conditional measurements need a common branch, since the two simulators
        draw different numbers of random bits. Verify that its physical Born
        probability is 1/16 before comparing the conditional data state.
        """
        s, aux = chip.state, chip.ancilla
        s.h(aux)
        for _ in range(7 if record["dagger"] else 1):
            s.t(aux)
        gates, locations = encoder_schedule(1)
        for step in range(len(gates) + 1):
            if step:
                op, args = gates[step - 1]
                if op == "H":
                    s.h(aux + args[0])
                else:
                    _cx(s, aux + args[0], aux + args[1])
            for site, index, op in faults:
                if site == "magic.encode" and locations[index][0] == step:
                    pauli(s, aux + locations[index][1], op)
        for site, lane, op in faults:
            if site == "magic":
                pauli(s, aux + lane, op)
        chip._transversal(0, aux)
        word = int(record["word"], 16)
        raw, branch_flip = word, 0
        for site, lane, op in faults:
            if site == "couple":
                pauli(s, lane, op)
            if site == "ancilla":
                pauli(s, aux + lane, op)
            if site == "measure":
                raw ^= 1 << lane
            if site == "logic":
                self.assertEqual(lane, 35)  # last XOR on the output bit
                branch_flip ^= 1
        probability = 1.0
        for i in range(7):
            target = (raw >> i) & 1
            p = s.probability(aux + i)
            probability *= p if target else 1 - p
            self.assertEqual(s.reset(aux + i, 0, rng=DirectedDraw(target)), target)
        self.assertEqual(probability, 1 / 16)
        decoded = _decode(word) ^ branch_flip
        self.assertEqual(record["decoded"], decoded)
        if decoded:
            chip.s(0, dagger=record["dagger"])
        for site, lane, op in faults:
            if site == "gate":
                pauli(s, lane, op)

    def test_magic_gadget_in_physical_frames(self):
        cases = [
            [("input", 1, "X"), ("input", 4, "Y"), ("magic", 5, "Z")],
            [("input", 2, "Y"), ("magic", 3, "Y"), ("couple", 5, "X")],
            [("input", 6, "Z"), ("magic.encode", 0, "Y"), ("ancilla", 1, "X")],
            [("magic.encode", 11, "X"), ("magic.encode", 33, "Z"),
             ("measure", 6, "X"), ("gate", 0, "Y")],
            [("input", 5, "X"), ("logic", 35, "X"), ("couple", 4, "Z")],
        ]
        branches = set()
        for seed, faults in enumerate(cases):
            for dagger in (False, True):
                for ideal in (0, 1):
                    with self.subTest(seed=seed, dagger=dagger, ideal=ideal):
                        compact, physical = paired_chips(faults, seed)
                        draws = iter((ideal, seed))
                        compact.rng.getrandbits = lambda _: next(draws)
                        compact.t(0, dagger=dagger)
                        record = compact.injections[0][-1]
                        self.assertEqual(record["ideal"], ideal)
                        branches.add((ideal, record["decoded"]))
                        self.physical_injection(physical, record, faults)
                        self.assert_frame(compact, physical)
        self.assertEqual(branches, set(product(range(2), repeat=2)))
