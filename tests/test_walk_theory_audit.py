"""Negative controls and independent mixed-station parity checks."""
from dataclasses import replace
from importlib.util import find_spec
import unittest


class TheoryAuditTests(unittest.TestCase):
    def test_local_y_certificate(self):
        from php.walk_y_audit import audit
        for d in (5,17,33,41):
            result = audit(d)
            self.assertEqual(result["negative_gates"], 2*d+2)
            if d >= 17:
                self.assertGreater(result["reports"], d*d)
                self.assertGreaterEqual(result["incoming_data"], d*d-1)

    def test_missing_y_term(self):
        from php.walk_y_audit import parity_certificate, signed_transition
        from php.walk_y_scaling import launch
        s = launch(17)
        bad = replace(s, sign=s.sign[1:])
        for check in (signed_transition, parity_certificate):
            with self.assertRaises(ValueError):
                check(17, bad)

    @unittest.skipUnless(all(find_spec(p) for p in ("stim", "numpy", "pymatching")), "walking packages")
    def test_two_real_locations(self):
        from php.walk_retire_audit import physical_pairs
        row = physical_pairs(5,"NARROW")
        self.assertEqual(row["first_pair"], ((45,1), (19,44,2), (20,44,2)))
        self.assertEqual(row["matched_sites"], 5)
        self.assertEqual(row["changed_packet"], 192)

    def test_alias_distribution(self):
        from php.walk_retire_audit import phase_masks, aliased_law, MASKS
        d, p, eta = 7, .024, .013
        # Evolve the distribution by the individual correlated pairs.
        law = [1.0]+[0.0]*31
        for v in phase_masks():
            for _ in range(d):
                law = [(1-p*p)*law[i]+p*p*law[i^v] for i in range(32)]
        expected = aliased_law(d,p,eta)
        for mask in MASKS:
            accepted = [(1-eta)*law[i]+eta*law[i^mask] for i in range(2)]
            self.assertAlmostEqual(sum(accepted), expected["accept"])
            self.assertAlmostEqual(accepted[1], expected["joint_bad"])

