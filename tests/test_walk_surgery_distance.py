"""Cross-check projected physical signatures and the moving surgery controls."""

import unittest
from importlib.util import find_spec

HAVE = find_spec("stim") and find_spec("pymatching")
if HAVE:
    from php.walk_bridge import bridge
    from php.walk_circuit import walking_memory
    from php.walk_decode import with_noise
    from php.walk_head import parity_head
    from php.walk_program import SLOTS
    from php.walk_ring import Ring
    from php.walk_surgery_distance import _edges, _graph, _shortest, audit, experiment, swap_middle


def stim_signatures(noisy, basis=None):
    """Project each undecomposed Stim error, including mixed-axis CX errors."""
    coords = noisy.get_detector_coordinates()
    signatures = set()
    for error in noisy.detector_error_model():
        if error.type != "error":
            continue
        hits = []
        mask = 0
        for target in error.targets_copy():
            if target.is_logical_observable_id():
                mask ^= 1 << target.val
            elif basis is None or coords[target.val][-1] == (basis == "X"):
                hits.append(target.val)
        if hits or mask:
            signatures.add((*sorted(hits, reverse=True), *([-1] * (2 - len(hits))), mask))
    return signatures


@unittest.skipUnless(HAVE, "needs walk extras")
class SurgeryDistanceTest(unittest.TestCase):
    def test_lake_memory(self):
        # Compare directly to the d-round noisy circuit used in the low-weight
        # Lake audit. Its first reset and last readout are ideal, but errors
        # there are parallel to occupied idles in the first and last rounds.
        d = 7
        width = 2 * (d + 1) * SLOTS
        c = walking_memory(d, d, circumference=width)
        ids = {-1: -1}
        for i, (x, y, t, b) in c.get_detector_coordinates().items():
            if b == 0:
                col = d - int((x - t) % width) // 2 - 1
                row = int(y - t % 2) // 4
                ids[i] = (int(t) * (d - 1) + col) * ((d + 1) // 2) + row
        edges, _ = _edges(c, "Z")
        remapped = {(max(ids[a], ids[b]), min(ids[a], ids[b]), m) for a, b, m in edges}
        self.assertEqual(remapped, stim_signatures(bridge(d, d, 0.001).circuit))
        self.assertEqual(audit(c, "Z")["signs"][0]["distance"], d)
        self.assertEqual(audit(swap_middle(c, 0, d), "Z")["signs"][0]["distance"], 4)

    def test_exact_projection(self):
        for a, b in ("ZZ", "XX", "XZ"):
            c = parity_head(3, a, readout=b, moving=True)
            for trial in (c, swap_middle(c, 2, 3)):
                edges, counts = _edges(trial, b)
                self.assertGreater(counts["idle"], 0)
                # Idles parallel the preceding active gate or a harmless reset stabilizer.
                self.assertEqual(set(edges), stim_signatures(with_noise(trial), b))

    def test_one_lap(self):
        row = experiment(3)
        self.assertEqual(row["native"], [3] * 7)
        self.assertEqual(row["exchanged"], [2] * 7)
        self.assertEqual(row["exchanged_clean_middle_CX"], [3] * 7)
        for k, cut in enumerate(row["cuts"], start=1):
            self.assertEqual(cut, {"k": k, "live_ZZ": k, "split": [k, 3, 3, 3, k]})

    def test_merged_control(self):
        ring = Ring(5)
        c = parity_head(5, **ring.head_args)
        altered = swap_middle(c, ring.before, 5)
        for trial, distance in ((c, 5), (altered, 3)):
            for i, row in enumerate(audit(trial, "Z")["signs"]):
                self.assertTrue(row["mask"] & (1 << i))
                self.assertEqual(row["distance"], distance)
                self.assertEqual(len(row["faults"]), distance)

    def test_odd_interior_cycles(self):
        # The boundary walk around the triangle repeats the stem. A silent
        # witness needs just the triangle, or two parallel edges for bit 2.
        graph, roots = _graph({
            (0, -1, 0): "stem",
            (1, 0, 0): "a", (2, 1, 0): "b", (2, 0, 1): "c",
            (4, 3, 0): "d", (4, 3, 2): "e",
        })
        self.assertEqual(_shortest(graph, 1, roots), (1, ["a", "b", "c"]))
        self.assertEqual(_shortest(graph, 2, roots), (2, ["d", "e"]))

    def test_fail_closed(self):
        with self.assertRaisesRegex(ValueError, "basis"):
            audit(parity_head(3), "X")
