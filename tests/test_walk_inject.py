"""Open-input checks of the raw and encoded resource consumption stations."""
from importlib.util import find_spec
from itertools import product
import unittest


if find_spec("stim"):
    import numpy as np
    import stim
    from php.walk_circuit import checks, data_sites, logical_sites
    from php.walk_inject import injection, parked


@unittest.skipUnless(find_spec("stim"), "requires optional Stim")
class InjectionTests(unittest.TestCase):
    def test_signed_open_instrument(self):
        cases = ((False, False, True), (True, False, True),
                 (True, True, True), (True, True, False))
        for d, (raw, fixed, wrapped) in product((3, 5, 7), cases):
            pitch = 2*d+2
            # In wrapped cases the right input crosses x=0.
            width = 4*pitch if wrapped else None
            left = dict(offset=2*pitch if wrapped else 0, circumference=width)
            right = dict(left, offset=left["offset"]+pitch+(d+1 if fixed else 0))
            seed = (right["offset"]+1, 1)
            c, r = parked(d, **left) if fixed else injection(d, raw, **left)
            end = d*(1+raw) + fixed
            ids = {tuple(xy): q for q, xy in c.get_final_qubit_coordinates().items()}

            def pauli(basis, sites):
                p = stim.PauliString(c.num_qubits)
                for q in sites:
                    p[ids[q]] = basis
                return p

            def a(b, t=0):
                return pauli(b, logical_sites(d, b, t, **left))

            def b(basis):
                sites = {seed} if raw else logical_sites(d, basis, **right)
                return pauli(basis, sites)

            self.assertEqual(r["seed"], ids[seed] if raw else None)
            self.assertTrue(c.has_all_flows([
                stim.Flow(input=a("Z")*b("Z"), measurements=r["a"]),
                stim.Flow(input=a("X")*b("X"), output=a("X", end), measurements=r["b"]),
                stim.Flow(input=a("Z"), output=a("Z", end), measurements=r["x"]),
            ]))
            incoming = checks(d, **left)
            if not raw:
                incoming.update(checks(d, **right))
            self.assertEqual(incoming.keys(), r["incoming"].keys())
            self.assertTrue(c.has_all_flows([
                stim.Flow(input=pauli(kind, support), measurements=sorted(r["incoming"][q]))
                for q, (kind, support) in incoming.items()
            ]))
            self.assertTrue(c.has_all_flows([
                stim.Flow(output=pauli(kind, support), measurements=r["checks"][q])
                for q, (kind, support) in checks(d, end, **left).items()
            ]))
            self.assertLessEqual(max(r["measurements"][i][0] for i in r["a"]), end-d)

            # Feed each open physical input half of an ideal Bell pair.
            # This tests detector determinism without any stabilizer
            # assumption at the cut, including on the resource qubit.
            ref = stim.Circuit()
            inputs = data_sites(d, **left) | ({seed} if raw else data_sites(d, **right))
            for i, q in enumerate(sorted(inputs)):
                ref.append("H", [c.num_qubits+i])
                ref.append("CX", [c.num_qubits+i, ids[q]])
            (ref+c).detector_error_model()
            self.assertEqual((ref+c).count_determined_measurements(), c.num_detectors)

    def test_layer_timing_and_live_sites(self):
        d = 5
        for raw, fixed in ((False, False), (True, False), (True, True)):
            c, r = parked(d) if fixed else injection(d, raw)
            xy = {i: tuple(map(int, q)) for i, q in c.get_final_qubit_coordinates().items()}
            ids = {q: i for i, q in xy.items()}
            live = {ids[q] for q in data_sites(d)}
            if raw:
                live.add(r["seed"])
            else:
                live.update(ids[q] for q in data_sites(d, offset=2*d+2))
            tick, busy, measurements = 0, set(), []
            for op in c:
                if op.name == "TICK":
                    tick += 1
                    busy.clear()
                elif op.name not in ("QUBIT_COORDS", "DETECTOR"):
                    qs = [q.value for q in op.targets_copy()]
                    self.assertEqual(len(set(qs)), len(qs))
                    self.assertTrue(busy.isdisjoint(qs))
                    busy.update(qs)
                    if op.name in ("R", "RX"):
                        self.assertEqual(tick % 6, 1)
                        self.assertTrue(live.isdisjoint(qs))
                        live.update(qs)
                    elif op.name == "CX":
                        self.assertIn(tick % 6, range(2, 6))
                        self.assertTrue(live.issuperset(qs))
                        for a, b in zip(qs[::2], qs[1::2]):
                            self.assertEqual(tuple(abs(x-y) for x, y in zip(xy[a], xy[b])), (1, 1))
                    else:
                        self.assertIn(op.name, ("M", "MX"))
                        self.assertEqual(tick % 6, 0)
                        self.assertTrue(live.issuperset(qs))
                        live.difference_update(qs)
                        measurements.extend((tick//6-1, xy[q]) for q in qs)
            end = d*(1+raw) + fixed
            self.assertEqual(tick, 6*end)
            self.assertEqual(measurements, r["measurements"])
            self.assertEqual({xy[q] for q in live}, set(data_sites(d, end)))

    def test_parked_report_flip_signatures(self):
        # Count both interface comparisons as available. No isolated
        # readout flip can change the three logical signs silently, and
        # flips with identical syndromes must induce identical signs.
        for d in (3, 5, 7):
            c, r = parked(d)
            checks = list(r["incoming"].values()) + list(r["outgoing"].values())
            n = 0
            for op in c:
                n += op.num_measurements
                if op.name == "DETECTOR":
                    checks.append({n+t.value for t in op.targets_copy()})
            endpoints = [[] for _ in range(n)]
            for k, support in enumerate(checks):
                for i in support:
                    endpoints[i].append(k)
            signatures = {(): (False, False, False)}
            for i, syndrome in enumerate(endpoints):
                self.assertLessEqual(len(syndrome), 2)
                flip = tuple(i in r[key] for key in "abx")
                self.assertEqual(signatures.setdefault(tuple(syndrome), flip), flip)

    def test_early_launch_counterexample(self):
        # Growing on the moving tape measures the seed itself immediately.
        # Flipping that report changes the S request with no detector hit,
        # even if both ends of the instrument have perfect syndromes.
        for d in (3, 5, 7):
            c, r = injection(d)
            seen = set().union(*r["incoming"].values(), *r["outgoing"].values())
            n = 0
            for op in c:
                n += op.num_measurements
                if op.name == "DETECTOR":
                    seen.update(n+t.value for t in op.targets_copy())
            self.assertEqual([r["measurements"][j] for j in set(r["a"])-seen],
                             [(0, (2*d+3, 1))])

    def test_single_seed_fault_reaches_output(self):
        # Stabilizer probe for the Z error on a raw T. A and the seed
        # start in |+>. The corrected top-row X should be positive.
        for d, fixed in product((3, 5), (False, True)):
            c, r = parked(d) if fixed else injection(d)
            ids = {tuple(q): i for i, q in c.get_final_qubit_coordinates().items()}
            for flip in (0, 1):
                probe = stim.Circuit()
                probe.append("RX", [ids[q] for q in data_sites(d)] + [r["seed"]])
                if flip:
                    probe.append("Z_ERROR", [r["seed"]], 1)
                probe += c
                probe.append("MX", [ids[q] for q in logical_sites(d, "X", 2*d+fixed)])
                observed = r["b"] + list(range(c.num_measurements, c.num_measurements+d))
                probe.append("OBSERVABLE_INCLUDE",
                             [stim.target_rec(i-probe.num_measurements) for i in observed], 0)
                events, wrong = probe.compile_detector_sampler(seed=3).sample(
                    32, separate_observables=True)
                self.assertFalse(events.any())
                self.assertTrue((wrong == flip).all())

    def test_conditional_t_and_s_frames(self):
        # Use the certified logical instrument on both input columns.
        # a = ZZ, b = sign of XX -> X, f = sign of Z -> Z.
        X = np.array([[0, 1], [1, 0]])
        Z = np.diag([1, -1])
        T = np.diag([1, np.exp(1j*np.pi/4)])

        def frame(x, z):
            return np.linalg.matrix_power(X, x) @ np.linalg.matrix_power(Z, z)

        for power in (1, 2):
            for x, z, u, v, a, b, f in product(range(2), repeat=7):
                gate = np.linalg.matrix_power(T, power)
                resource = frame(u, v) @ gate @ np.ones(2)/np.sqrt(2)
                state = frame(f, b) @ np.diag([resource[a], resource[1-a]]) @ frame(x, z)
                branch = a ^ x ^ u
                if power == 1:
                    target = gate.conj().T if branch else gate
                    out_z = z ^ b ^ v
                else:
                    target = gate
                    out_z = z ^ b ^ v ^ branch
                expected = frame(x ^ f, out_z) @ target
                scalar = np.trace(expected.conj().T @ state)/2
                self.assertAlmostEqual(abs(scalar), 1/np.sqrt(2))
                np.testing.assert_allclose(state, scalar*expected, atol=1e-12)
