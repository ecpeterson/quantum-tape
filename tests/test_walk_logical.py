"""Independent checks of adaptive physical states and decoded control."""
from importlib.util import find_spec
import unittest

HAVE = find_spec("numpy") and find_spec("stim")
if HAVE:
    import numpy as np
    from php.walk_factory import Controller, Phases
    from php.walk_logical import LogicalBatch
    from php.walk_program import BODY, PAIRS, sequence, tour
    from php.walk_route import MACROS


def _name(request):
    if request.source:
        return request.name + "+Y"
    return "WAIT_OUT" if request.wait_for == "CHECK" else request.name


def _unpack(op, row, source):
    """Translate to the signs expected by the scalar oracle."""
    labels = [b+str(i) for b in "xz" for i in range(5)]
    if op in PAIRS:
        labels += ["XA", "XB", "ZA", "ZB"]
    elif op in ("S", "T") or op.startswith("S+"):
        labels += ["a", "b", "x"]
    elif op == "CHECK":
        labels += [f"readX{i}" for i in range(1, 5)]
    bits = dict(zip(labels, map(int, row)))
    if source:
        bits["source"] = int(row[13])
    return bits


@unittest.skipUnless(HAVE, "needs optional walking packages")
class LogicalTests(unittest.TestCase):
    def test_all_raw_patterns(self):
        # Exercise every raw Z pattern with independently chosen records.
        rng = np.random.default_rng(128)
        errors = np.arange(1 << 15)
        model = LogicalBatch(len(errors), seed=831)
        masks = tour()
        expected = np.zeros(len(errors), dtype=np.uint8)
        index = 0
        for req in sequence():
            op = _name(req)
            packet = rng.integers(2, size=(len(errors), 14), dtype=np.uint8)
            raw_z = None
            if op == "T":
                raw_z = ((errors >> index) & 1).astype(np.uint8)
                expected ^= raw_z * masks[index]
                index += 1
            elif op == "CHECK":
                packet[:, 10:] = 0
            model.apply(op, packet, packet, raw_z)
        self.assertEqual(index, 15)
        self.assertFalse(np.any(model.wrong_s))
        np.testing.assert_array_equal(model.checks, expected >> 1)
        np.testing.assert_array_equal(model.fidelity, np.where(expected < 2, 1-expected, np.nan))

    def test_wrong_s_changes_joint_born_distribution(self):
        # One extra S on parity 00111 multiplies amplitudes by
        # (1+i)/2 + (1-i)/2 Z0 Z1 Z2. X readouts on 1 and 2 therefore
        # agree, each being negative with probability one half.
        n = 4096
        model = LogicalBatch(n, seed=142)
        first = True
        for req in sequence():
            actual = np.zeros((n, 14), np.uint8)
            decoded = actual.copy()
            if req.name == "T" and first:
                decoded[:, 10] = 1
                first = False
            if req.name == "CHECK":
                # A wrong readout prediction in the second half admits
                # precisely the other sector, with a Z on the candidate.
                decoded[n//2:, 10:12] = 1
            model.apply(_name(req), actual, decoded)
            if req.name == "CHECK":
                np.testing.assert_array_equal(actual[:, 10], actual[:, 11])
                self.assertFalse(np.any(actual[:, 12:]))
                self.assertAlmostEqual(actual[:, 10].mean(), .5, delta=.04)
        self.assertTrue(np.all(model.wrong_s == 1))
        self.assertEqual(set(model.checks), {0, 3})
        good = model.fidelity[:n//2]
        bad = model.fidelity[n//2:]
        self.assertGreater(np.isfinite(good).sum(), n//5)
        self.assertGreater(np.isfinite(bad).sum(), n//5)
        self.assertEqual(np.nanmin(good), 1)
        self.assertEqual(np.nanmax(bad), 0)

    @unittest.skipUnless(find_spec("pymatching"), "needs decoder packages")
    def test_late_frame_through_route(self):
        from php.walk_dual import forward
        for m in range(1 << 10):
            expected = m
            for gate in BODY[:-1]:
                expected = forward(expected, gate)
            for op in MACROS:
                self.assertEqual(forward(m, op), expected)

    @unittest.skipUnless(find_spec("pymatching"), "needs decoder packages")
    def test_late_dock_and_frame(self):
        from php.walk_dual import forward
        for m in range(1 << 10):
            for y in (0, 1 << 13):
                for dock in ("S", "DUMP"):
                    old = forward(m | y, dock)
                    for route in MACROS:
                        expected = forward(old & 1023, route) | (old & 1024)
                        self.assertEqual(forward(m | y, dock + "+" + route), expected)

    def test_random_packets_against_scalar_oracle(self):
        for macro in (None, *MACROS):
            with self.subTest(macro=macro):
                self._check_random_packets(macro)
                if macro:
                    self._check_random_packets(macro, overlap=True)

    def _check_random_packets(self, macro, overlap=False):
        # Inject discrepancies in every field and keep going on mistakes.
        # The scalar oracle moves the physical amplitudes explicitly,
        # independently of the batch engine's physical frame.
        # Keep enough random rows to exercise both accepted and rejected outputs.
        n = 256 if overlap else 48
        rng = np.random.default_rng(93)
        draws = np.random.default_rng(58).random(n)
        model = LogicalBatch(n, seed=58)
        true = [Phases() for _ in range(n)]
        control = [Controller() for _ in range(n)]
        source = [None]*n
        survivor = np.empty((n, 2), dtype=complex)
        truth = np.empty(n, np.uint8)
        after = False
        omega = np.exp(1j*np.pi/4)
        for req in sequence(macro=macro, overlap=overlap):
            p, q = rng.integers(2, size=(2, n, 14), dtype=np.uint8)
            if after:
                p[:, 1:5] = p[:, 6:10] = q[:, 1:5] = q[:, 6:10] = 0
            e = p[:, 10:] ^ q[:, 10:]
            model.apply(_name(req), p, q)
            for j, (state, machine) in enumerate(zip(true, control)):
                op = machine.choose(req.name)
                actual = _unpack(op, p[j], req.source)
                inferred = _unpack(op, q[j], req.source)
                if req.source:
                    source[j] = actual["source"]
                if not after:
                    power = 2 + 4*source[j] if op.split("+")[0] == "S" else 1
                    state.act(op, actual, power)
                    if op == "CHECK":
                        # Take four Hadamards as pairwise sums/differences.
                        v = (omega ** np.array(state.e)).reshape(16, 2)
                        for b in (1, 2, 4, 8):
                            for i in range(16):
                                if not (i & b):
                                    v[i], v[i+b] = v[i]+v[i+b], v[i]-v[i+b]
                        prob = (abs(v)**2).sum(axis=1) / 512
                        m = np.searchsorted(prob.cumsum(), draws[j])
                        truth[j] = m
                        survivor[j] = v[m] / np.linalg.norm(v[m])
                elif op != "REJECT":
                    if actual["z0"]:
                        survivor[j, 1] *= -1
                    if actual["x0"]:
                        survivor[j] = survivor[j, ::-1].copy()
                machine.latch(op, inferred)
                self.assertEqual(machine.x, model.x[j])
                self.assertEqual(machine.z, model.z[j])
                self.assertEqual(bool(machine.need_s), model.need_s[j])
                if op == "ACCEPT":
                    a, b = survivor[j, ::-1] if machine.x else survivor[j]
                    f = abs(a + omega.conjugate()*(-1)**machine.z*b)**2 / 2
                    self.assertAlmostEqual(f, model.fidelity[j])
                if op == "REJECT":
                    self.assertTrue(np.isnan(model.fidelity[j]))
            if req.name == "CHECK":
                after = True
                np.testing.assert_array_equal(truth, p[:, 10:] @ np.array([1, 2, 4, 8]))
                np.testing.assert_array_equal(e, p[:, 10:] ^ q[:, 10:])
        self.assertTrue(np.isfinite(model.fidelity).any())

    def test_accepted_error_can_have_intermediate_fidelity(self):
        # The masks of rotations 6, 7, 10 XOR to 1. Extra positive S
        # corrections on those masks give a relative phase -i before
        # the output X, hence a fidelity of one half after correction.
        n = 512
        model = LogicalBatch(n, seed=434)
        k = 0
        for req in sequence():
            physical = np.zeros((n, 14), dtype=np.uint8)
            decoded = physical.copy()
            if req.name == "T":
                k += 1
                decoded[:, 10] = k in (6, 7, 10)
            model.apply(_name(req), physical, decoded)
        self.assertEqual(set(model.checks), {0, 7, 10, 13})
        self.assertTrue(np.all(model.wrong_s == 3))
        np.testing.assert_allclose(model.fidelity[model.checks == 0], .5)

    def test_receiver_update(self):
        state = LogicalBatch(2, seed=23)
        zero = np.zeros((2, 14), dtype=np.uint8)
        for req in sequence():
            state.apply(_name(req), zero.copy(), zero.copy())
        np.testing.assert_array_equal(state.fidelity, [1, 1])
        physical = zero.copy()
        physical[0, 5] = physical[1, 0] = 1
        state.apply("PARK", physical, zero)
        np.testing.assert_allclose(state.fidelity, [0, .5])
        state.apply("PARK", zero, physical)
        np.testing.assert_array_equal(state.fidelity, [1, 1])

    def test_discard_draw_uses_true_frame(self):
        n = 4096
        state = LogicalBatch(n, seed=81)
        zeros = np.zeros((n, 14), dtype=np.uint8)
        for req in sequence():
            if req.name == "EXIT":
                break
            physical = zeros.copy()
            if req.wait_for == "CHECK":
                physical[n//2:, 5] = 1
            state.apply(_name(req), physical, zeros.copy())
        m = state.discard_x()
        self.assertEqual(m.shape, (n, 1))
        self.assertAlmostEqual(m[:n//2].mean(), (1-2**-.5)/2, delta=.04)
        self.assertAlmostEqual(m[n//2:].mean(), (1+2**-.5)/2, delta=.04)
