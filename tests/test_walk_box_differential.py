"""Compare compressed box proposals with elimination on the original hits."""

from itertools import combinations, product
import random
import unittest

from php.walk_box_decoder import Boxes
from php.walk_local_lift import Column, LocalSpace


def direct_decode(positions, columns, hits, scales, period):
    """Rebuild each padded graph and solve it without cell summaries."""
    active = set(hits)
    stages = []
    for radius in scales:
        width = radius // 2
        halo = width // 4

        def centers_at(value):
            # A half-open core contains value iff value-radius < c <= value+radius.
            first = ((value - radius) // width + 1) * width
            return range(first, value + radius + 1, width)

        centers = set()
        for hit in active:
            for t, x, y in product(*(centers_at(v) for v in positions[hit])):
                centers.add((t, x % period if period else x, y))

        def inside(vertex, center, extent):
            t, x, y = positions[vertex]
            ct, cx, cy = center
            dx = x - cx
            if period:
                dx = (dx + period // 2) % period - period // 2
            return (-extent <= t - ct < extent and -extent <= dx < extent
                    and -extent <= y - cy < extent)

        valid = {}
        for center in centers:
            target = frozenset(u for u in active if inside(u, center, radius))
            allowed = {u for u in range(len(positions)) if inside(u, center, radius + halo)}
            # Include whole columns only. Halo vertices have zero target even
            # when a different proposal could erase an active hit there.
            space = LocalSpace((i, edge) for i, edge in enumerate(columns)
                               if edge.detectors <= allowed)
            if space.solve(target) is not None:
                valid[center] = target

        # Check all pairs of actual hit sets, including equal and incomparable
        # overlaps. The implementation instead indexes proposals by cell.
        selected = []
        for center, target in valid.items():
            if all(target.isdisjoint(other) or other < target or
                   (other == target and neighbor >= center)
                   for neighbor, other in valid.items()):
                selected.append(center)
        for center in selected:
            active.difference_update(valid[center])
        cells = {tuple(v // width * width for v in positions[u]) for u in active}
        stages.append((len(centers), len(valid), sorted(selected), len(cells)))
        if not active:
            break
    return stages, sorted(cells)


class BoxDifferentialTests(unittest.TestCase):
    def test_three_levels_against_direct_elimination(self):
        rng = random.Random(275921)
        scales = (2, 8, 32)
        for case in range(160):
            n = rng.randint(4, 17)
            period = rng.choice((128, 256, None))
            with self.subTest(case=case, period=period):
                positions = [(rng.randrange(-3, 5), rng.randrange(-22, 22), rng.randrange(-4, 4))
                             for _ in range(n)]
                if period:
                    positions = [(t, x % period, y) for t, x, y in positions]
                columns = [Column(positions[u], frozenset((u, v)), rng.randrange(256))
                           for u, v in combinations(range(n), 2) if rng.random() < .22]
                columns.extend(Column(positions[u], frozenset((u,)), rng.randrange(256))
                               for u in range(n) if rng.random() < .35)
                hits = frozenset(u for u in range(n) if rng.randrange(2))

                expected, remaining = direct_decode(positions, columns, hits, scales, period)
                # Arbitrary labels can differ between valid lifts. Trace checks
                # the actual signed lift committed by the compressed solver.
                decoder = Boxes(positions, columns, period=period, trace=True)
                _, cells, log = decoder.decode(hits, scales)
                actual = [(s["candidates"], s["valid"], s["winners"], s["remaining"])
                          for s in log]
                self.assertEqual(actual, expected)
                self.assertEqual(cells, remaining)
