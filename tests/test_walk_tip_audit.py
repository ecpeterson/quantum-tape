"""Check resource preparation, parked extraction and intact fault signatures."""
from importlib.util import find_spec
import unittest


HAVE = find_spec("stim") and find_spec("numpy")
if HAVE:
    from php.walk_circuit import checks, data_sites, logical_sites, step
    from php.walk_tip_audit import MODES, audit, basis, cleaned_lines


@unittest.skipUnless(HAVE, "requires the walking-circuit environment")
class TipAuditTests(unittest.TestCase):
    def test_logical_lines(self):
        for d in range(3, 42, 2):
            for mode in MODES:
                for b in "XZ":
                    line = logical_sites(d, b)
                    self.assertIn((1, 1), line)
                    self.assertIsNone(basis(mode, 1, 1))
                    self.assertTrue(all(basis(mode, *q) == b for q in line - {(1, 1)}))
            lines = cleaned_lines(d)
            self.assertEqual(lines["X"], {(i, i) for i in range(d)})
            self.assertEqual(lines["Z"], {(0, 0)} | {(i, i+1) for i in range(d-1)})

    def test_stationary_check_directions(self):
        for d in (3, 5, 7, 9, 17):
            extraction = step(d, stationary=True)
            data = data_sites(d)
            stabilizers = checks(d)
            self.assertEqual(extraction.contract, extraction.expand)
            self.assertEqual(extraction.contract, {q: {q} for q in stabilizers})
            self.assertFalse(any(extraction.observable.values()))
            for layer in extraction.cx:
                for c, t in layer:
                    if c in data:
                        b, neighbors = stabilizers[t]
                        self.assertEqual(b, "Z")
                        self.assertIn(c, neighbors)
                    else:
                        b, neighbors = stabilizers[c]
                        self.assertEqual(b, "X")
                        self.assertIn(t, neighbors)

    def test_intact_t_and_y(self):
        # No external Y archive needed. The resident source masks are bundled.
        original = audit(5, True, "row")
        self.assertEqual(original["silent_phase_top_resets"], [3, 5, 7, 9])
        self.assertEqual(original["silent_pauli_counts"], {512: 35, 1024: 13, 1536: 3})
        self.assertEqual(original["ambiguous_syndromes"], 29)

        strict = audit(5, True, "strict")
        self.assertEqual(strict["silent_phase_top_resets"], [3, 5])
        self.assertEqual(strict["silent_paulis"], 36)
        self.assertEqual(strict["ambiguous_syndromes"], 18)

        wedge = audit(5, True, "inclusive")
        self.assertEqual(wedge["silent_phase_top_resets"], [])
        self.assertEqual(wedge["silent_pauli_counts"], {512: 3, 1024: 12, 1536: 3})
        self.assertEqual(wedge["max_radius_tick"], {"silent": [2, 5], "ambiguous": [6, 11]})
        self.assertEqual(wedge["ambiguous_by_hit_count"], {1: 4, 2: 5, 3: 2})
        self.assertEqual(wedge["distinct_location_pairs_by_xor"], {512: 359, 1024: 576, 1536: 186})


if __name__ == "__main__":
    unittest.main()
