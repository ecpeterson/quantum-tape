"""Local erosion, packed trajectories and the promotion deadline."""

import json
import unittest
from importlib.util import find_spec
from pathlib import Path
from random import Random
from types import SimpleNamespace

from php.walk_lake_live import _directions, update_live


class Chart:
    def __init__(self, blocked=(), width=5):
        self.blocked = blocked
        self.width = width
        self.ports, self.extrema = {}, {}

    def neighbor(self, q, x, y):
        h = (q[0] + x, q[1] + y)
        if 0 <= h[0] < self.width and 0 <= h[1] <= 5 and h not in self.blocked:
            return h


class ContractTests(unittest.TestCase):
    def test_partial_visibility_can_move_an_odd_survivor_across_the_cut(self):
        # d=11, F2 Z, boundary_triples key (201,10,0,1,5,0,4,0).
        for mode in (None, "deadline", "pure"):
            plane = Chart(width=11)
            current = {}
            history = []
            for hits in ([(1, 4), (5, 0), (6, 0), (7, 0)], [(8, 0)], []):
                fields, up = update_live(
                    plane,
                    current,
                    dict.fromkeys(hits, 1),
                    7,
                    (5, 2, 1),
                    guard="isolated" if mode != "pure" else None,
                    contraction=mode,
                )
                self.assertFalse(up)
                current = fields[0]
                history.append(sorted(current))
            if mode == "pure":
                self.assertEqual(history[1], [(3, 2), (5, 0), (6, 0), (7, 0), (8, 0)])
                self.assertEqual(history[2], [(6, 0)])
            else:
                self.assertEqual(history[1], [(1, 4), (7, 0), (8, 0)])
                self.assertEqual(history[2], [(1, 4)])

    def test_interval_image_for_every_support(self):
        # A point's multiplicity and its other coordinate do not enter
        # the projection. Exercise the implementation with shot masks.
        for n in range(1, 7):
            lanes = [
                {i for i in range(n) if mask >> i & 1} for mask in range(1, 1 << n)
            ]
            for i in range(n):
                on, lower, upper, distant = (
                    sum(1 << k for k, points in enumerate(lanes) if predicate(points))
                    for predicate in (
                        lambda a, i=i: i in a,
                        lambda a, i=i: min(a) < i,
                        lambda a, i=i: max(a) > i,
                        lambda a, i=i: max(a) >= i + 2,
                    )
                )
                steps = _directions(on, lower, upper, distant)
                for k, points in enumerate(lanes):
                    image = [i + x for x, mask in steps if (mask >> k) & 1]
                    if i not in points:
                        self.assertFalse(image)
                        continue
                    lo, hi = min(points), max(points)
                    if hi - lo >= 2:
                        lo, hi = lo + 1, hi - 1
                    else:
                        hi = lo
                    self.assertEqual(image, [min(hi, max(i, lo))])

    def test_eager_and_deadline_on_all_occupancies_of_a_sparse_grid(self):
        # 65536 independent trials, touching all four sides of the 5x6 box.
        grid = [(x, y) for x in (0, 1, 3, 4) for y in (0, 1, 4, 5)]
        n = 1 << len(grid)
        word = (1 << n) - 1
        masks = []
        for j in range(len(grid)):
            stride = 1 << j
            masks.append((word // ((1 << stride) + 1)) << stride)
        parity = sum(1 << k for k in range(n) if k.bit_count() % 2)
        for mode, age in (("pure", 0), ("deadline", 5)):
            old = {q: {age: bits} for q, bits in zip(grid, masks, strict=True)}
            fields, up = update_live(
                Chart(), old, {}, 7, (5, 2, 1), guard="isolated", contraction=mode
            )
            self.assertFalse(up)
            seen = 0
            for ages in fields[0].values():
                bits = ages[age + 1]
                self.assertFalse(seen & bits)
                seen |= bits
            self.assertEqual(seen, parity)

    def test_time_spans_and_parity_including_odd_collisions(self):
        rng = Random(1601)
        for mode, span in (("deadline", 4), ("pure", 5)):
            plane = Chart()
            state = {}
            expected = promotions = 0
            for t in range(span + 8):
                hits = {}
                if t <= span:
                    for i in range(160):
                        q = (rng.randrange(5), rng.randrange(6))
                        bits = rng.getrandbits(1024) & rng.getrandbits(1024)
                        hits[q] = hits.get(q, 0) ^ bits
                        expected ^= bits
                fields, up = update_live(
                    plane, state, hits, 7, (5, 2, 1), guard="isolated", contraction=mode
                )
                state = fields[0]
                for bits in up.values():
                    self.assertFalse(promotions & bits)
                    promotions |= bits
            self.assertFalse(state)
            self.assertEqual(promotions, expected)

    def test_no_diagonal_shortcut(self):
        # Both arms are visible, but u-then-v to their joint corner is blocked.
        plane = Chart(blocked={(1, 1)})
        old = {q: {0: 1} for q in ((2, 2), (0, 2), (2, 0))}
        state, up = update_live(plane, old, {}, 7, (5,), contraction="pure")
        self.assertFalse(up)
        self.assertEqual(state[0].get((2, 2)), {1: 1})
        self.assertNotIn((1, 1), state[0])

    def test_exact_mature_witnesses_in_the_python_rule(self):
        path = Path(__file__).resolve().parents[1] / "docs" / "walk-lake-mature.json"
        for chart in json.loads(path.read_text())["charts"]:
            plane = Chart()
            a, *rest = chart["witness_by_comparison"]
            self.assertEqual(len(rest), chart["max_comparisons"])
            state = {tuple(q): {1: 1} for q in a}
            for target in rest:
                fields, up = update_live(
                    plane, state, {}, 7, chart["radii"], guard="isolated"
                )
                self.assertFalse(up)
                state = fields[0]
                self.assertEqual(set(state), set(map(tuple, target)))

    @unittest.skipUnless(
        all(find_spec(x) for x in ("stim", "numpy", "pymatching")),
        "walking dependencies",
    )
    def test_schedules_reject_too_few_substeps(self):
        from php.walk_lake_overlap import Schedule, contraction_schedule

        with self.assertRaisesRegex(ValueError, "substeps"):
            Schedule(
                None, drift_periods=(0, 2, 2), live_radii=(5, 2), contraction="deadline"
            )
        with self.assertRaises(ValueError):
            contraction_schedule(SimpleNamespace(d=13), mode="unrecognized")
