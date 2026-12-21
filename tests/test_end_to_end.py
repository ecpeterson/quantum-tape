"""Compare whole-device behavior with dense execution of the source circuit."""

import random
import unittest

from php.circuit import ARITY, Circuit, Gate
from php.s5_3_processor import run
from tests.test_state import Dense


class EndToEndTests(unittest.TestCase):
    def test_routed_circuits_against_dense_source_gates(self):
        rng = random.Random(1234)
        for trial in range(10):
            n = rng.randint(2, 6)
            gates = [Gate("H", i) for i in range(n)]
            for _ in range(rng.randint(8, 18)):
                op = rng.choice("H H T T S X Z CS CZ CX SWAP".split())
                gates.append(Gate(op, *rng.sample(range(n), ARITY[op])))

            # The first lap initializes every slot to |1⟩. The oracle then
            # applies each source gate directly, without any routing or tiles.
            reference = Dense(n)
            for i in range(n):
                reference.apply("x", i, i)
            for op, a, b in gates:
                reference.apply(op.lower(), a, b if b is not None else a)

            with self.subTest(trial=trial, n=n):
                state = run(Circuit(n, tuple(gates))).state
                probs = state.probabilities()
                # Ancillas and padding must return to |1⟩ as well.
                suffix = "1" * (state.n - n)
                for k, amp in enumerate(reference.a):
                    key = f"{k:0{n}b}" + suffix
                    self.assertAlmostEqual(probs.get(key, 0), abs(amp) ** 2, places=11)
                for i in range(n):
                    for actual, expected in zip(state.bloch(i), reference.bloch(i)):
                        self.assertAlmostEqual(actual, expected, places=11)
