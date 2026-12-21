"""Cross-check the compressed memory channel against the actual recovery tile."""

from collections import Counter
from itertools import combinations, product
import math
import random
import unittest

from php.s4_5_blocks import logical_channel, logical_pauli
from php.s4_5_memory import DECODE, ENCODE, RECOVER
from php.state import State


def bell_after_recovery(pattern):
    """Decode the recovered block and its untouched reference into Bell labels."""
    s = State(10)
    s.h(0)
    s.h(9)
    s.cz(0, 9)
    s.h(9)
    ENCODE.follow(s)
    for i, op in enumerate(pattern):
        if op in "XY":
            s.x(i)
        if op in "YZ":
            s.z(i)
    RECOVER.follow(s)
    DECODE.follow(s)
    # Inverse Bell preparation leaves the Z bit on 0 and the X bit on 9.
    s.h(9)
    s.cz(0, 9)
    s.h(9)
    s.h(0)
    return s.probabilities()


def patterns():
    for weight in range(3):
        for positions in combinations(range(9), weight):
            for faults in product("XYZ", repeat=weight):
                pattern = ["I"] * 9
                for i, op in zip(positions, faults):
                    pattern[i] = op
                yield "".join(pattern)
    rng = random.Random(11)
    for _ in range(40):
        yield "".join(rng.choices("IXYZ", k=9))


def enumerators():
    """Independent nine-site count over the 4⁹ physical Pauli patterns.

    A majority of physical bit flips in an odd number of triples flips
    logical phase. Odd phase parity in two or more triples flips logical bit.
    Count patterns by X-only, Y and Z-only weights to preserve correlations.
    """
    logical_z, logical_x = [], []
    for mask in range(512):
        rows = [((mask >> shift) & 7).bit_count() for shift in (0, 3, 6)]
        logical_z.append(sum(r >= 2 for r in rows) % 2)
        logical_x.append(sum(r % 2 for r in rows) >= 2)
    counts = {op: Counter() for op in "IXYZ"}
    for x, z in product(range(512), repeat=2):
        label = "IXZY"[logical_x[z] + 2 * logical_z[x]]
        weights = ((x & ~z).bit_count(), (x & z).bit_count(), (z & ~x).bit_count())
        counts[label][weights] += 1
    return counts


class BlockTests(unittest.TestCase):
    def test_against_encoded_entangled_reference(self):
        observed = set()
        for pattern in patterns():
            with self.subTest(pattern=pattern):
                op = logical_pauli(pattern)
                observed.add(op)
                bits = str(int(op in "ZY")) + "0" * 8 + str(int(op in "XY"))
                self.assertEqual(bell_after_recovery(pattern), {bits: 1.0})
                if pattern.count("I") >= 8:
                    self.assertEqual(op, "I")
        self.assertEqual(observed, set("IXYZ"))

    def test_concat_matches_all_pattern_counts(self):
        counts = enumerators()
        for p in (0.01, 0.23, 1.0):
            q = {"I": 1 - p, "X": p / 3, "Y": p / 3, "Z": p / 3}
            self.assertEqual(logical_channel(p, 0), q)
            for level in range(1, 5):
                q = {
                    op: math.fsum(
                        count * q["I"] ** (9 - x - y - z)
                        * q["X"]**x * q["Y"]**y * q["Z"]**z
                        for (x, y, z), count in by_weight.items()
                    )
                    for op, by_weight in counts.items()
                }
                actual = logical_channel(p, level)
                self.assertAlmostEqual(math.fsum(actual.values()), 1)
                for op in "IXYZ":
                    self.assertTrue(math.isclose(q[op], actual[op], rel_tol=1e-11),
                                    (p, level, op, q[op], actual[op]))

    def test_channel_extremes_and_cache_isolation(self):
        clean = {"I": 1.0, "X": 0.0, "Y": 0.0, "Z": 0.0}
        self.assertEqual(logical_channel(0, 4), clean)
        self.assertEqual(logical_channel(0.75, 4), dict.fromkeys("IXYZ", 0.25))
        rare = logical_channel(1e-5, 4)
        self.assertGreater(min(rare.values()), 0.0)
        rare.clear()
        self.assertEqual(len(logical_channel(1e-5, 4)), 4)

    def test_validation(self):
        for pattern in ("I", "ABCDEFGHI", "X"*10):
            with self.assertRaises(ValueError):
                logical_pauli(pattern)
        for p, levels in ((-0.1, 0), (1.1, 1), (math.nan, 2), (0, -1), (0, 1.5)):
            with self.assertRaises(ValueError):
                logical_channel(p, levels)
