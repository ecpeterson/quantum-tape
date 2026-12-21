"""A direct phenomenological oracle and a marginal of the complete WAIT circuit."""

import unittest
from importlib.util import find_spec

HAVE = find_spec("stim") and find_spec("pymatching")
if HAVE:
    import pymatching

    from php.walk_bridge import bridge
    from php.walk_circuit import checks
    from php.walk_faults import _park, slab
    from php.walk_memory_ca import KEY, Memory


def _combine(result, detectors, logical, probability):
    # Independent events projecting onto the same record cancel in pairs.
    key = (tuple(sorted(detectors)), bool(logical))
    if key != ((), False):
        p = result.get(key, 0.0)
        result[key] = p + probability - 2 * p * probability


def _project(circuit, keep):
    """Keep observable zero and relabel just the indicated detectors."""
    result = {}
    for op in circuit.detector_error_model():
        if op.type != "error":
            continue
        targets = op.targets_copy()
        detectors = [keep[x.val] for x in targets if x.is_relative_detector_id() and x.val in keep]
        logical = any(x.is_logical_observable_id() and x.val == 0 for x in targets)
        _combine(result, detectors, logical, op.args_copy()[0])
    return result


def _phenom(d, rounds, p, final_data=True):
    """Enumerate incident check columns of each data qubit without a circuit."""
    result = {}
    h = (d + 1) // 2
    n = h * (d - 1)
    for t in range(rounds + int(final_data)):
        for u in range(d):
            for v in range(d):
                ends = []
                for i in (u, u + 1):
                    if 0 < i < d:
                        # Exactly one of v, v+1 has the required checkerboard parity.
                        j = v + ((i + v) % 2)
                        ends.append(t * n + (d - i - 1) * h + j // 2)
                _combine(result, ends, u == 0, p)
        if t < rounds:
            for a in range(n):
                _combine(result, (t * n + a, (t + 1) * n + a), False, p)
    return result


@unittest.skipUnless(HAVE, "needs optional walk packages")
class BridgeTests(unittest.TestCase):
    def assert_fault_model(self, exp, expected):
        model = _project(exp.circuit, {i: i for i in range(exp.circuit.num_detectors)})
        self.assertEqual(set(model), set(expected))
        for key, prob in model.items():
            self.assertAlmostEqual(prob, expected[key], places=14)

    def test_direct_phenomenological_model(self):
        for d, rounds in ((3, 1), (5, 6), (7, 7), (3, 60)):
            with self.subTest(d=d, rounds=rounds):
                p = 0.004
                static = bridge(d, rounds, p, noise="phenom", walking=False)
                mobile = bridge(d, rounds, p, noise="phenom", walking=True)
                self.assert_fault_model(mobile, _phenom(d, rounds, p))
                self.assertEqual(
                    static.circuit.detector_error_model(), mobile.circuit.detector_error_model()
                )

    def test_no_final_data_errors(self):
        d, rounds, p = 7, 7, 0.004
        expected = _phenom(d, rounds, p, final_data=False)
        for walking in (False, True):
            exp = bridge(d, rounds, p, walking=walking, noise="phenom", final_data=False)
            self.assert_fault_model(exp, expected)
            self.assertEqual(
                bridge(d, rounds, p, walking=walking).circuit,
                bridge(d, rounds, p, walking=walking, final_data=False).circuit,
            )

    def test_static_receiver_marginal(self):
        d, p, rounds = 5, 0.001, 7
        full = _park(d, p, p / 10, rounds)
        geometry = checks(d)
        ports = sorted(geometry)
        keep = {}
        for t in range(rounds + 1):
            for k, (x, y) in enumerate(ports):
                if geometry[x, y][0] == "Z":
                    keep[t * len(ports) + k] = ((d - 1) * t + d - 1 - x // 2) * (
                        (d + 1) // 2
                    ) + y // 4
        self.assert_fault_model(bridge(d, rounds, p, walking=False), _project(full, keep))

    def test_full_wait_marginal(self):
        d, p = 3, 0.001
        w = 7 * (2 * d + 2)
        full = slab(d, KEY, p, p / 10)
        fixture = Memory(
            d,
            pymatching.Matching.from_detector_error_model(
                full.detector_error_model(decompose_errors=True)
            ),
        )
        keep = {
            u: ((d - 1) * t + x - 1) * ((d + 1) // 2) + y // 2
            for u, (x, y, t) in fixture.loc.items()
            if fixture.sector[u] == 0
        }
        # Project the physical model before decomposing any multi-sector errors.
        exp = bridge(d, w, p)
        self.assertEqual(sorted(keep.values()), list(range(exp.circuit.num_detectors)))
        self.assert_fault_model(exp, _project(full, keep))

    def test_sampler_and_graph(self):
        for walking in (False, True):
            for noise in ("phenom", "circuit"):
                clean = bridge(5, 7, 0, walking=walking, noise=noise)
                hits, obs = clean.sampler(3)(32)
                self.assertEqual(hits.shape, (32, 8, 4, 3))
                self.assertEqual(obs.shape, (32,))
                self.assertFalse(hits.any() or obs.any())
                exp = bridge(5, 7, 0.003, walking=walking, noise=noise)
                hits, obs = exp.sampler(4)(256)
                self.assertTrue(hits.any())
                self.assertEqual(exp.graph.decode_batch(hits.reshape(len(obs), -1)).shape, (256, 1))
                for i, (x, y, t) in exp.circuit.get_detector_coordinates().items():
                    self.assertEqual(i, (t * 4 + x - 1) * 3 + y)
                for i, j, e in exp.graph.edges():
                    self.assertEqual(
                        e["fault_ids"], {0} if j is None and (i // 3) % 4 == 3 else set()
                    )

    def test_idle_control(self):
        for walking in (False, True):
            exp = bridge(5, 5, 0, walking=walking, idle=0.001)
            self.assertGreater(exp.circuit.detector_error_model().num_errors, 0)
            self.assertNotIn("DEPOLARIZE2", str(exp.circuit))
            clean_idles = bridge(5, 5, 0.001, walking=walking, idle=0)
            self.assertNotIn("DEPOLARIZE1", str(clean_idles.circuit))
        with self.assertRaises(ValueError):
            bridge(3, 3, 0.001, noise="phenom", idle=0.001)
