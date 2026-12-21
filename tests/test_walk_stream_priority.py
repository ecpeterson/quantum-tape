"""Whole-stream comparison against a literal best-proposal-per-hit oracle."""
from pathlib import Path
from random import Random
from shutil import which
import unittest

from tests.test_walk_stream_arbiter import exhaustive, rolling, simulate


RTL = Path(__file__).resolve().parents[1]/"rtl/walk_stream_priority.sv"


def winners(proposals):
    best = {}
    for key, _, group in proposals:
        rank = (-len(group), key)
        for hit in group:
            best[hit] = min(rank, best.get(hit, rank))
    for key, label, group in proposals:
        if all(best[hit] == (-len(group), key) for hit in group):
            yield key, label, group


@unittest.skipUnless(which("iverilog") and which("vvp"), "requires Icarus")
class StreamPriorityTests(unittest.TestCase):
    def test_exhaustive(self):
        for n in (1,4):
            simulate(self, n,4,14,exhaustive(n,4,14,winners),rtl=RTL)

    def test_rolling(self):
        rng = Random(9137)
        for n in (7,16,28):
            vectors = [(4,0,0,0,0,0),(3,1,1,1,0,0)]
            for _ in range(6):
                vectors.extend(rolling(n,24,28,rng,60,winners))
            simulate(self, n,24,28,vectors,rtl=RTL)

    def test_reused_peer_and_losing_competitor(self):
        # The first candidate wins provisionally and then loses in full.
        # Retiring slot 0 also frees slots 1 and 2. The first candidate
        # remains the best at 3, even when its old peer slot 2 is reused.
        vectors = [
            (4,0,0,0,0,0),
            (3,0b1100,4,9,0,0),
            (3,0b0111,7,5,0,0),
            (2,0,0,0,1,0x7150007),
            (3,0b1100,6,7,0,0),
            (3,0b0100,1,3,0,0),
            (2,0,0,0,0b1100,0)
        ]
        simulate(self, 4,4,4,vectors,rtl=RTL)
