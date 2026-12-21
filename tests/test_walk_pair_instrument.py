"""Compare adaptive joint signs with explicit parity projections on data."""

from importlib.util import find_spec
from itertools import combinations, product
import json
from math import sqrt
from pathlib import Path
from random import Random
from types import SimpleNamespace
import unittest


@unittest.skipUnless(find_spec("stim") and find_spec("numpy"), "walking dependencies")
class InstrumentTests(unittest.TestCase):
    def test_prefix_and_late_report(self):
        from php.walk_pair_instrument import _prefix

        # Absolute records agree even if the second arm measures extra qubits.
        head = "TICK\nM 0\n" + "TICK\n" * 6

        def get(extra, offset):
            annotations = f"OBSERVABLE_INCLUDE(10) rec[{offset}]\nDETECTOR rec[{offset}]"
            return _prefix(SimpleNamespace(text=head + extra + annotations), 1, 1)

        self.assertEqual(get("", -1), get("M 1\n", -2))
        with self.assertRaisesRegex(ValueError, "late selector"):
            get("M 1\n", -1)

        doc = Path(__file__).resolve().parents[1] / "docs/walk-pair-instrument.json"
        rows = json.loads(doc.read_text())["prefix"]
        self.assertEqual([r["d"] for r in rows], [3, 5, 7])
        self.assertEqual([r["pairs_through"] for r in rows], [34, 64, 64])
        for r in rows:
            self.assertEqual((r["last_physical_endpoint"], r["last_elementary_endpoint"]), (1, 1))
            self.assertLess(r["pairs_through"] + 2, r["deadline"])

    @staticmethod
    def pauli(state, frame):
        """Apply X^x Z^z to every column in computational coordinates."""
        import numpy as np

        n = len(state)
        x, z = frame % n, frame // n
        result = np.empty_like(state)
        for k in range(n):
            result[k ^ x] = (-1) ** ((z & k).bit_count()) * state[k]
        return result

    def direct(self, resource, data, port, fix, j, outcomes):
        """Project an actual input tensor, retaining both X readout outcomes.

        Remove path-independent factors for the raw X reads and Y parity.
        Leave the first parity probability and the resource norm untouched.
        """
        import numpy as np

        read_x, y_sign, second, read_y = outcomes
        cx = [k ^ ((k & 1) << 4) for k in range(32)]
        state = self.pauli(np.eye(32, dtype=complex)[cx], data)
        r = self.pauli(np.asarray(resource, dtype=complex), port)
        q = j ^ (fix >> 10)
        joint = np.einsum("ij,k->ikj", state, r)
        y = [1, (-1) ** y_sign * 1j]
        for i in range(32):
            b = i >> 4
            # Project first ZZ, measure the resource in X, apply readout Z.
            anc = b ^ q
            state[i] = joint[i, anc] * (-1) ** (read_x * (anc + b))
            if j:
                # Consume an actual Y eigenstate including its measured signs.
                anc = b ^ second
                state[i] *= y[anc] * (-1) ** (read_y * anc)
                state[i] *= (-1) ** (b * (second ^ read_y ^ y_sign))
        return self.pauli(state[cx], fix & 1023)

    def assertSameOperator(self, actual, expected):
        import numpy as np

        # Align on one nonzero matrix element only. A norm change fails.
        i = np.argmax(np.abs(expected))
        phase = actual.flat[i] / expected.flat[i] if abs(expected.flat[i]) > 1e-15 else 1
        self.assertAlmostEqual(abs(phase), 1)
        np.testing.assert_allclose(actual, phase * expected, atol=1e-13, rtol=0)

    def test_unequal_populations_all_projections_and_score(self):
        import numpy as np
        from php.walk_factory_theory import Signature
        from php.walk_pair import score
        from php.walk_pair_instrument import joined, consume

        r = np.array([2 + 3j, -1 + 1j]) / sqrt(15)
        target = np.diag([(1 + 1j) / sqrt(2) if ((i >> 4) ^ i) & 1 else 1 for i in range(32)])
        rng = Random(396)
        for j, x, z, port, s in product(range(2), range(2), range(2), range(4), range(2)):
            factory = Signature(0, z, x)
            actual_resource = self.pauli(r, x | z << 1)
            prefix = SimpleNamespace(amplitudes=actual_resource, x=x, fidelity=None)
            for data in (0, 16, rng.getrandbits(10)):
                fix = (s << 10) | (rng.getrandbits(10) if data not in (0, 16) else 0)
                sig = joined(factory, data, port, fix, j)
                op = consume(r, sig.selector, sig.output, j)
                raw = self.direct(actual_resource, data, port, fix, j, rng.choices((0, 1), k=4))
                self.assertSameOperator(op, raw)
                # Choi parity mass is 1/2, including unbalanced resources.
                self.assertAlmostEqual(float(np.vdot(raw, raw).real / 32), 0.5)
                got = score(prefix, j ^ sig.selector, j, data, port, fix)
                self.assertAlmostEqual(got["fidelity"], 2 * abs(np.vdot(target, raw) / 32) ** 2)

        for j, outcomes in product((0, 1), product((0, 1), repeat=4)):
            sig = joined(Signature(0, 0, 0), 523, 3, 1827, j)
            op = consume(r, sig.selector, sig.output, j)
            self.assertSameOperator(op, self.direct(r, 523, 3, 1827, j, outcomes))

    def test_arbitrary_data_branch_weights(self):
        import numpy as np
        from php.walk_factory_theory import Signature
        from php.walk_pair_instrument import joined, consume

        r = (1, 0)
        arms = []
        for j in (0, 1):
            # The two suffixes can have different output faults.
            sig = joined(Signature(0, 0, 0), 0, 0, 17 * j, j)
            arms.append(consume(r, sig.selector, sig.output, j))
        np.testing.assert_allclose(sum(k.conj().T @ k for k in arms), np.eye(32))
        self.assertEqual([np.linalg.norm(k[:, 0]) ** 2 for k in arms], [1, 0])
        self.assertEqual([np.linalg.norm(k[:, 1]) ** 2 for k in arms], [0, 1])

    def test_actual_factory_amplitudes_and_representatives(self):
        import numpy as np
        from php.walk_factory_theory import signature
        from php.walk_pair_instrument import joined, kraus, canonical
        from php.walk_teleport_factory import Prefix

        rng = Random(9443)
        accepted = relabelled = 0
        for _ in range(128):
            packets = [rng.getrandbits(14) for _ in range(34)] + [0]
            branches = rng.getrandbits(15)
            factory = signature(packets, branches)
            state = Prefix.from_packets(packets, branches, 0)
            raw = np.array(state.amplitudes) * sqrt(state.probability) if state.accepted else (0, 0)
            accepted += state.accepted
            data, port, fix = rng.getrandbits(10), rng.getrandbits(2), rng.getrandbits(11)
            for j in (0, 1):
                sig = joined(factory, data, port, fix, j)
                alt = canonical(sig, branches, j)
                relabelled += state.accepted and alt.selector != sig.selector
                ref = self.direct(raw, data, port, fix, j, rng.choices((0, 1), k=4))
                self.assertSameOperator(kraus(sig, branches, j), ref)
                self.assertSameOperator(kraus(alt, branches, j), ref)
        self.assertGreater(accepted, 32)
        self.assertGreater(relabelled, 32)

    def test_spurious_selector_if_initial_x_is_omitted(self):
        import numpy as np
        from dataclasses import replace
        from php.walk_factory_theory import signature
        from php.walk_pair_instrument import joined, kraus

        for j in (0, 1):
            base = joined(signature([0] * 35, 0), 0, 0, 0, j)
            gauge = joined(signature([0, 1] + [0] * 33, 0), 0, 0, 0, j)
            self.assertEqual(gauge.selector, 1)
            ref = kraus(base, 0, j)
            self.assertSameOperator(kraus(gauge, 0, j), ref)
            broken = kraus(replace(gauge, selector=0), 0, j)
            self.assertAlmostEqual(abs(np.vdot(ref, broken) / 16) ** 2, 0.5)

    def test_marks_and_odd_triples(self):
        import numpy as np
        from php.walk_factory_theory import MASKS, Signature
        from php.walk_pair_instrument import audit, joined, kraus

        stats = audit()
        self.assertEqual(stats["operators_by_mark_count"], [2, 180, 7560])
        self.assertEqual(stats["changed_selector_labels"], 1024)
        for j in (0, 1):
            target = kraus(joined(Signature(0, 0, 0), 0, 0, 0, j), 0, j)
            damaged = 0
            for p, q, r in combinations(MASKS, 3):
                sig = joined(Signature(0, p ^ q ^ r, 0), 0, 0, 0, j)
                op = kraus(sig, 0, j)
                self.assertAlmostEqual(abs(np.vdot(target, op)), 0)
                if np.linalg.norm(op):
                    self.assertAlmostEqual(np.linalg.norm(op), 4)
                    damaged += 1
            self.assertEqual(damaged, 35)

    def test_low_eleven_bits_match_physical_join(self):
        from php.walk_factory_theory import Signature
        from php.walk_pair_audit import _sign
        from php.walk_pair_instrument import joined

        for j, (i, width) in product((0, 1), enumerate((2, 10, 11))):
            for bit in range(width):
                port, data, fix = (1 << bit if k == i else 0 for k in range(3))
                sig = joined(Signature(0, 0, 0), data, port, fix, j)
                self.assertEqual(sig.word(), _sign(i, 1 << bit, j))
