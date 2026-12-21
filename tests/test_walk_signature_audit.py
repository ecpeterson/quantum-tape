"""Regression checks for the exhaustive logical table and physical selector."""

from importlib.util import find_spec
import random
import unittest
from unittest.mock import patch


@unittest.skipUnless(all(find_spec(p) for p in ("stim", "numpy")), "walking packages")
class SignatureAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from php.walk_signature_audit import densities
        cls.rho = densities()

    def test_exact_density_matches_signed_amplitudes(self):
        from php.walk_factory_theory import MASKS, Signature, accept_amplitudes, mass

        rng = random.Random(7294)
        self.assertEqual(tuple(self.rho[0, 0, 0]), (256, 256, 256, 256))
        for _ in range(128):
            sel, j = rng.randrange(1 << 15), rng.randrange(1 << 15)
            z, x = rng.randrange(32), rng.randrange(2)
            sig = Signature(sel, z, x)
            folded = z
            for i, p in enumerate(MASKS):
                if (sel & j) >> i & 1:
                    folded ^= p
            a, b = accept_amplitudes(sig, j)
            product = a.conjugate() * b * (1-1j)
            aa, bb = (a.conjugate()*a).real, (b.conjugate()*b).real
            if not x:
                aa, bb, product = bb, aa, product.conjugate()
            state = self.rho[x, sel, folded]
            self.assertEqual(tuple(state), (aa, bb, product.real, product.imag))
            success, bad = mass(sig, j)
            self.assertEqual(512 * success, sum(state[:2]))
            self.assertEqual(1024 * bad, sum(state[:2]) - sum(state[2:]))

    def test_quotients_and_distinct_mark_counts(self):
        from php.walk_signature_audit import check_marks, check_quotients

        self.assertEqual(check_quotients(self.rho)["signatures"], 1 << 21)
        marks = check_marks(self.rho)
        self.assertEqual(marks["marked_subsets"], 2881)
        self.assertEqual(marks["cases_with_multiplicity"], 61440)
        self.assertEqual(marks["distinct_signatures"], 51781)
        self.assertEqual(marks["positive_acceptance"], 26326)

    def test_selector_symmetry_requires_parity_in_y_read(self):
        from php.walk_signature_audit import receiver, receiver_pair

        self.assertEqual(len(receiver_pair(3)["branches"]), 2)

        def omit_selector(d, j):
            circuit, info = receiver(d, j)
            if j:
                info["read"] = sorted(set(info["read"]) ^ set(info["selector"]))
            return circuit, info

        with patch("php.walk_signature_audit.receiver", omit_selector):
            with self.assertRaisesRegex(ValueError, "broken selector symmetry"):
                receiver_pair(3)
