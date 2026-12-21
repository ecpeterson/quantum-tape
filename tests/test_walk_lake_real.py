"""Circuit-level certification of individual projected strings."""

import unittest
from importlib.util import find_spec
from types import SimpleNamespace


@unittest.skipUnless(find_spec("stim"), "Stim")
class RealTests(unittest.TestCase):
    def test_mutually_exclusive_paulis(self):
        import stim

        from php.walk_lake_real import certify

        # X1 and X2 can each occur but not as two faults on a single CNOT.
        # Extra alternatives on the same channel (Y, XZ, ...) don't help.
        c = stim.Circuit("""
            DEPOLARIZE2(0.01) 1 2
            M 1 2
            DETECTOR rec[-2]
            DETECTOR rec[-1]
        """)
        pair = (((0,), 0), ((1,), 0))
        self.assertEqual(certify(c, [pair]), [None])
        # A second source for just D0 permits a distinct-location pair.
        c = stim.Circuit("X_ERROR(0.01) 1") + c
        (proof,) = certify(c, [pair])
        self.assertEqual(
            [f["gate"] for f in proof["faults"]], ["X_ERROR", "DEPOLARIZE2"]
        )

    def test_batched_targets_and_exact_signs(self):
        import stim

        from php.walk_lake_real import audit, certify, witness

        c = stim.Circuit("""
            DEPOLARIZE1(0.01) 1 2
            M 1 2
            DETECTOR rec[-2] rec[-1]
            DETECTOR rec[-1]
            OBSERVABLE_INCLUDE(2) rec[-1]
        """)
        # Two independent target groups on the very same instruction.
        g = SimpleNamespace(
            near=[{1: 4}, {0: 4}], bound={0: 0}, pos=[(9, 3, 1), (10, 3, 1)]
        )
        proof = witness(g, c, (1,), 4)
        self.assertEqual([f["offset"] for f in proof["faults"]], [1, 0])
        self.assertIsNone(witness(g, c, (1,), 0))
        # Requesting either the wrong sign or just one end of D0 D1 fails.
        self.assertEqual(
            certify(c, [(((0,), 0), ((0, 1), 0)), (((0,), 0), ((1,), 4))]),
            [None, None],
        )
        geom = SimpleNamespace(
            contacts=[SimpleNamespace(start=10, stop=15, a=0, b=1)],
            site=[(0,), (1,)],
        )
        rows = [(10, p, "wrong", [1], 4) for p in range(3)]
        report = audit(g, c, rows, geom=geom)
        self.assertEqual(report["certified_trials"], {"wrong": 3})
        self.assertEqual(report["certified_strings"], 1)
        self.assertEqual(report["certified_paths"], 1)

    def test_independent_channels_needed(self):
        import stim

        from php.walk_lake_real import certify

        block = "DEPOLARIZE2(0.01) 1 2\n"
        read = "M 1 2\nDETECTOR rec[-2]\nDETECTOR rec[-1]"
        triple = (((0,), 0), ((1,), 0), ((0, 1), 0))
        self.assertEqual(certify(stim.Circuit(2 * block + read), [triple]), [None])
        (proof,) = certify(stim.Circuit(3 * block + read), [triple])
        self.assertEqual(
            len({(tuple(f["stack"]), f["offset"]) for f in proof["faults"]}), 3
        )
        four = triple + (triple[0],)
        self.assertEqual(certify(stim.Circuit(3 * block + read), [four]), [None])
        (proof,) = certify(stim.Circuit(4 * block + read), [four])
        self.assertEqual(
            len({(tuple(f["stack"]), f["offset"]) for f in proof["faults"]}), 4
        )
        five = four + (triple[1],)
        self.assertEqual(certify(stim.Circuit(4 * block + read), [five]), [None])
        (proof,) = certify(stim.Circuit(5 * block + read), [five])
        self.assertEqual(
            len({(tuple(f["stack"]), f["offset"]) for f in proof["faults"]}), 5
        )
