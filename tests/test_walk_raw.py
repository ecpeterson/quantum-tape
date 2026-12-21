"""Checks of the physical record sampler and its artificial lap boundaries."""
from importlib.util import find_spec
import unittest

HAVE = find_spec("stim") and find_spec("pymatching")
if HAVE:
    import numpy as np
    import stim

    from php.walk_circuit import logical_sites
    from php.walk_faults import _wire, slab
    from php.walk_lap import compile_lap
    from php.walk_program import PAIRS
    from php.walk_raw import Sampler
    from php.walk_readout import _rows, _sparse
    from php.walk_syndrome import SyndromeStream, _plan


def _packet(op, bits):
    # Fold the walk, transported signs and end readout directly from
    # the unmodified lap assembler's named outputs.
    x = [bits.get(f"x{i}", 0) if op != "INIT" else 0 for i in range(5)]
    z = [bits.get(f"z{i}", 0) for i in range(5)]
    extra = [0, 0, 0, bits.get("source", 0)]
    if op in PAIRS:
        for j, slot in enumerate("AB", start=int(op[-1])):
            x[j] ^= bits["X"+slot]
            z[j] ^= bits["Z"+slot]
    if op in ("T", "S"):
        x[4] ^= bits["x"]
        z[4] ^= bits["b"]
        extra[0] = bits["a"]
    if op in ("CHECK", "REJECT"):
        for j, slot in enumerate(range(1, 5) if op == "CHECK" else [0]):
            extra[j] = bits[f"readX{slot}"] ^ z[slot]
            x[slot] = z[slot] = 0
    return x + z + extra


@unittest.skipUnless(HAVE, "needs optional walking packages")
class RawTests(unittest.TestCase):
    def test_noisy_records(self):
        rng = np.random.default_rng(34)
        for op in ("INIT", "CX0", "XC1", "SWAP2", "T", "WAIT", "S", "DUMP", "CHECK", "REJECT"):
            with self.subTest(op=op):
                key = op, op == "WAIT", "T" if op == "WAIT" else ""
                code = compile_lap(3, *key)
                plan = _plan(3, *key)
                s = Sampler(3, key, slab(3, key, p=.003, idle=.0004), seed=10)
                incoming = rng.integers(2, size=(32, len(plan.incoming)), dtype=np.uint8)
                r = s.sample(incoming)
                if op in ("CHECK", "REJECT"):
                    desired = rng.integers(2, size=(32, 4 if op == "CHECK" else 1),
                                           dtype=np.uint8)
                    s.fix_readouts(r, desired)
                    np.testing.assert_array_equal(r.packet[:, 10:10+desired.shape[1]], desired)
                for ms, packet in zip(r.records, r.packet):
                    np.testing.assert_array_equal(_packet(op, code.bits(ms.tolist())), packet)
                # Verify the raw reports regenerate the entire detector
                # record even after choosing a different logical X sector.
                rows = [row for g in plan.rounds for row in _rows(g)]
                h = _sparse(rows, r.records.shape[1])
                dets = ((h @ r.records.T).T & 1)
                dets ^= np.concatenate([g.expected for g in plan.rounds])
                dets[:, :s.n_in] ^= incoming
                if s.n_out:
                    dets[:, -s.n_out:] ^= r.outgoing
                self.assertGreater(dets.sum(), 0)
                np.testing.assert_array_equal(dets, r.dets)

    def test_deterministic_pauli_signs(self):
        # Insert a physical logical string between the open input labels
        # and the first active layer. No stabilizer should notice it.
        for op, b, j, flips in (("CX0", "X", 0, [0, 1]), ("CX0", "Z", 1, [5, 6]),
                                ("SWAP2", "X", 3, [2]), ("T", "X", 4, [4, 10]),
                                ("S", "Z", 5, [9]), ("CHECK", "Z", 3, [12]),
                                ("REJECT", "Z", 0, [10])):
            with self.subTest(op=op, b=b, j=j):
                key = op, False, ""
                c = slab(3, key, p=0)
                i = next(i for i, gate in enumerate(c) if gate.name == "TICK")
                fault = stim.Circuit()
                fault.append(b+"_ERROR", [_wire(3, v) for v in logical_sites(3, b, offset=8*j)], 1)
                c = c[:i] + fault + c[i:]
                s = Sampler(3, key, c, seed=34)
                incoming = np.random.default_rng(42).integers(2, size=(32, s.n_in), dtype=np.uint8)
                r = s.sample(incoming)
                self.assertFalse(np.any(r.dets))
                expected = np.zeros((32, 14), dtype=np.uint8)
                expected[:, flips] = 1
                np.testing.assert_array_equal(r.errors, expected)
                ds, obs = c.compile_detector_sampler(seed=55).sample(32, separate_observables=True)
                np.testing.assert_array_equal(r.dets, ds)
                np.testing.assert_array_equal(r.errors[:, :c.num_observables], obs)

    def test_stitched_laps(self):
        # The raw detector meter has no access to probes or observables.
        # Its per-round event counts must match those from the stitched
        # circuit samples, including the incoming sign of the Y resource.
        meter = SyndromeStream(3)
        incoming = carry = np.zeros((1, 0), dtype=np.uint8)
        for i, op in enumerate(("INIT", "T", "WAIT", "S", "CHECK", "REJECT")):
            key = op, op == "WAIT", "T" if op == "WAIT" else ""
            s = Sampler(3, key, slab(3, key, p=.007, idle=.001), seed=55+i)
            r = s.sample(incoming)
            observed = r.dets[0].copy()
            observed[:s.n_in] ^= carry[0]
            incoming = r.outgoing
            carry = r.dets[:, observed.size-s.n_out:]
            j = 0
            meter.begin(*key)
            for g in _plan(3, *key).rounds:
                events = meter.push(r.records[0, g.start:g.stop])
                stop = j + len(g.labels)
                self.assertEqual(len(events), observed[j:stop].sum())
                j = stop
            self.assertEqual(j+s.n_out, observed.size)
        self.assertEqual(meter.summary()["final_checks"], 0)

    def test_clean_branches(self):
        for op in ("T", "S"):
            key = op, False, ""
            s = Sampler(3, key, slab(3, key, p=0), seed=9)
            r = s.sample(np.ones((512, s.n_in), dtype=np.uint8))
            self.assertFalse(np.any(r.dets))
            self.assertFalse(np.any(r.errors))
            self.assertAlmostEqual(r.packet[:, 10].mean(), .5, delta=.12)
