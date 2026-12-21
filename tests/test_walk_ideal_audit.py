"""Regressions for independent ideal-history columns at surgery and lap cuts."""
from importlib.util import find_spec
import unittest


@unittest.skipUnless(all(find_spec(p) for p in ("stim", "pymatching", "numpy")), "walking packages")
class IdealAuditTests(unittest.TestCase):
    def test_final_signature(self):
        from php.walk_ideal_audit import signature_check

        result = signature_check()
        self.assertEqual(len(result['branches']), 17)
        self.assertEqual(result['port_lines'], 6052)
        self.assertEqual(result['raw_directions'], 510)

    def test_compiled_comparisons(self):
        from php.walk_ideal_audit import generators
        from php.walk_port_rank import JOINS, layout

        # Check exact spacetime coordinates, including retirements, the
        # diagonal T birth, mixed transition and ideal PARK closure.
        for name in JOINS:
            with self.subTest(name=name):
                incoming, outgoing, rows = layout(5, name)
                last = incoming if name == 'PARK' else outgoing
                vertices = [(t, x, y) for t, row in enumerate([*rows, last]) for x, y in row]
                self.assertEqual(len(vertices), len(set(vertices)))
                actual = {v for pos, hits, mask, kind in generators(5, name) for v in hits}
                self.assertEqual(set(vertices), actual)

    def test_source_port_and_zero_degree(self):
        from php.walk_ideal_audit import _join, _template

        a, _, tail = _template(5, 2, 'T+Y')
        b, head, _ = _template(5, 2, 'S+NARROW')
        joint = _join(5, 2, 'T+Y', 'S+NARROW', tail, head)
        for result in (a, b, joint):
            self.assertEqual(result['violations'], 0)
        self.assertGreater(joint['redundant'], 0)
        self.assertGreater(a['raw'], 0)
        self.assertLessEqual(a['max_raw_radius'], 8)
        self.assertGreater(a['labelled_zero'], 0)
        for item in (a, b):
            self.assertEqual(sum(item['degree']), item['generators'])
            self.assertEqual(item['interior_assignments'] + 4*(item['head']+item['tail']),
                             8*item['generators'])

    def test_retirement_alias(self):
        from php.walk_ideal_audit import generators, _template

        good = _template(5, 2, 'NARROW')[0]
        bad = _template(5, 2, 'NARROW', alias_retirement=True)[0]
        self.assertEqual(good['violations'], 0)
        self.assertGreater(bad['violations'], 0)
        # Two Z components see the same check center one comparison apart.
        # Merging those vertices would hide the XOR mask 64 ^ 128.
        for alias in (False, True):
            edges = generators(5, 'NARROW', alias_retirement=alias)
            pair = [(hits, mask) for pos, hits, mask, kind in edges
                    if (kind, pos, mask) in (('e', (19, 43, 1), 64), ('u', (20, 45, 1), 128))]
            self.assertEqual(pair, [(((19+int(alias), 44, 2),), 64), (((20, 44, 2),), 128)])
