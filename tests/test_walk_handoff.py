"""Window readout distances and explicit undetected report flips."""
from importlib.util import find_spec
from itertools import product
import unittest

HAVE = find_spec("stim") and find_spec("pymatching")
if HAVE:
    import numpy as np
    from scipy.sparse import csc_matrix

    from php.walk_handoff import distances, shortest_undetected


@unittest.skipUnless(HAVE, "needs optional walking packages")
class HandoffTests(unittest.TestCase):
    def test_all_labels_against_enumeration(self):
        # Include an invisible report, three boundary edges, two parallel
        # edges and a triangle. Check labels in the detector span too.
        h = csc_matrix([[0, 1, 0, 0, 1, 1, 0, 1],
                        [0, 0, 1, 0, 1, 1, 1, 0],
                        [0, 0, 0, 1, 0, 0, 1, 1]])
        words = np.array(list(product((0, 1), repeat=h.shape[1])))
        silent = words[~((h @ words.T) & 1).any(axis=0)]
        for label in words:
            odd = silent[(silent @ label) % 2 == 1]
            witness = shortest_undetected(h, label)
            if not len(odd):
                self.assertIsNone(witness)
                continue
            self.assertEqual(len(witness), odd.sum(axis=1).min())
            self.assertFalse((h[:, witness].sum(axis=1) % 2).any())
            self.assertEqual(sum(label[i] for i in witness) % 2, 1)

    def test_non_graphlike(self):
        with self.assertRaisesRegex(ValueError, "at most two"):
            shortest_undetected(csc_matrix([[1], [1], [1]]), [1])

    def test_sign_distances(self):
        for d in (3, 5, 7):
            with self.subTest(d=d):
                result = distances(d)
                self.assertEqual(result["T"]["a"]["distance"], d)
                for receiver, z in (("open", 1), ("moving", 2), ("parked", d+1)):
                    info = result[receiver]
                    self.assertEqual(info["x0"]["distance"], d)
                    self.assertEqual(info["z0"]["distance"], z)
                self.assertEqual(result["parked"]["prefix_reports"], d*(d*d-1))
