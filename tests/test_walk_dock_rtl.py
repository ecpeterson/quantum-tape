"""Exercise the actual gate-selection multicast, including corrupt branches."""
import unittest
from importlib.util import find_spec
from random import Random
from shutil import which

HAVE = all(find_spec(module) for module in ("numpy", "stim", "pymatching"))
if HAVE:
    from php.walk_dock_rtl import layout, simulate, simulate_many, verify


def _schedule():
    """A group occupies five ticks. Regeneration adds five ticks over a relay."""
    tree, _ = layout()
    for i, (_, depth) in enumerate(tree.values()):
        if depth:
            for group in range(5):
                yield i, depth, depth - 1 + 5 * ((depth - 1) // 5) + 6 * group


@unittest.skipUnless(HAVE and which("iverilog") and which("vvp"), "needs walk extras and Icarus")
class DockRTLTests(unittest.TestCase):
    def test_temporal_packets_and_source_lanes(self):
        # All eight possible source words, no reset between messages. After
        # launch the bench drives source_j unknown to catch accidental reuse.
        cases = [(s, {}) for s in range(8)]
        for (s, _), trace in zip(cases, simulate_many(cases), strict=True):
            result = verify(s, trace)
            self.assertEqual(result["last_ready"], 55)
            self.assertEqual(result["wrong_taps"], 0)
            self.assertEqual(result["transmissions"], 2425)
            self.assertEqual(trace[0]["tap_valid"], 1)
            self.assertEqual(trace[-1]["tap_valid"], (1 << 98) - 1)
            for row in trace:
                self.assertEqual(row["tx"], row["tx_valid"] if s.bit_count() >= 2 else 0)

    def test_wire_values_and_regeneration(self):
        # Distinguish different parent edges even when clean messages would
        # look identical. All 2,425 valid link positions can be corrupted.
        tree, _ = layout()
        ids = {q: i for i, q in enumerate(tree)}
        valid = [0] * 56
        for i, _, t in _schedule():
            for j in range(t, t + 5):
                valid[j] |= 1 << i
        rng = Random(12345)
        cases = [(s, {t: rng.getrandbits(98) & mask for t, mask in enumerate(valid)})
                 for s in (7, 0, 5, 2)]
        for (s, _), trace in zip(cases, simulate_many(cases), strict=True):
            verify(s, trace)
            self.assertEqual([r["tx_valid"] for r in trace], valid)
            received = [r["tx"] ^ r["flip"] for r in trace]
            nodes = list(tree)
            for i, depth, t in _schedule():
                if depth == 1:
                    expected = [int(s.bit_count() >= 2)] * 5
                else:
                    parent = ids[tree[nodes[i]][0]]
                    regen = (depth - 1) % 5 == 0
                    first = t - (6 if regen else 1)
                    symbols = [(received[j] >> parent) & 1 for j in range(first, first + 5)]
                    expected = [int(sum(symbols) >= 3)] * 5 if regen else symbols
                actual = [(trace[j]["tx"] >> i) & 1 for j in range(t, t + 5)]
                self.assertEqual(actual, expected, (i, t))

    def test_wrong_subtree_and_local_failure(self):
        # Link 1 fans out to 60 taps. Eight of the nine selected uses
        # cannot break three groups. Repeating at depth 15 reaches one tap.
        nine = (0, 1, 2, 6, 7, 8, 12, 13, 14)
        cases = [(5, {t: 2 for t in range(5)})]
        cases += [(7, {t: 2 for t in nine if t != skip}) for skip in nine]
        cases += [(0, {t: 2 for t in nine}), (7, {24+t: 1 << 95 for t in nine})]
        results = [verify(s, trace) for (s, _), trace in zip(cases, simulate_many(cases), strict=True)]
        self.assertEqual([r["wrong_taps"] for r in results], [0] * 10 + [60, 1])

    def test_flip_only_when_link_used(self):
        with self.assertRaisesRegex(ValueError, "idle link"):
            simulate(7, {5: 2})

    @unittest.skipUnless(which("yosys") or which("yowasp-yosys"), "needs Yosys with ABC")
    def test_mapped_trace(self):
        cases = [(5, {t: 2 for t in range(5)}),
                 (0, {t: 2 for t in (0, 1, 2, 6, 7, 8, 12, 13, 14)})]
        self.assertEqual(simulate_many(cases), simulate_many(cases, mapped=True))
