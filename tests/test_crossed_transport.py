"""Fig. 7 and Prop. 4.4. Compare a direct SWAP with crossed transport."""

from itertools import product
import unittest

from php.circuit import Gate
from php.s4_tiles import Tile, apply
from php.state import State


def probe(op, faults):
    """Tag both forward states and both counterpropagating states with Bell pairs.

    A width-two slot starts at sites 0,1. Its destination station at 4,5
    first moves its own data onward, leaving the old contents of 6,7 at
    those sites. The two outputs of a faulty SWAP may both carry errors.
    """
    tile = Tile(2, ((), (Gate(op, 0, 1),), ()))
    refs = range(tile.sites, tile.sites + 4)
    state = State(tile.sites + 4)
    for ref, site in zip(refs, (0, 1, 6, 7)):
        state.h(ref)
        apply(state, Gate("CX", ref, site))

    stages = tile.clock()
    for tick in range(2):
        errors = []
        for when, phase, pair, paulis in faults:
            if tick == when:
                assert Gate("SWAP", *pair) in stages[phase]
                errors.extend((phase, site, p) for site, p in zip(pair, paulis) if p != "I")
        tile.tick(state, faults=errors)

    # Both implementations reverse the data by station 2. Only the crossed
    # implementation reverses the order of the returning ancillas as well.
    outputs = (9, 8) + ((11, 10) if op == "XCHG" else (10, 11))
    errors = []
    for ref, site in zip(refs, outputs):
        apply(state, Gate("CX", ref, site))
        state.h(ref)
        # Bell readout detects phase as well as bit flips, including on
        # the counterpropagating wires which are normally discarded.
        x, z = state.probability(site), state.probability(ref)
        assert x in (0, 1) and z in (0, 1)
        errors.append("IXZY"[int(x + 2*z)])
    return "".join(errors)


class CrossedTransportTests(unittest.TestCase):
    def test_single_fault_on_each_physical_swap(self):
        for a, b in product("IXYZ", repeat=2):
            with self.subTest(pauli=a+b):
                # Direct exchange at station 1 on the second clock tick.
                self.assertEqual(probe("SWAP", [(1, 0, (4, 5), a+b)]), b+a+"II")
                # Each diagonal acts on one forward and one return path.
                self.assertEqual(probe("XCHG", [(0, 2, (2, 5), a+b)]), b+"II"+a)
                self.assertEqual(probe("XCHG", [(0, 2, (3, 4), a+b)]), "I"+b+a+"I")

    def test_two_crossing_faults_can_hit_both_data_lanes(self):
        faults = [(0, 2, (2, 5), "IX"), (0, 2, (3, 4), "IX")]
        self.assertEqual(probe("XCHG", faults), "XXII")
