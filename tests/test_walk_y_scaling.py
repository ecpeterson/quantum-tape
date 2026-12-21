import unittest
from importlib.util import find_spec

from php.walk_y_scaling import _new, _old, certificate, compare, launch
from php.walk_source import source
from php.walk_circuit import checks


class ExtendedLaunchTests(unittest.TestCase):
    def test_bundles(self):
        for d in (3,5,7):
            compare(launch(d), source(d))

    @unittest.skipUnless(find_spec("stim"), "Stim required for Clifford identities")
    def test_stencils(self):
        result = certificate()
        self.assertEqual(result["mask_classes"], 39)
        self.assertEqual(len(result["templates"]), 18)
        for t in result["templates"]:
            d = t["d"]
            self.assertEqual(t["old"], d*d-1)
            self.assertEqual(t["final"], d*d+d-2)
            self.assertEqual(t["independent_pairs"], d-1)
            self.assertEqual(t["maximum_incidence"], 2)

    def test_sweep(self):
        for d in range(5,42,2):
            terms = {v: p for p in checks(d) for v in _new(d, p)}
            for a in range(1,d):
                pair = _old(d, (2*a, 2*(d-a)))[1]
                self.assertEqual(terms[pair[0]], (2*a, 2*(d-a)))
                self.assertEqual(terms[pair[1]], (2*a, 2*(d-a+1)))
                self.assertEqual(sum(sum(q) <= 2*d for q in pair), 1)
                for r,c in ((0,d-1), (d-1,0)):
                    self.assertEqual((terms[pair[0]][1] <= 2*r) ^
                                     (terms[pair[1]][0] <= 2*c), True)

    @unittest.skipUnless(find_spec("stim"), "Stim required for integrated flows")
    def test_beyond_archive(self):
        import stim
        from php.walk_y import _operators, _check_boundary

        d = 19
        s = launch(d)
        self.assertEqual(len(s.layers), 12*(d+1))
        ids = {q:j for j,q in enumerate(sorted(s.footprint))}
        c = stim.Circuit()
        for layer in s.layers:
            for op, *qs in layer:
                c.append(op, [ids[q] for q in qs])
            c.append("TICK")
        self.assertEqual(c.num_measurements, s.num_measurements)
        _check_boundary(c, _operators(d,0,ids), s.checks, s.sign)
        ref = c.reference_sample()
        for expected, terms in s.detectors:
            self.assertEqual(sum(int(ref[t]) for t in terms)%2, expected)
            c.append("DETECTOR", [stim.target_rec(t-s.num_measurements) for t in terms])
        self.assertEqual(c.detector_error_model().num_detectors, len(s.detectors))
